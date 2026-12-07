"""SSRF and output-boundary tests for web market research tools."""

import ipaddress
import json
import socket
import unittest
from unittest.mock import MagicMock, patch

import frappe
from urllib3.exceptions import ConnectTimeoutError, ReadTimeoutError

from aios_v1.lib import web_market_research as web
from aios_v1.lib.tool_registry import _TOOL_REGISTRY, execute_tool, get_tools_schema_for_worker

try:
	from frappe.tests import IntegrationTestCase
except ImportError:
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


def _dns_answer(address):
	return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))


def _response(status=200, headers=None, chunks=(b"body",)):
	response = MagicMock()
	response.status = status
	response.headers = headers or {"Content-Type": "text/plain; charset=utf-8"}
	response.stream.return_value = iter(chunks)
	return response


class TestWebFetch(unittest.TestCase):
	def setUp(self):
		self.error_logger = patch.object(web, "log_exception")
		self.error_logger.start()
		self.addCleanup(self.error_logger.stop)

	def _run_fetch(self, url="https://example.com/path#fragment", response=None):
		response = response or _response()
		pool = MagicMock()
		pool.request.return_value = response
		with (
			patch.object(web.socket, "getaddrinfo", return_value=[_dns_answer("93.184.216.34")]) as dns,
			patch.object(web, "HTTPSConnectionPool", return_value=pool) as pool_type,
		):
			result = web.web_fetch(url)
		return result, dns, pool_type, pool, response

	def test_dns_rebinding_cannot_change_pinned_connection(self):
		response = _response(chunks=(b"pinned",))
		pool = MagicMock()
		pool.request.return_value = response
		with (
			patch.object(
				web.socket,
				"getaddrinfo",
				side_effect=[[_dns_answer("93.184.216.34")], [_dns_answer("10.0.0.8")]],
			) as dns,
			patch.object(web, "HTTPSConnectionPool", return_value=pool) as pool_type,
		):
			result = web.web_fetch("https://example.com/")
		self.assertEqual(result["text"], "pinned")
		self.assertEqual(dns.call_count, 1)
		self.assertEqual(pool_type.call_args.kwargs["host"], "93.184.216.34")
		self.assertEqual(pool_type.call_args.kwargs["server_hostname"], "example.com")
		self.assertEqual(pool_type.call_args.kwargs["assert_hostname"], "example.com")
		pool.request.assert_called_once()

	def test_private_redirect_is_rejected_before_second_request(self):
		response = _response(status=302, headers={"Location": "http://127.0.0.1/private"})
		result, dns, pool_type, pool, _ = self._run_fetch(response=response)
		self.assertEqual(result["code"], "PRIVATE_ADDRESS_DENIED")
		self.assertEqual(dns.call_count, 1)
		pool.request.assert_called_once()
		pool_type.assert_called_once()

	def test_rejects_loopback_private_metadata_and_non_global_ip_literals(self):
		for url in (
			"http://127.0.0.1/",
			"http://10.1.2.3/",
			"http://169.254.169.254/latest/meta-data/",
			"http://[::1]/",
		):
			with (
				self.subTest(url=url),
				patch.object(web, "HTTPConnectionPool") as http_pool,
				patch.object(web, "HTTPSConnectionPool") as https_pool,
			):
				result = web.web_fetch(url)
				self.assertIn(result["code"], {"PRIVATE_ADDRESS_DENIED"})
				http_pool.assert_not_called()
				https_pool.assert_not_called()

	def test_rejects_scheme_userinfo_and_port(self):
		cases = (
			("file:///etc/passwd", "URL_SCHEME_DENIED"),
			("https://user:secret@example.com/", "URL_USERINFO_DENIED"),
			("https://example.com:8443/", "URL_PORT_DENIED"),
		)
		for url, code in cases:
			with self.subTest(url=url):
				self.assertEqual(web.web_fetch(url)["code"], code)

	def test_tls_uses_certificate_validation_and_ca_bundle(self):
		_, _, pool_type, _, _ = self._run_fetch()
		kwargs = pool_type.call_args.kwargs
		self.assertEqual(kwargs["cert_reqs"], web.ssl.CERT_REQUIRED)
		self.assertTrue(kwargs["ca_certs"])
		self.assertFalse(kwargs["retries"])
		self.assertEqual(kwargs["timeout"].connect_timeout, web.CONNECT_TIMEOUT_SECONDS)
		self.assertEqual(kwargs["timeout"].read_timeout, web.READ_TIMEOUT_SECONDS)

	def test_query_fragment_are_not_exposed_in_result(self):
		res_q = web.web_fetch("https://example.com/path?secret=query#fragment")
		self.assertEqual(res_q["code"], "URL_QUERY_DENIED")

		result, _, _, pool, _ = self._run_fetch(url="https://example.com/path#fragment")
		self.assertEqual(result["url"], "https://example.com/path")
		self.assertNotIn("fragment", json.dumps(result))
		self.assertEqual(pool.request.call_args.args[1], "/path")

	def test_redirect_loop_and_redirect_limit_are_rejected(self):
		loop = _response(status=302, headers={"Location": "https://example.com/"})
		pool = MagicMock()
		pool.request.return_value = loop
		with (
			patch.object(web.socket, "getaddrinfo", return_value=[_dns_answer("93.184.216.34")]),
			patch.object(web, "HTTPSConnectionPool", return_value=pool),
		):
			self.assertEqual(web.web_fetch("https://example.com/")["code"], "REDIRECT_DENIED")
			self.assertEqual(pool.request.call_count, 1)

		responses = [
			_response(status=302, headers={"Location": f"https://example.com/{index + 1}"})
			for index in range(4)
		]
		pool = MagicMock()
		pool.request.side_effect = responses
		with (
			patch.object(web.socket, "getaddrinfo", return_value=[_dns_answer("93.184.216.34")]),
			patch.object(web, "HTTPSConnectionPool", return_value=pool),
		):
			self.assertEqual(web.web_fetch("https://example.com/0")["code"], "REDIRECT_LIMIT")
			self.assertEqual(pool.request.call_count, web.MAX_REDIRECTS + 1)

	def test_timeout_and_body_size_have_distinct_safe_errors(self):
		for timeout_error in (
			ReadTimeoutError(None, "/", "read timed out"),
			ConnectTimeoutError(None, "/", "connect timed out"),
		):
			pool = MagicMock()
			pool.request.side_effect = timeout_error
			with (
				self.subTest(error=type(timeout_error).__name__),
				patch.object(web.socket, "getaddrinfo", return_value=[_dns_answer("93.184.216.34")]),
				patch.object(web, "HTTPSConnectionPool", return_value=pool),
			):
				self.assertEqual(web.web_fetch("https://example.com/")["code"], "FETCH_TIMEOUT")

		response = _response(chunks=(b"12345",))
		pool.request.side_effect = None
		pool.request.return_value = response
		with (
			patch.object(web.socket, "getaddrinfo", return_value=[_dns_answer("93.184.216.34")]),
			patch.object(web, "HTTPSConnectionPool", return_value=pool),
			patch.object(web, "MAX_BODY_BYTES", 4),
		):
			self.assertEqual(web.web_fetch("https://example.com/")["code"], "RESPONSE_TOO_LARGE")

	def test_unsupported_content_type_is_rejected(self):
		result, _, _, _, _ = self._run_fetch(response=_response(headers={"Content-Type": "application/pdf"}))
		self.assertEqual(result["code"], "CONTENT_TYPE_UNSUPPORTED")

	def test_html_extraction_ignores_script_style_and_bounds_text(self):
		response = _response(
			headers={"Content-Type": "text/html; charset=utf-8"},
			chunks=(b"<title>  Page  Title </title><script>SECRET</script><style>CSS</style><p>Hello</p>",),
		)
		result, _, _, _, _ = self._run_fetch(response=response)
		self.assertEqual(result["title"], "Page Title")
		self.assertEqual(result["text"], "Page Title Hello")
		self.assertNotIn("SECRET", result["text"])

		response = _response(headers={"Content-Type": "text/plain"}, chunks=(b"x" * 20_001,))
		with (
			patch.object(web.socket, "getaddrinfo", return_value=[_dns_answer("93.184.216.34")]),
			patch.object(
				web, "HTTPSConnectionPool", return_value=MagicMock(request=MagicMock(return_value=response))
			),
			patch.object(web, "MAX_TEXT_CHARS", 100),
		):
			result = web.web_fetch("https://example.com/")
		self.assertEqual(len(result["text"]), 100)
		self.assertTrue(result["truncated"])

	def test_web_search_fails_explicitly_without_provider(self):
		with patch.object(web, "get_search_config", return_value=None):
			result = web.web_search("_Test query", limit=2)
		self.assertFalse(result["success"])
		self.assertEqual(result["code"], "SEARCH_PROVIDER_NOT_CONFIGURED")

	def test_web_search_taint_guard_blocks_before_http(self):
		with (
			patch.object(web, "is_session_sensitive_tainted", return_value=True),
			patch.object(web, "get_search_config", return_value={"provider": "tavily", "api_key": "k-123"}),
			patch.object(web.requests, "post") as mock_post,
		):
			result = web.web_search("tren lebaran 2026", limit=3)
		self.assertFalse(result["success"])
		self.assertEqual(result["code"], "WEB_SEARCH_TAINT_DENIED")
		mock_post.assert_not_called()

	def test_web_search_supports_tavily_serper_brave_with_bounded_results(self):
		long_title = "T" * 300
		long_snippet = "S" * 600

		tavily_res = MagicMock(ok=True)
		tavily_res.json.return_value = {
			"results": [
				{"title": long_title, "url": "https://example.com/a?utm=1", "content": long_snippet},
			]
		}
		with (
			patch.object(web, "is_session_sensitive_tainted", return_value=False),
			patch.object(web, "get_search_config", return_value={"provider": "tavily", "api_key": "tvly-key-1"}),
			patch.object(web.requests, "post", return_value=tavily_res) as mock_post,
		):
			out = web.web_search("promo natal", limit=10)
		self.assertTrue(out["ok"])
		self.assertEqual(out["provider"], "tavily")
		self.assertEqual(mock_post.call_args.args[0], "https://api.tavily.com/search")
		self.assertEqual(mock_post.call_args.kwargs["headers"]["Authorization"], "Bearer tvly-key-1")
		self.assertNotIn("api_key", mock_post.call_args.kwargs["json"])
		self.assertEqual(mock_post.call_args.kwargs["json"], {"query": "promo natal", "max_results": 8})
		self.assertEqual(
			mock_post.call_args.kwargs["timeout"],
			(web.CONNECT_TIMEOUT_SECONDS, web.READ_TIMEOUT_SECONDS),
		)
		self.assertLessEqual(len(out["results"][0]["title"]), 200)
		self.assertLessEqual(len(out["results"][0]["snippet"]), 400)
		self.assertEqual(out["results"][0]["url"], "https://example.com/a")

		serper_res = MagicMock(ok=True)
		serper_res.json.return_value = {
			"organic": [{"title": "Hari Ibu", "link": "https://example.com/b", "snippet": "Promo"}]
		}
		with (
			patch.object(web, "is_session_sensitive_tainted", return_value=False),
			patch.object(web, "get_search_config", return_value={"provider": "serper", "api_key": "srp-key-2"}),
			patch.object(web.requests, "post", return_value=serper_res) as mock_post,
		):
			out_s = web.web_search("hari ibu", limit=2)
		self.assertEqual(mock_post.call_args.args[0], "https://google.serper.dev/search")
		self.assertEqual(mock_post.call_args.kwargs["headers"]["X-API-KEY"], "srp-key-2")
		self.assertEqual(out_s["results"][0]["title"], "Hari Ibu")

		brave_res = MagicMock(ok=True)
		brave_res.json.return_value = {
			"web": {"results": [{"title": "Tren Kopi", "url": "https://example.com/c", "description": "Matcha"}]}
		}
		with (
			patch.object(web, "is_session_sensitive_tainted", return_value=False),
			patch.object(web, "get_search_config", return_value={"provider": "brave", "api_key": "brv-key-3"}),
			patch.object(web.requests, "get", return_value=brave_res) as mock_get,
		):
			out_b = web.web_search("tren kopi", limit=2)
		self.assertEqual(mock_get.call_args.args[0], "https://api.search.brave.com/res/v1/web/search")
		self.assertEqual(mock_get.call_args.kwargs["headers"]["X-Subscription-Token"], "brv-key-3")
		self.assertEqual(out_b["results"][0]["snippet"], "Matcha")

	def test_web_search_masks_api_key_on_http_error(self):
		for provider, method_name, secret in (
			("tavily", "post", "tvly-secret-xyz-1122"),
			("brave", "get", "brave-secret-xyz-9988"),
		):
			bad_res = MagicMock(ok=False, status_code=401, text=f"Invalid token {secret}")
			logged = []
			self.error_logger.stop()
			try:
				with (
					self.subTest(provider=provider),
					patch.object(web, "is_session_sensitive_tainted", return_value=False),
					patch.object(web, "get_search_config", return_value={"provider": provider, "api_key": secret}),
					patch.object(web.requests, method_name, return_value=bad_res),
					patch.object(web, "log_exception", side_effect=lambda *a, **kw: logged.append(f"{a} {kw}")),
				):
					result = web.web_search("promo akhir tahun")
			finally:
				self.error_logger.start()

			self.assertFalse(result["success"])
			self.assertEqual(result["code"], "SEARCH_FAILED")
			self.assertNotIn(secret, json.dumps(result))
			self.assertNotIn(secret, " ".join(logged))


