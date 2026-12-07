"""Integration tests for marketing branch, approval gate, poster tool, and multi-turn image context (Task 6)."""

import json
import os
import uuid
from io import BytesIO
from unittest.mock import patch

import frappe
from PIL import Image

from aios_v1.lib import branch_activation
from aios_v1.lib.tool_registry import execute_tool, get_tools_schema_for_worker
from aios_v1.lib.workspace import save_private_file
from aios_v1.managers import get_manager
from aios_v1.managers.base_manager import _workspace_artifact_event
from aios_v1.plugin_manager.registry import get_branch, get_worker, is_branch_enabled
from aios_v1.setup import ensure_builtin_plugins

try:
	from frappe.tests import IntegrationTestCase
except ImportError:
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


def _png_bytes(color=(30, 140, 90)) -> bytes:
	buf = BytesIO()
	Image.new("RGB", (16, 16), color=color).save(buf, format="PNG")
	return buf.getvalue()


class TestMarketingBranch(IntegrationTestCase):
	USER = "_test.marketing.branch@example.com"

	def setUp(self):
		super().setUp()
		self._orig_commit = frappe.db.commit
		frappe.db.commit = lambda *a, **k: None
		self._original_branches = set(branch_activation.get_active_branches())
		self._physical_files: list[str] = []
		self._cleaned_up = False
		self.addCleanup(self._restore_and_rollback)

		frappe.set_user("Administrator")
		if not frappe.db.exists("User", self.USER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": self.USER,
					"first_name": "_Test Marketing",
					"enabled": 1,
					"send_welcome_email": 0,
					"user_type": "Website User",
					"aios_status": "Active",
					"roles": [{"role": "AIOS Client"}],
				}
			).insert(ignore_permissions=True)
		ensure_builtin_plugins()
		self._set_active_branches(self._original_branches | {"marketing"})
		frappe.set_user(self.USER)

	def _set_active_branches(self, keys):
		prev = frappe.session.user
		frappe.set_user("Administrator")
		try:
			doc = frappe.get_single(branch_activation.DOCTYPE)
			doc.set("branches", [])
			for key in sorted(keys):
				doc.append("branches", {"branch_key": key, "enabled": 1})
			doc.seeded = 1
			doc.save(ignore_permissions=True)
			branch_activation.clear_cache()
		finally:
			frappe.set_user(prev)

	def _restore_and_rollback(self):
		if getattr(self, "_cleaned_up", False):
			return
		self._cleaned_up = True
		frappe.set_user("Administrator")
		self._set_active_branches(self._original_branches)
		for tku_name in frappe.get_all("AIOS Token Usage", filters={"user": self.USER}, pluck="name"):
			frappe.delete_doc("AIOS Token Usage", tku_name, ignore_permissions=True, force=True, delete_permanently=True)
		for conv_name in frappe.get_all("AIOS Conversation", filters={"user": self.USER}, pluck="name"):
			for msg_name in frappe.get_all("AIOS Message", filters={"conversation": conv_name}, pluck="name"):
				frappe.delete_doc("AIOS Message", msg_name, ignore_permissions=True, force=True, delete_permanently=True)
			frappe.delete_doc("AIOS Conversation", conv_name, ignore_permissions=True, force=True, delete_permanently=True)
		for cname in frappe.get_all("Contact", filters={"user": self.USER}, pluck="name"):
			frappe.delete_doc("Contact", cname, ignore_permissions=True, force=True, delete_permanently=True)
		if frappe.db.exists("Notification Settings", self.USER):
			frappe.delete_doc("Notification Settings", self.USER, ignore_permissions=True, force=True, delete_permanently=True)
		if frappe.db.exists("User", self.USER):
			frappe.delete_doc("User", self.USER, ignore_permissions=True, force=False, delete_permanently=True)
		frappe.db.commit = self._orig_commit
		frappe.db.rollback()
		for path in self._physical_files:
			try:
				os.remove(path)
			except FileNotFoundError:
				pass

	def tearDown(self):
		self._restore_and_rollback()
		super().tearDown()

	def _track_url(self, file_url: str, file_name: str):
		directory = frappe.get_site_path("private", "files")
		self._physical_files.append(os.path.join(directory, file_name))
		if file_url:
			self._physical_files.append(os.path.join(directory, os.path.basename(file_url)))

	def _create_marketing_conv(self, with_prior_assistant: bool = True):
		conv = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.USER, "branch": "marketing", "title": "Poster Test"}
		).insert(ignore_permissions=True)
		if with_prior_assistant:
			frappe.get_doc(
				{
					"doctype": "AIOS Message",
					"conversation": str(conv.name),
					"role": "manager",
					"worker_key": "manager",
					"content": "Design Plan: tema Ramadan elegan. Setuju?",
				}
			).insert(ignore_permissions=True)
		saved = save_private_file(f"ref_{uuid.uuid4().hex[:6]}.png", _png_bytes(), conv.name, self.USER)
		self._track_url(saved["file_url"], saved["file_name"])
		return conv, saved["file_id"]

	def test_marketing_branch_activation_fail_closed_and_sales_preserved(self):
		self.assertIn("marketing", branch_activation.ACTIVATABLE_BRANCHES)
		self.assertNotIn("marketing", branch_activation.LEGACY_DEFAULT_BRANCHES)

		self.assertIsNotNone(get_branch("marketing"))
		self.assertIsNotNone(get_worker("marketing", "poster-designer"))
		self.assertIsNotNone(get_worker("sales", "marketing-specialist"))

		self._set_active_branches({"sales", "finance", "accounting", "purchasing"})
		self.assertFalse(is_branch_enabled("marketing"))
		self.assertEqual(get_tools_schema_for_worker("marketing", "poster-designer"), [])
		with self.assertRaises(frappe.ValidationError):
			get_manager("marketing")

		self._set_active_branches({"sales", "finance", "accounting", "purchasing", "marketing"})
		self.assertTrue(is_branch_enabled("marketing"))
		designer_tools = {s["function"]["name"] for s in get_tools_schema_for_worker("marketing", "poster-designer")}
		manager_tools = {s["function"]["name"] for s in get_tools_schema_for_worker("marketing", "manager")}
		self.assertIn("generate_marketing_poster", designer_tools)
		self.assertNotIn("generate_marketing_poster", manager_tools)
		self.assertIn("web_search", manager_tools)

	def test_generate_marketing_poster_rejects_unapproved_or_missing_plan_turn(self):
		conv_no_reply, ref_id_0 = self._create_marketing_conv(with_prior_assistant=False)
		ctx_0 = {
			"user": self.USER,
			"allowed_company": "_Test Company",
			"branch": "marketing",
			"worker_key": "poster-designer",
			"conversation_id": str(conv_no_reply.name),
		}
		res_unapproved = json.loads(
			execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id_0,
						"design_plan_summary": "Tema promo",
						"prompt": "Poster promo",
						"approved_by_user": False,
					}
				),
				context=ctx_0,
			)
		)
		self.assertEqual(res_unapproved["code"], "APPROVAL_REQUIRED")

		res_no_prior = json.loads(
			execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id_0,
						"design_plan_summary": "Tema promo",
						"prompt": "Poster promo",
						"approved_by_user": True,
					}
				),
				context=ctx_0,
			)
		)
		self.assertEqual(res_no_prior["code"], "DESIGN_PLAN_APPROVAL_REQUIRED")

	def test_generate_marketing_poster_retries_verifier_max_2_times_and_saves_file(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		created_ids: list[str] = []
		gen_prompts: list[str] = []

		def fake_generate(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			gen_prompts.append(prompt)
			return {"bytes": _png_bytes((200, 60, 60)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

		verify_results = [
			{
				"passed": False,
				"product_match": True,
				"label_readable": False,
				"no_garbled_text": False,
				"issues": ["Label merek kurang jelas"],
			},
			{
				"passed": True,
				"product_match": True,
				"label_readable": True,
				"no_garbled_text": True,
				"issues": [],
			},
		]

		with (
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_generate),
			patch("aios_v1.lib.marketing_poster_tool.verify_poster", side_effect=verify_results) as mock_verify,
		):
			raw = execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"design_plan_summary": "Tema Ramadan warna hijau",
						"prompt": "Poster promo keripik",
						"approved_by_user": True,
						"aspect_ratio": "4:5",
					}
				),
				context={
					"user": self.USER,
					"allowed_company": "_Test Company",
					"branch": "marketing",
					"worker_key": "poster-designer",
					"conversation_id": str(conv.name),
					"_created_file_ids": created_ids,
				},
			)
		res = json.loads(raw)
		self.assertEqual(res["status"], "created")
		self.assertTrue(res["verification_passed"])
		self.assertEqual(res["verification_issues"], [])
		self.assertEqual(res["attempts"], 2)
		self.assertEqual(len(gen_prompts), 2)
		self.assertIn("Mandatory visual corrections from previous QA check:", gen_prompts[1])
		self.assertIn("Label merek kurang jelas", gen_prompts[1])
		self.assertEqual(mock_verify.call_count, 2)
		self.assertEqual(len(created_ids), 1)
		self.assertEqual(res["artifact"]["type"], "FILE")
		self.assertEqual(res["artifact"]["file_id"], created_ids[0])
		self._track_url(res["artifact"]["file_url"], res["artifact"]["file_name"])

		event = _workspace_artifact_event("generate_marketing_poster", raw)
		self.assertIsNotNone(event)
		self.assertEqual(event["type"], "artifact_created")
		self.assertEqual(event["artifact"]["file_url"], res["artifact"]["file_url"])
		self.assertEqual(event["artifact"]["format"], "png")

	def test_generate_marketing_poster_all_retries_fail_still_saves_preview_honestly(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		created_ids: list[str] = []

		with (
			patch(
				"aios_v1.lib.marketing_poster_tool.generate_image",
				return_value={"bytes": _png_bytes((90, 90, 200)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"},
			) as mock_gen,
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={
					"passed": False,
					"product_match": True,
					"label_readable": False,
					"no_garbled_text": False,
					"issues": ["Teks kecil agak buram"],
				},
			) as mock_verify,
		):
			raw = execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"design_plan_summary": "Tema minimalis",
						"prompt": "Poster minimalis",
						"approved_by_user": True,
					}
				),
				context={
					"user": self.USER,
					"allowed_company": "_Test Company",
					"branch": "marketing",
					"worker_key": "poster-designer",
					"conversation_id": str(conv.name),
					"_created_file_ids": created_ids,
				},
			)
		res = json.loads(raw)
		self.assertEqual(mock_gen.call_count, 3)
		self.assertEqual(mock_verify.call_count, 3)
		self.assertEqual(res["status"], "created")
		self.assertFalse(res["verification_passed"])
		self.assertEqual(res["verification_issues"], ["Teks kecil agak buram"])
		self.assertEqual(len(created_ids), 1)
		self._track_url(res["artifact"]["file_url"], res["artifact"]["file_name"])

	def test_handle_stream_auto_injects_capped_conversation_images_for_marketing(self):
		conv, _ = self._create_marketing_conv(with_prior_assistant=True)
		for idx in range(11):
			saved = save_private_file(f"extra_{idx}_{uuid.uuid4().hex[:4]}.png", _png_bytes(), conv.name, self.USER)
			self._track_url(saved["file_url"], saved["file_name"])

		captured_messages = []

		def fake_stream(messages, usage=None, tools=None, tool_calls=None):
			captured_messages.extend(messages)
			if usage is not None:
				usage.update({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "finish_reason": "stop"})
			yield "Siap, mari kita lanjutkan."

		mgr = get_manager("marketing")
		with patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_stream):
			list(
				mgr.handle_stream(
					user_message="Setuju, silakan buat posternya",
					conversation_id=int(conv.name),
					user=self.USER,
					attachments=[],
				)
			)

		sys_prompt = captured_messages[0]["content"]
		self.assertIn("GAMBAR TERSEDIA DI PERCAKAPAN INI", sys_prompt)
		injected_lines = [line for line in sys_prompt.splitlines() if "-> file_id:" in line]
		self.assertLessEqual(len(injected_lines), 10)

	def test_delegation_schema_locks_active_branch_and_workers_without_empty_enum(self):
		mkt_schemas = get_tools_schema_for_worker("marketing", "manager", user=self.USER)
		mkt_delegate = next(s for s in mkt_schemas if s["function"]["name"] == "orchestrator_delegate_to_subagent")
		mkt_props = mkt_delegate["function"]["parameters"]["properties"]
		self.assertEqual(mkt_props["branch"].get("enum"), ["marketing"])
		self.assertEqual(mkt_props["worker_key"].get("enum"), ["poster-designer"])

		self._set_active_branches(self._original_branches | {"accounting"})
		acc_schemas = get_tools_schema_for_worker("accounting", "manager", user=self.USER)
		acc_delegate = next(s for s in acc_schemas if s["function"]["name"] == "orchestrator_delegate_to_subagent")
		acc_props = acc_delegate["function"]["parameters"]["properties"]
		self.assertEqual(acc_props["branch"].get("enum"), ["accounting"])
		self.assertEqual(acc_props["worker_key"].get("enum"), ["accounting-manager"])

		with patch("aios_v1.plugin_manager.registry.get_branch", return_value={"key": "accounting", "workers": []}):
			workerless_schemas = get_tools_schema_for_worker("accounting", "manager", user=self.USER)
		wl_delegate = next(s for s in workerless_schemas if s["function"]["name"] == "orchestrator_delegate_to_subagent")
		wl_props = wl_delegate["function"]["parameters"]["properties"]
		self.assertEqual(wl_props["branch"].get("enum"), ["accounting"])
		self.assertNotIn("enum", wl_props["worker_key"])

	def test_handle_stream_delegation_accepts_case_variant_and_rejects_cross_branch(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")

		def run_case(branch_arg: str):
			turns = []
			snapshots = []

			def fake_chat(messages, usage=None, tools=None, tool_calls=None):
				snapshots.append(list(messages))
				if usage is not None:
					usage.update({"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7, "finish_reason": "stop"})
				turns.append(1)
				if len(turns) == 1:
					tool_calls.append(
						{
							"id": "call_mkt_del",
							"type": "function",
							"function": {
								"name": "orchestrator_delegate_to_subagent",
								"arguments": json.dumps(
									{
										"branch": branch_arg,
										"worker_key": "poster-designer",
										"task_instruction": "Buat poster promo",
										"context_data": {"reference_file_id": ref_id},
									}
								),
							},
						}
					)
					return iter(())
				return iter(["Selesai"])

			def fake_runner(worker_key_arg, instruction, context_data, user, usage_records, result_holder, **kwargs):
				result_holder.append(json.dumps({"status": "success", "summary": "OK"}))
				yield {"type": "trace_subagent_result", "agent": worker_key_arg, "status": "success"}

			with (
				patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_chat),
				patch("aios_v1.managers.base_manager.log_exception") as mock_log,
				patch.object(mgr, "_run_subagent", side_effect=fake_runner) as mock_run,
			):
				events = list(
					mgr.handle_stream(
						user_message="Sudah sesuai, lanjut",
						conversation_id=int(conv.name),
						user=self.USER,
						attachments=[],
					)
				)
			return events, mock_run, mock_log, snapshots

		events_ok, run_ok, log_ok, _ = run_case("Marketing")
		run_ok.assert_called_once()
		self.assertEqual(run_ok.call_args.args[0], "poster-designer")
		self.assertNotIn("DELEGATION_FORBIDDEN", "".join(events_ok))
		log_ok.assert_not_called()

		_events_bad, run_bad, log_bad, snaps_bad = run_case("sales")
		run_bad.assert_not_called()
		log_bad.assert_called_once()
		tool_msgs = [m for m in snaps_bad[-1] if m.get("role") == "tool"]
		self.assertTrue(tool_msgs)
		self.assertIn("DELEGATION_FORBIDDEN", tool_msgs[0]["content"])

	def test_marketing_manager_prompt_includes_current_date_branch_key_and_hides_file_id(self):
		from datetime import datetime
		from pathlib import Path
		from zoneinfo import ZoneInfo

		mgr = get_manager("marketing")
		persona = mgr.manager_persona()
		prompt = mgr.build_system_prompt(None, user=self.USER)
		today_str = datetime.now(ZoneInfo("Asia/Jakarta")).strftime("%Y-%m-%d")
		self.assertIn(f"Tanggal server saat ini: {today_str}", prompt)
		self.assertIn("kunci cabang: marketing", prompt)
		self.assertIn("file_id", persona)
		self.assertIn("tanpa teks", persona)
		self.assertIn("FOTO PRODUK ASLI", persona)
		self.assertIn("Design Plan 6 butir secara utuh", persona)

		designer_prompt = mgr.build_system_prompt(get_worker("marketing", "poster-designer"), user=self.USER)
		self.assertIn("Commercial Art Director", designer_prompt)
		self.assertIn("commercial advertising layout", designer_prompt)
		self.assertIn("floating pill/ribbon badge", designer_prompt)

		# Kalimat positif murni: hindari mengulang istilah terlarang di persona, definisi worker, & SOP marketing.
		worker_def = get_worker("marketing", "poster-designer")
		worker_text = "\n".join(
			[
				worker_def.get("description", ""),
				worker_def.get("personality", ""),
				*(worker_def.get("priorities") or []),
				*(worker_def.get("answerStructure") or []),
				*(worker_def.get("antiPatterns") or []),
			]
		)
		skills_dir = Path(__file__).resolve().parents[1] / "skills" / "marketing"
		manager_sop = (skills_dir / "marketing_manager" / "poster-campaign-workflow.md").read_text(encoding="utf-8")
		designer_sop = (skills_dir / "poster_designer" / "poster-generation.md").read_text(encoding="utf-8")
		for surface in (persona, worker_text, manager_sop, designer_sop):
			lowered = surface.lower()
			for forbidden in ("verification_passed", "verification_issues", "verification passed", "jangan"):
				self.assertNotIn(forbidden, lowered)
			self.assertNotRegex(lowered, r"\b(?:true|false)\b")
		for forbidden in ("verification_passed", "verification_issues", "verification passed"):
			self.assertNotIn(forbidden, designer_prompt.lower())

	def test_handle_stream_auto_analyzes_max_2_uploads_only_and_fails_soft(self):
		conv, _ = self._create_marketing_conv(with_prior_assistant=True)
		for idx in range(3):
			saved_up = save_private_file(f"upload_{idx}_{uuid.uuid4().hex[:4]}.png", _png_bytes(), conv.name, self.USER)
			self._track_url(saved_up["file_url"], saved_up["file_name"])

		asst_msg = frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": str(conv.name),
				"role": "manager",
				"worker_key": "manager",
				"content": "Poster sebelumnya",
			}
		).insert(ignore_permissions=True)
		gen_saved = save_private_file(f"generated_{uuid.uuid4().hex[:4]}.png", _png_bytes(), conv.name, self.USER)
		self._track_url(gen_saved["file_url"], gen_saved["file_name"])
		gen_doc = frappe.get_doc("File", gen_saved["file_id"])
		gen_doc.attached_to_doctype = "AIOS Message"
		gen_doc.attached_to_name = str(asst_msg.name)
		gen_doc.save(ignore_permissions=True)

		captured_messages = []
		analyzed_calls = []

		def fake_analyze(file_id, conversation_id, user, branch="marketing"):
			analyzed_calls.append(file_id)
			if len(analyzed_calls) == 1:
				return {
					"product_type": "Pouch snack",
					"dominant_colors": ["kuning", "merah"],
					"brand_or_text": "RenyaH",
					"recommended_palette": ["hijau zamrud", "krem"],
					"visual_summary": "Kemasan cerah kuning-merah.",
				}
			return None

		def fake_stream(messages, usage=None, tools=None, tool_calls=None):
			captured_messages.extend(messages)
			if usage is not None:
				usage.update({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "finish_reason": "stop"})
			yield "Siap disusun."

		mgr = get_manager("marketing")
		with (
			patch("aios_v1.managers.base_manager.get_or_analyze_product_image", side_effect=fake_analyze),
			patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_stream),
		):
			events = list(
				mgr.handle_stream(
					user_message="Tolong buatkan konsepnya",
					conversation_id=int(conv.name),
					user=self.USER,
					attachments=[],
				)
			)

		self.assertEqual(len(analyzed_calls), 2)
		self.assertNotIn(gen_saved["file_id"], analyzed_calls)
		sys_prompt = captured_messages[0]["content"]
		self.assertIn("Analisis visual produk:", sys_prompt)
		self.assertIn("Pouch snack", sys_prompt)
		self.assertIn("FOTO PRODUK ASLI - referensi utama", sys_prompt)
		self.assertIn("ARSIP HASIL SEBELUMNYA - hanya dipakai bila client eksplisit menunjuk file ini", sys_prompt)
		self.assertIn("Siap disusun.", "".join(events))

	def test_handle_stream_commits_before_yielding_file_artifact_created(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")
		order = []
		call_idx = {"n": 0}

		def tracked_commit(*args, **kwargs):
			order.append("commit")

		def dispatch_stream(messages, usage=None, tools=None, tool_calls=None):
			call_idx["n"] += 1
			n = call_idx["n"]
			if usage is not None:
				usage.update({"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7, "finish_reason": "stop"})
			if n == 1:
				tool_calls.append(
					{
						"id": "call_mkt_sub",
						"type": "function",
						"function": {
							"name": "orchestrator_delegate_to_subagent",
							"arguments": json.dumps(
								{
									"branch": "marketing",
									"worker_key": "poster-designer",
									"task_instruction": "Buat poster promo",
									"context_data": {"reference_file_id": ref_id},
								}
							),
						},
					}
				)
				return iter(())
			if n == 2:
				tool_calls.append(
					{
						"id": "call_gen_poster",
						"type": "function",
						"function": {
							"name": "generate_marketing_poster",
							"arguments": json.dumps(
								{
									"reference_file_id": ref_id,
									"design_plan_summary": "Tema promo tanpa teks",
									"prompt": "Studio product shot on stone podium",
									"approved_by_user": True,
								}
							),
						},
					}
				)
				return iter(())
			if n == 3:
				return iter(["Sub-agent selesai."])
			return iter(["Poster sudah siap ditinjau."])

		with (
			patch("aios_v1.managers.base_manager.chat_stream", side_effect=dispatch_stream),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", return_value={"bytes": _png_bytes((20, 120, 80)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
			patch.object(frappe.db, "commit", side_effect=tracked_commit),
		):
			for ev in mgr.handle_stream(
				user_message="Setuju buat posternya",
				conversation_id=int(conv.name),
				user=self.USER,
				attachments=[],
			):
				if '"artifact_created"' in ev:
					order.append("artifact_created")
					payload = json.loads(ev.split("data: ", 1)[1])
					self._track_url(payload["artifact"]["file_url"], payload["artifact"]["file_name"])

		self.assertIn("artifact_created", order)
		idx_art = order.index("artifact_created")
		self.assertGreater(idx_art, 0)
		self.assertEqual(order[idx_art - 1], "commit")