class TestWebMarketResearchPlugin(IntegrationTestCase):
	USER = "_test.web.market@example.com"
	PLUGIN_KEY = "web-market-research"

	def setUp(self):
		super().setUp()
		self.original_commit = frappe.db.commit
		frappe.db.commit = lambda *args, **kwargs: None
		self._cleaned_up = False
		self.addCleanup(self._restore_and_rollback)
		if not frappe.db.exists("User", self.USER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": self.USER,
					"first_name": "_Test Web Market",
					"enabled": 1,
					"send_welcome_email": 0,
					"user_type": "Website User",
					"roles": [{"role": "AIOS Client"}],
				}
			).insert(ignore_permissions=True)
		frappe.set_user(self.USER)

	def _restore_and_rollback(self):
		if getattr(self, "_cleaned_up", False):
			return
		self._cleaned_up = True
		frappe.set_user("Administrator")
		for contact_name in frappe.get_all("Contact", filters={"user": self.USER}, pluck="name"):
			frappe.delete_doc("Contact", contact_name, ignore_permissions=True, force=True, delete_permanently=True)
		if frappe.db.exists("Notification Settings", self.USER):
			frappe.delete_doc("Notification Settings", self.USER, ignore_permissions=True, force=True, delete_permanently=True)
		if frappe.db.exists("User", self.USER):
			frappe.delete_doc("User", self.USER, ignore_permissions=True, force=False, delete_permanently=True)
		frappe.db.commit = self.original_commit
		frappe.db.rollback()

	def tearDown(self):
		self._restore_and_rollback()
		super().tearDown()

	def test_plugin_disabled_and_scope_are_enforced_for_web_tools(self):
		from unittest.mock import Mock, patch

		from aios_v1.setup import ensure_builtin_plugins

		ensure_builtin_plugins()
		plugin_name = frappe.db.get_value("AIOS Plugin", {"plugin_key": self.PLUGIN_KEY}, "name")
		plugin = frappe.get_doc("AIOS Plugin", plugin_name)
		context = {
			"user": self.USER,
			"allowed_company": "_Test Company",
			"branch": "finance",
			"worker_key": "manager",
		}
		for tool_name in ("web_fetch", "web_search"):
			with (
				self.subTest(tool=tool_name),
				patch.dict(_TOOL_REGISTRY, {tool_name: {**_TOOL_REGISTRY[tool_name], "func": Mock()}}),
			):
				probe = _TOOL_REGISTRY[tool_name]["func"]
				plugin.enabled = 0
				plugin.save(ignore_permissions=True)
				self.assertNotIn(
					tool_name,
					{schema["function"]["name"] for schema in get_tools_schema_for_worker("finance")},
				)
				self.assertEqual(
					json.loads(execute_tool(tool_name, "{}", context=context))["code"],
					"PLUGIN_DISABLED",
				)
				plugin.enabled = 1
				plugin.set("scopes", [{"scope_type": "branch", "scope_key": "sales", "enabled": 1}])
				plugin.save(ignore_permissions=True)
				self.assertNotIn(
					tool_name,
					{schema["function"]["name"] for schema in get_tools_schema_for_worker("finance")},
				)
				self.assertEqual(
					json.loads(execute_tool(tool_name, "{}", context=context))["code"],
					"PLUGIN_SCOPE_DENIED",
				)
				probe.assert_not_called()
