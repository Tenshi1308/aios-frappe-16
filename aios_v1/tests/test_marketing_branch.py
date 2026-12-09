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
		self.assertIn("flat editorial typography", designer_prompt)
		self.assertNotIn("floating pill", designer_prompt.lower())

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
			return iter(["Poster sudah siap ditinjau."])

		structured_brief = json.dumps(
			{
				"approved_by_user": True,
				"missing_requirement": None,
				"design_plan_summary": "Tema promo tanpa teks",
				"prompt": "Studio product shot on stone surface without text",
				"aspect_ratio": "1:1",
				"style_key": "minimalist-clean",
				"file_name": None,
				"scene_overrides": {
					"camera_angle": None,
					"lighting": None,
					"layout_pattern": None,
					"product_placement": None,
					"typography_zone": None,
					"badge_placement": None,
					"prompt_guidance": None,
				},
			}
		)

		with (
			patch("aios_v1.managers.base_manager.chat_stream", side_effect=dispatch_stream),
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", return_value=structured_brief),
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

	def test_generate_marketing_poster_schema_injects_dynamic_style_enum_without_empty_enum(self):
		from aios_v1.lib.marketing_styles import list_poster_style_keys

		schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		poster_tool = next(s for s in schemas if s["function"]["name"] == "generate_marketing_poster")
		props = poster_tool["function"]["parameters"]["properties"]
		self.assertIn("style_key", props)
		self.assertIn("style_reference_file_id", props)
		self.assertEqual(props["style_key"].get("enum"), list_poster_style_keys())
		self.assertEqual(len(props["style_key"]["enum"]), 7)

		with patch("aios_v1.lib.marketing_styles.list_poster_style_keys", return_value=[]):
			empty_schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		empty_poster = next(s for s in empty_schemas if s["function"]["name"] == "generate_marketing_poster")
		self.assertNotIn("enum", empty_poster["function"]["parameters"]["properties"]["style_key"])

		from aios_v1.lib.workspace import WorkspaceError

		with (
			patch(
				"aios_v1.lib.marketing_styles.list_poster_style_keys",
				side_effect=WorkspaceError(500, "STYLES_CATALOG_UNAVAILABLE", "Rusak"),
			),
			patch("aios_v1.lib.tool_registry.log_exception") as mock_log_schema,
		):
			err_schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		err_poster = next(s for s in err_schemas if s["function"]["name"] == "generate_marketing_poster")
		self.assertNotIn("enum", err_poster["function"]["parameters"]["properties"]["style_key"])
		mock_log_schema.assert_called_once()

	def test_generate_marketing_poster_rejects_unknown_style_and_duplicate_reference(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		ctx = {
			"user": self.USER,
			"allowed_company": "_Test Company",
			"branch": "marketing",
			"worker_key": "poster-designer",
			"conversation_id": str(conv.name),
		}
		bad_style = json.loads(
			execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"design_plan_summary": "Tema promo",
						"prompt": "Poster promo",
						"approved_by_user": True,
						"style_key": "gaya-fiktif",
					}
				),
				context=ctx,
			)
		)
		self.assertEqual(bad_style["code"], "STYLE_NOT_FOUND")
		self.assertIn("minimalist-clean", bad_style["error"])

		dup_ref = json.loads(
			execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"style_reference_file_id": ref_id,
						"design_plan_summary": "Tema promo",
						"prompt": "Poster promo",
						"approved_by_user": True,
					}
				),
				context=ctx,
			)
		)
		self.assertEqual(dup_ref["code"], "DUPLICATE_REFERENCE_IMAGE")

	def test_generate_marketing_poster_style_key_uses_single_product_ref_and_blueprint_without_duplicating_retries(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		captured_calls = []

		def fake_generate(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			captured_calls.append({"prompt": prompt, "refs": list(reference_images or []), "aspect_ratio": aspect_ratio})
			return {"bytes": _png_bytes((20, 120, 80)), "mime": "image/png", "provider": "cloudflare_workers_ai", "model": "flux-2-klein-4b"}

		verify_seq = [
			{"passed": False, "product_match": True, "label_readable": False, "no_garbled_text": True, "issues": ["Label sedikit buram"]},
			{"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
		]
		ctx = {
			"user": self.USER,
			"allowed_company": "_Test Company",
			"branch": "marketing",
			"worker_key": "poster-designer",
			"conversation_id": str(conv.name),
		}
		with (
			patch("aios_v1.lib.marketing_poster_tool.get_image_config") as mock_img_cfg,
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_generate),
			patch("aios_v1.lib.marketing_poster_tool.verify_poster", side_effect=verify_seq),
		):
			raw = execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"style_key": "luxury-premium",
						"design_plan_summary": "Tema: Malam Eksklusif\nHeadline Utama: \"LUXE EDITION\"\nRasio Aspek: 4:5",
						"prompt": "Dark luxury product advertisement with warm golden rim light",
						"approved_by_user": True,
						"aspect_ratio": "4:5",
					}
				),
				context=ctx,
			)
		mock_img_cfg.assert_not_called()
		res = json.loads(raw)
		self.assertEqual(res["status"], "created")
		self.assertEqual(len(captured_calls), 2)
		self.assertEqual(len(captured_calls[0]["refs"]), 1)
		self.assertNotIn("image 1", captured_calls[0]["prompt"])
		self.assertNotIn("second image", captured_calls[0]["prompt"])
		self.assertIn("4:5", captured_calls[0]["prompt"])
		self.assertIn("Layout Pattern:", captured_calls[0]["prompt"])
		self.assertIn("Typography Zone:", captured_calls[0]["prompt"])
		# Retry must not duplicate the opening preservation block.
		self.assertEqual(
			captured_calls[1]["prompt"].count("Layout Pattern:"),
			captured_calls[0]["prompt"].count("Layout Pattern:"),
		)
		self.assertIn("Mandatory visual corrections from previous QA check:", captured_calls[1]["prompt"])
		self._track_url(res["artifact"]["file_url"], res["artifact"]["file_name"])

		# No-text design plan omits Typography Zone & Badge Placement while still sending 1 product ref.
		captured_calls.clear()
		with (
			patch("aios_v1.lib.marketing_poster_tool.get_image_config") as mock_img_cfg_notext,
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_generate),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			raw_notext = execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"style_key": "promotional-pop",
						"design_plan_summary": "Tema: Promo Tanpa Teks\nHeadline Utama: Tanpa teks\nRasio Aspek: 1:1",
						"prompt": "Vibrant studio product composition without text",
						"approved_by_user": True,
					}
				),
				context=ctx,
			)
		mock_img_cfg_notext.assert_not_called()
		res_notext = json.loads(raw_notext)
		self.assertEqual(res_notext["status"], "created")
		self.assertEqual(len(captured_calls[0]["refs"]), 1)
		self.assertIn("Layout Pattern:", captured_calls[0]["prompt"])
		self.assertNotIn("Typography Zone:", captured_calls[0]["prompt"])
		self.assertNotIn("Badge Placement:", captured_calls[0]["prompt"])
		self._track_url(res_notext["artifact"]["file_url"], res_notext["artifact"]["file_name"])

	def test_generate_marketing_poster_isolates_style_reference_file_id_and_prioritizes_over_style_key(self):
		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		style_saved = save_private_file(f"insp_{uuid.uuid4().hex[:6]}.png", _png_bytes((10, 20, 30)), conv.name, self.USER)
		self._track_url(style_saved["file_url"], style_saved["file_name"])

		other_user = "_test.marketing.other@example.com"
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", other_user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": other_user,
					"first_name": "_Test Other Mkt",
					"enabled": 1,
					"send_welcome_email": 0,
					"user_type": "Website User",
					"aios_status": "Active",
					"roles": [{"role": "AIOS Client"}],
				}
			).insert(ignore_permissions=True)
		other_conv = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": other_user, "branch": "marketing", "title": "Other"}
		).insert(ignore_permissions=True)
		frappe.set_user(other_user)
		other_style = save_private_file(f"other_{uuid.uuid4().hex[:6]}.png", _png_bytes((200, 10, 10)), other_conv.name, other_user)
		self._track_url(other_style["file_url"], other_style["file_name"])

		try:
			frappe.set_user(self.USER)
			ctx = {
				"user": self.USER,
				"allowed_company": "_Test Company",
				"branch": "marketing",
				"worker_key": "poster-designer",
				"conversation_id": str(conv.name),
			}
			denied = json.loads(
				execute_tool(
					"generate_marketing_poster",
					json.dumps(
						{
							"reference_file_id": ref_id,
							"style_reference_file_id": other_style["file_id"],
							"design_plan_summary": "Tema custom",
							"prompt": "Custom style",
							"approved_by_user": True,
						}
					),
					context=ctx,
				)
			)
			self.assertEqual(denied["code"], "FILE_FORBIDDEN")

			captured = {}

			def fake_gen(prompt, reference_images=None, aspect_ratio="1:1", size=None):
				captured["prompt"] = prompt
				captured["refs"] = list(reference_images or [])
				return {"bytes": _png_bytes((50, 150, 90)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

			with (
				patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "agnes_ai"}),
				patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
				patch(
					"aios_v1.lib.marketing_poster_tool.verify_poster",
					return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
				),
			):
				ok = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"style_reference_file_id": style_saved["file_id"],
								"style_key": "",
								"design_plan_summary": "Tema custom inspirasi",
								"prompt": "Poster inspired by user photo",
								"approved_by_user": True,
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(ok["status"], "created")
			self.assertEqual(len(captured["refs"]), 2)
			self.assertEqual(captured["refs"][1]["file_name"], style_saved["file_name"])
			self.assertIn("first image", captured["prompt"])
			self.assertIn("second image", captured["prompt"])
			self.assertNotIn("Layout Pattern:", captured["prompt"])
			self._track_url(ok["artifact"]["file_url"], ok["artifact"]["file_name"])

			with (
				patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "cloudflare_workers_ai"}),
				patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
				patch(
					"aios_v1.lib.marketing_poster_tool.verify_poster",
					return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
				),
			):
				ok_cf = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"style_reference_file_id": style_saved["file_id"],
								"design_plan_summary": "Tema custom inspirasi CF",
								"prompt": "Poster inspired by user photo on CF",
								"approved_by_user": True,
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(ok_cf["status"], "created")
			self.assertEqual(len(captured["refs"]), 2)
			self.assertIn("image 0", captured["prompt"])
			self.assertIn("image 1", captured["prompt"])
			self._track_url(ok_cf["artifact"]["file_url"], ok_cf["artifact"]["file_name"])

			with (
				patch(
					"aios_v1.lib.marketing_poster_tool.get_image_config",
					side_effect=frappe.ValidationError("Image Provider belum diisi di AIOS Setting."),
				),
				patch("aios_v1.lib.marketing_poster_tool.log_exception") as mock_log_cfg,
			):
				cfg_err = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"style_reference_file_id": style_saved["file_id"],
								"design_plan_summary": "Tema custom inspirasi",
								"prompt": "Poster inspired by user photo",
								"approved_by_user": True,
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(cfg_err["code"], "IMAGE_CONFIG_INVALID")
			mock_log_cfg.assert_called_once()
		finally:
			frappe.set_user("Administrator")
			for conv_name in frappe.get_all("AIOS Conversation", filters={"user": other_user}, pluck="name"):
				frappe.delete_doc("AIOS Conversation", conv_name, ignore_permissions=True, force=True, delete_permanently=True)
			if frappe.db.exists("User", other_user):
				frappe.delete_doc("User", other_user, ignore_permissions=True, force=False, delete_permanently=True)
			frappe.set_user(self.USER)

	def test_marketing_sop_and_manager_context_include_momentum_and_dynamic_styles_without_podium_bias(self):
		from pathlib import Path

		conv, _ = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")
		persona = mgr.manager_persona()
		skills_dir = Path(__file__).resolve().parents[1] / "skills" / "marketing"
		manager_sop = (skills_dir / "marketing_manager" / "poster-campaign-workflow.md").read_text(encoding="utf-8")

		self.assertNotIn("podium", persona.lower())
		self.assertNotIn("podium", manager_sop.lower())
		self.assertIn("Hari Raya", manager_sop)
		self.assertIn("Momentum Komersial", manager_sop)
		self.assertIn("Tren Sosial", manager_sop)

		captured_messages = []

		def fake_stream(messages, usage=None, tools=None, tool_calls=None):
			captured_messages.extend(messages)
			if usage is not None:
				usage.update({"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7, "finish_reason": "stop"})
			yield "Silakan pilih gaya."

		with patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_stream):
			list(
				mgr.handle_stream(
					user_message="Bantu pilih gaya",
					conversation_id=int(conv.name),
					user=self.USER,
					attachments=[],
				)
			)

		sys_prompt = captured_messages[0]["content"]
		self.assertIn("minimalist-clean", sys_prompt)
		self.assertIn("promotional-pop", sys_prompt)
		self.assertIn("style_reference_file_id", sys_prompt)

	def test_generate_marketing_poster_scene_overrides_replaces_style_defaults_without_conflict(self):
		from pathlib import Path

		from aios_v1.lib.marketing_styles import OVERRIDABLE_STYLE_FIELDS, get_poster_style

		schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		poster_tool = next(s for s in schemas if s["function"]["name"] == "generate_marketing_poster")
		params = poster_tool["function"]["parameters"]
		props = params["properties"]
		self.assertIn("scene_overrides", props)
		self.assertNotIn("scene_overrides", params.get("required") or [])
		self.assertEqual(props["scene_overrides"].get("type"), "object")
		override_props = props["scene_overrides"].get("properties") or {}
		for field in OVERRIDABLE_STYLE_FIELDS:
			self.assertIn(field, override_props)
			self.assertEqual(override_props[field].get("type"), ["string", "null"])

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		style_ref_saved = save_private_file(f"insp_{uuid.uuid4().hex[:6]}.png", _png_bytes((20, 40, 80)), conv.name, self.USER)
		self._track_url(style_ref_saved["file_url"], style_ref_saved["file_name"])
		captured_prompts: list[str] = []

		def fake_generate(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			captured_prompts.append(prompt)
			return {"bytes": _png_bytes((15, 110, 95)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

		ctx = {
			"user": self.USER,
			"allowed_company": "_Test Company",
			"branch": "marketing",
			"worker_key": "poster-designer",
			"conversation_id": str(conv.name),
		}
		base_style = get_poster_style("minimalist-clean")
		self.assertIsNotNone(base_style)

		with (
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_generate),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			raw = execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"style_key": "minimalist-clean",
						"design_plan_summary": "Tema: Laptop Pro\nHeadline Utama: \"WORK SMART\"\nRasio Aspek: 4:5",
						"prompt": "Sleek laptop rotated slightly toward the right under sunset rim lighting",
						"approved_by_user": True,
						"aspect_ratio": "4:5",
						"scene_overrides": {
							"camera_angle": "Dynamic three-quarter low angle facing right shot on 35mm lens",
							"lighting": "Dramatic warm sunset rim light from the right",
							"typography_zone": None,
							"unknown_extra": "should-be-ignored",
						},
					}
				),
				context=ctx,
			)
		res = json.loads(raw)
		self.assertEqual(res["status"], "created")
		self._track_url(res["artifact"]["file_url"], res["artifact"]["file_name"])
		prompt_out = captured_prompts[0]
		self.assertIn("Camera Angle: Dynamic three-quarter low angle facing right shot on 35mm lens", prompt_out)
		self.assertIn("Lighting: Dramatic warm sunset rim light from the right", prompt_out)
		self.assertNotIn(base_style["camera_angle"], prompt_out)
		self.assertNotIn(base_style["lighting"], prompt_out)
		self.assertIn(base_style["layout_pattern"], prompt_out)
		self.assertIn(base_style["typography_zone"], prompt_out)
		self.assertNotIn("should-be-ignored", prompt_out)
		self.assertIn("3D", prompt_out)

		# Branch style_reference_file_id also keeps 3D angle/orientation flexibility and applies overrides.
		captured_prompts.clear()
		with (
			patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "agnes_ai"}),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_generate),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			raw_ref = execute_tool(
				"generate_marketing_poster",
				json.dumps(
					{
						"reference_file_id": ref_id,
						"style_reference_file_id": style_ref_saved["file_id"],
						"design_plan_summary": "Tema: Custom angle\nHeadline Utama: Tanpa teks\nRasio Aspek: 1:1",
						"prompt": "Product rotated right on textured studio surface",
						"approved_by_user": True,
						"scene_overrides": {"camera_angle": "Side-angle 45-degree shot facing right"},
					}
				),
				context=ctx,
			)
		res_ref = json.loads(raw_ref)
		self.assertEqual(res_ref["status"], "created")
		self._track_url(res_ref["artifact"]["file_url"], res_ref["artifact"]["file_name"])
		self.assertIn("3D", captured_prompts[0])
		self.assertIn("Camera Angle: Side-angle 45-degree shot facing right", captured_prompts[0])

		designer_sop = (
			Path(__file__).resolve().parents[1] / "skills" / "marketing" / "poster_designer" / "poster-generation.md"
		).read_text(encoding="utf-8")
		self.assertIn("scene_overrides", designer_sop)

	def test_marketing_markdown_image_sanitizer_strips_images_across_sse_chunks_and_saves_clean_message(self):
		from aios_v1.managers.base_manager import sanitize_marketing_markdown_images

		sample = (
			"Poster promosi Anda sudah siap [Catatan: rasio 4:5].\n\n"
			"![Poster Estetik Laptop Modern](file-api/private/files/poster-1234567890.png)\n\n"
			"!Poster Estetik Laptop\n"
			"[file-api-987654]\n\n"
			"Silakan cek detail di [katalog resmi](https://example.com) ya [Opsional]."
		)
		cleaned = sanitize_marketing_markdown_images(sample)
		self.assertNotIn("![", cleaned)
		self.assertNotIn("!Poster Estetik Laptop", cleaned)
		self.assertNotIn("file-api", cleaned)
		self.assertIn("[Catatan: rasio 4:5]", cleaned)
		self.assertIn("[Opsional]", cleaned)
		self.assertIn("[katalog resmi](https://example.com)", cleaned)

		conv, _ = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")
		stream_text = (
			"Poster laptop Anda sudah siap [Rasio 4:5].\n\n"
			"![Poster Estetik Laptop Modern Minimalis](file-api/private/files/poster-12345678901234567890.png)\n\n"
			"!Poster Estetik Laptop\n"
			"[file-api-9988776655]\n"
			"Silakan ditinjau pada pratinjau di atas ya [Opsional]."
		)
		chunked = [stream_text[i : i + 11] for i in range(0, len(stream_text), 11)]

		def fake_stream(messages, usage=None, tools=None, tool_calls=None):
			if usage is not None:
				usage.update({"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30, "finish_reason": "stop"})
			yield from chunked

		with patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_stream):
			events = list(
				mgr.handle_stream(
					user_message="Tampilkan hasilnya",
					conversation_id=int(conv.name),
					user=self.USER,
					attachments=[],
				)
			)

		emitted_deltas = []
		for ev in events:
			if ev.startswith("data: "):
				payload = json.loads(ev[6:])
				if payload.get("type") == "delta":
					emitted_deltas.append(payload.get("text", ""))
		combined_sse = "".join(emitted_deltas)
		self.assertNotIn("![", combined_sse)
		self.assertNotIn("!Poster", combined_sse)
		self.assertNotIn("file-api", combined_sse)
		self.assertIn("Poster laptop Anda sudah siap [Rasio 4:5].", combined_sse)
		self.assertIn("Silakan ditinjau pada pratinjau di atas ya [Opsional].", combined_sse)

		saved_msgs = frappe.get_all(
			"AIOS Message",
			filters={"conversation": str(conv.name), "role": "manager"},
			fields=["content"],
			order_by="creation desc",
			limit=1,
		)
		self.assertTrue(saved_msgs)
		saved_content = saved_msgs[0]["content"]
		self.assertNotIn("![", saved_content)
		self.assertNotIn("!Poster", saved_content)
		self.assertNotIn("file-api", saved_content)
		self.assertEqual(saved_content, combined_sse)

	def test_poster_designer_workflow_precondition_fails_fast_without_llm_call(self):
		from aios_v1.lib.marketing_poster_workflow import run_poster_designer_workflow

		conv = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.USER, "branch": "marketing", "title": "Precond Test"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": str(conv.name),
				"role": "manager",
				"worker_key": "manager",
				"content": "Design Plan 6 poin. Setuju?",
			}
		).insert(ignore_permissions=True)

		mgr = get_manager("marketing")
		usage_records: list[dict] = []
		result_holder: list[str] = []

		# 0 uploads and no reference_file_id -> fail fast before calling chat_completion
		with patch("aios_v1.lib.marketing_poster_workflow.chat_completion") as mock_llm:
			events = list(
				mgr._run_subagent(
					"poster-designer",
					"Buat poster promo laptop",
					{},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=[],
				)
			)
		mock_llm.assert_not_called()
		self.assertEqual(usage_records, [])
		self.assertEqual(len(result_holder), 1)
		res_0 = json.loads(result_holder[0])
		self.assertEqual(res_0["code"], "REFERENCE_REQUIRED")
		self.assertTrue(any(ev.get("type") == "trace_subagent_result" and ev.get("status") == "failed" for ev in events))

		# >1 uploads and still no reference_file_id -> fail-closed (no guessing)
		for idx in range(2):
			up = save_private_file(f"multi_{idx}_{uuid.uuid4().hex[:4]}.png", _png_bytes(), conv.name, self.USER)
			self._track_url(up["file_url"], up["file_name"])
		usage_records.clear()
		result_holder.clear()
		with patch("aios_v1.lib.marketing_poster_workflow.chat_completion") as mock_llm:
			list(
				mgr._run_subagent(
					"poster-designer",
					"Buat poster promo laptop",
					{},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=[],
				)
			)
		mock_llm.assert_not_called()
		res_multi = json.loads(result_holder[0])
		self.assertEqual(res_multi["code"], "REFERENCE_REQUIRED")

	def test_poster_designer_workflow_auto_resolves_single_upload_emits_trace_and_enforces_postcondition(self):
		from aios_v1.lib.marketing_poster_workflow import POSTER_BRIEF_SYSTEM_NOTE

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")
		usage_records: list[dict] = []
		result_holder: list[str] = []
		created_ids: list[str] = []

		structured_reply = json.dumps(
			{
				"approved_by_user": True,
				"missing_requirement": None,
				"design_plan_summary": "1. Tema: 12.12\n2. Headline: \"12.12 SALE\"\n3. Subteks: Gratis Ongkir\n4. Konsep: lifestyle-ambient\n5. Ruang teks: atas\n6. Rasio: 1:1",
				"prompt": "Warm wooden desk commercial studio scene with sleek laptop facing right",
				"aspect_ratio": "1:1",
				"style_key": "lifestyle-ambient",
				"file_name": None,
				"scene_overrides": {
					"camera_angle": "Three-quarter angle facing right",
					"lighting": None,
					"layout_pattern": None,
					"product_placement": None,
					"typography_zone": None,
					"badge_placement": None,
					"prompt_guidance": None,
				},
			}
		)

		def fake_completion(messages, max_tokens=None, temperature=None, timeout=None, response_format=None, usage=None):
			self.assertIsInstance(response_format, dict)
			self.assertEqual(response_format.get("type"), "json_schema")
			if usage is not None:
				usage.update({"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200, "provider": "test", "model": "m-lite"})
			return structured_reply

		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", side_effect=fake_completion) as mock_comp,
			patch(
				"aios_v1.lib.marketing_poster_tool.generate_image",
				return_value={"bytes": _png_bytes((30, 90, 180)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"},
			),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			events = list(
				mgr._run_subagent(
					"poster-designer",
					"Client setuju, buatkan poster 12.12 gaya lifestyle-ambient",
					{},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=created_ids,
				)
			)

		mock_comp.assert_called_once()
		self.assertEqual(len(created_ids), 1)
		tool_events = [ev for ev in events if ev.get("type") == "trace_subagent_tool"]
		self.assertEqual(len(tool_events), 1)
		self.assertEqual(tool_events[0].get("tool"), "generate_marketing_poster")
		self.assertEqual(tool_events[0].get("args", {}).get("reference_file_id"), ref_id)
		art_events = [ev for ev in events if ev.get("type") == "artifact_created"]
		self.assertEqual(len(art_events), 1)
		self._track_url(art_events[0]["artifact"]["file_url"], art_events[0]["artifact"]["file_name"])
		res_ok = json.loads(result_holder[0])
		self.assertEqual(res_ok["status"], "success")
		self.assertTrue(res_ok["artifact_created"])
		self.assertTrue(res_ok["verification_passed"])

		# Post-condition check: if tool fails / creates 0 files, subagent must return failed (never false success)
		usage_records.clear()
		result_holder.clear()
		fail_ids: list[str] = []
		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=RuntimeError("upstream down")),
			patch("aios_v1.lib.marketing_poster_tool.log_exception"),
		):
			fail_events = list(
				mgr._run_subagent(
					"poster-designer",
					"Client setuju, buatkan poster 12.12",
					{"reference_file_id": ref_id},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=fail_ids,
				)
			)
		self.assertEqual(fail_ids, [])
		self.assertTrue(any(ev.get("type") == "trace_subagent_result" and ev.get("status") == "failed" for ev in fail_events))
		res_fail = json.loads(result_holder[0])
		self.assertEqual(res_fail["code"], "IMAGE_GENERATION_FAILED")

	def test_generate_marketing_poster_in_place_edit_sends_base_poster_and_product_without_style_blueprint(self):
		from aios_v1.lib.marketing_styles import get_poster_style

		schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		poster_tool = next(s for s in schemas if s["function"]["name"] == "generate_marketing_poster")
		params = poster_tool["function"]["parameters"]
		props = params["properties"]
		self.assertIn("revision_mode", props)
		self.assertEqual(props["revision_mode"].get("enum"), ["initial", "in_place_edit", "new_variation"])
		self.assertNotIn("revision_mode", params.get("required") or [])
		self.assertIn("base_poster_file_id", props)
		self.assertNotIn("base_poster_file_id", params.get("required") or [])

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		base_poster = save_private_file(f"base_{uuid.uuid4().hex[:6]}.png", _png_bytes((11, 22, 33)), conv.name, self.USER)
		self._track_url(base_poster["file_url"], base_poster["file_name"])
		extra_style_ref = save_private_file(f"stref_{uuid.uuid4().hex[:6]}.png", _png_bytes((44, 55, 66)), conv.name, self.USER)
		self._track_url(extra_style_ref["file_url"], extra_style_ref["file_name"])

		other_user = "_test.mkt.edit.other@example.com"
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", other_user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": other_user,
					"first_name": "_Test Edit Other",
					"enabled": 1,
					"send_welcome_email": 0,
					"user_type": "Website User",
					"aios_status": "Active",
					"roles": [{"role": "AIOS Client"}],
				}
			).insert(ignore_permissions=True)
		other_conv = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": other_user, "branch": "marketing", "title": "Other Edit"}
		).insert(ignore_permissions=True)
		frappe.set_user(other_user)
		other_poster = save_private_file(f"op_{uuid.uuid4().hex[:6]}.png", _png_bytes((99, 10, 10)), other_conv.name, other_user)
		self._track_url(other_poster["file_url"], other_poster["file_name"])

		try:
			frappe.set_user(self.USER)
			ctx = {
				"user": self.USER,
				"allowed_company": "_Test Company",
				"branch": "marketing",
				"worker_key": "poster-designer",
				"conversation_id": str(conv.name),
			}

			dup_base = json.loads(
				execute_tool(
					"generate_marketing_poster",
					json.dumps(
						{
							"reference_file_id": ref_id,
							"base_poster_file_id": ref_id,
							"revision_mode": "in_place_edit",
							"design_plan_summary": "Tema edit",
							"prompt": "Rotate laptop right",
							"approved_by_user": True,
						}
					),
					context=ctx,
				)
			)
			self.assertEqual(dup_base["code"], "DUPLICATE_REFERENCE_IMAGE")

			denied_base = json.loads(
				execute_tool(
					"generate_marketing_poster",
					json.dumps(
						{
							"reference_file_id": ref_id,
							"base_poster_file_id": other_poster["file_id"],
							"revision_mode": "in_place_edit",
							"design_plan_summary": "Tema edit",
							"prompt": "Rotate laptop right",
							"approved_by_user": True,
						}
					),
					context=ctx,
				)
			)
			self.assertEqual(denied_base["code"], "FILE_FORBIDDEN")

			with (
				patch(
					"aios_v1.lib.marketing_poster_tool.get_image_config",
					side_effect=frappe.ValidationError("Image Provider belum diisi."),
				),
				patch("aios_v1.lib.marketing_poster_tool.log_exception") as mock_log_cfg,
			):
				cfg_err = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"base_poster_file_id": base_poster["file_id"],
								"revision_mode": "in_place_edit",
								"design_plan_summary": "Tema edit",
								"prompt": "Rotate laptop right",
								"approved_by_user": True,
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(cfg_err["code"], "IMAGE_CONFIG_INVALID")
			mock_log_cfg.assert_called_once()

			captured = {}

			def fake_gen(prompt, reference_images=None, aspect_ratio="1:1", size=None):
				captured["prompt"] = prompt
				captured["refs"] = list(reference_images or [])
				return {"bytes": _png_bytes((70, 140, 210)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

			tech_style = get_poster_style("futuristic-tech")
			self.assertIsNotNone(tech_style)

			with (
				patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "agnes_ai"}),
				patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
				patch(
					"aios_v1.lib.marketing_poster_tool.verify_poster",
					return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
				),
			):
				ok_edit = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"base_poster_file_id": base_poster["file_id"],
								"style_reference_file_id": extra_style_ref["file_id"],
								"style_key": "futuristic-tech",
								"revision_mode": "in_place_edit",
								"design_plan_summary": "Tema: Year-End\nHeadline: \"YEAR-END TECH SALE\"",
								"prompt": "Rotate only the laptop 3D orientation to face right",
								"approved_by_user": True,
								"scene_overrides": {"camera_angle": "Three-quarter right-facing laptop angle"},
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(ok_edit["status"], "created")
			self._track_url(ok_edit["artifact"]["file_url"], ok_edit["artifact"]["file_name"])
			self.assertEqual(len(captured["refs"]), 2)
			self.assertEqual(captured["refs"][0]["file_name"], base_poster["file_name"])
			self.assertEqual(captured["refs"][1]["file_name"], frappe.db.get_value("File", ref_id, "file_name"))
			self.assertIn("first image", captured["prompt"])
			self.assertIn("second image", captured["prompt"])
			self.assertIn("while keeping all requested text crisp and accurately spelled", captured["prompt"])
			self.assertIn("Camera Angle: Three-quarter right-facing laptop angle", captured["prompt"])
			self.assertNotIn(tech_style["layout_pattern"], captured["prompt"])
			self.assertNotIn(tech_style["lighting"], captured["prompt"])

			# Cloudflare image 0 / image 1 numbering in in_place_edit
			with (
				patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "cloudflare_workers_ai"}),
				patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
				patch(
					"aios_v1.lib.marketing_poster_tool.verify_poster",
					return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
				),
			):
				ok_cf = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"base_poster_file_id": base_poster["file_id"],
								"revision_mode": "in_place_edit",
								"design_plan_summary": "Tema: Year-End",
								"prompt": "Rotate only the laptop right",
								"approved_by_user": True,
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(ok_cf["status"], "created")
			self._track_url(ok_cf["artifact"]["file_url"], ok_cf["artifact"]["file_name"])
			self.assertIn("image 0", captured["prompt"])
			self.assertIn("image 1", captured["prompt"])

			# new_variation uses only product reference + style blueprint
			with (
				patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
				patch(
					"aios_v1.lib.marketing_poster_tool.verify_poster",
					return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
				),
			):
				ok_var = json.loads(
					execute_tool(
						"generate_marketing_poster",
						json.dumps(
							{
								"reference_file_id": ref_id,
								"base_poster_file_id": base_poster["file_id"],
								"style_key": "futuristic-tech",
								"revision_mode": "new_variation",
								"design_plan_summary": "Tema: New style",
								"prompt": "Brand new futuristic stage",
								"approved_by_user": True,
							}
						),
						context=ctx,
					)
				)
			self.assertEqual(ok_var["status"], "created")
			self._track_url(ok_var["artifact"]["file_url"], ok_var["artifact"]["file_name"])
			self.assertEqual(len(captured["refs"]), 1)
			self.assertIn(tech_style["layout_pattern"], captured["prompt"])
		finally:
			frappe.set_user("Administrator")
			for conv_name in frappe.get_all("AIOS Conversation", filters={"user": other_user}, pluck="name"):
				frappe.delete_doc("AIOS Conversation", conv_name, ignore_permissions=True, force=True, delete_permanently=True)
			if frappe.db.exists("User", other_user):
				frappe.delete_doc("User", other_user, ignore_permissions=True, force=False, delete_permanently=True)
			frappe.set_user(self.USER)

	def test_poster_designer_workflow_in_place_edit_auto_resolves_latest_generated_poster_and_falls_back_to_initial(self):
		from aios_v1.lib.marketing_poster_workflow import build_poster_brief_response_format

		schema = build_poster_brief_response_format()["json_schema"]["schema"]
		self.assertIn("revision_mode", schema["required"])
		self.assertEqual(schema["properties"]["revision_mode"].get("enum"), ["initial", "in_place_edit", "new_variation"])

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")
		usage_records: list[dict] = []
		result_holder: list[str] = []
		created_ids: list[str] = []
		captured_gen_refs: list[list[str]] = []

		edit_brief = json.dumps(
			{
				"revision_mode": "in_place_edit",
				"approved_by_user": True,
				"missing_requirement": None,
				"design_plan_summary": "1. Tema: Year-End\n2. Headline: \"YEAR-END SALE\"",
				"prompt": "Keep background identical and rotate laptop right",
				"aspect_ratio": "1:1",
				"style_key": "futuristic-tech",
				"file_name": None,
				"scene_overrides": {
					"camera_angle": "Three-quarter right-facing view",
					"lighting": None,
					"layout_pattern": None,
					"product_placement": None,
					"typography_zone": None,
					"badge_placement": None,
					"prompt_guidance": None,
				},
			}
		)

		def fake_gen(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			captured_gen_refs.append([item["file_name"] for item in (reference_images or [])])
			return {"bytes": _png_bytes((20, 80, 150)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

		# 1. No generated poster yet -> safely falls back to "initial" (1 ref: product photo)
		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", return_value=edit_brief),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			events_initial = list(
				mgr._run_subagent(
					"poster-designer",
					"Ubah angle laptop ke kanan",
					{"reference_file_id": ref_id},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=created_ids,
				)
			)
		tool_ev_1 = next(ev for ev in events_initial if ev.get("type") == "trace_subagent_tool")
		self.assertEqual(tool_ev_1["args"]["revision_mode"], "initial")
		self.assertNotIn("base_poster_file_id", tool_ev_1["args"])
		self.assertEqual(len(captured_gen_refs[-1]), 1)
		art_1 = next(ev for ev in events_initial if ev.get("type") == "artifact_created")
		self._track_url(art_1["artifact"]["file_url"], art_1["artifact"]["file_name"])

		# Bind generated poster from turn 1 + two newer generated posters to assistant message (just like handle_stream does)
		from aios_v1.lib.workspace import attach_private_files_to_message

		asst_msg = frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": str(conv.name),
				"role": "manager",
				"worker_key": "manager",
				"content": "Poster hasil",
			}
		).insert(ignore_permissions=True)
		attach_private_files_to_message(created_ids, asst_msg.name, str(conv.name), self.USER)
		older_gen = save_private_file(f"gen_older_{uuid.uuid4().hex[:4]}.png", _png_bytes((5, 5, 5)), conv.name, self.USER)
		newer_gen = save_private_file(f"gen_newer_{uuid.uuid4().hex[:4]}.png", _png_bytes((8, 8, 8)), conv.name, self.USER)
		for g in (older_gen, newer_gen):
			self._track_url(g["file_url"], g["file_name"])
		attach_private_files_to_message([older_gen["file_id"], newer_gen["file_id"]], asst_msg.name, str(conv.name), self.USER)

		# 2. Now generated posters exist -> workflow auto-resolves newest generated poster as base_poster_file_id
		usage_records.clear()
		result_holder.clear()
		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", return_value=edit_brief),
			patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "agnes_ai"}),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			events_edit = list(
				mgr._run_subagent(
					"poster-designer",
					"Ubah angle laptop ke kanan dari poster barusan",
					{},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=created_ids,
				)
			)
		tool_ev_2 = next(ev for ev in events_edit if ev.get("type") == "trace_subagent_tool")
		self.assertEqual(tool_ev_2["args"]["revision_mode"], "in_place_edit")
		self.assertEqual(tool_ev_2["args"]["base_poster_file_id"], newer_gen["file_id"])
		self.assertEqual(tool_ev_2["args"]["reference_file_id"], ref_id)
		self.assertEqual(len(captured_gen_refs[-1]), 2)
		self.assertEqual(captured_gen_refs[-1][0], newer_gen["file_name"])
		art_2 = next(ev for ev in events_edit if ev.get("type") == "artifact_created")
		self._track_url(art_2["artifact"]["file_url"], art_2["artifact"]["file_name"])

	def test_universal_aspect_ratio_and_actual_ratio_reporting_without_static_enum(self):
		from aios_v1.lib.marketing_poster_workflow import build_poster_brief_response_format

		schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		poster_tool = next(s for s in schemas if s["function"]["name"] == "generate_marketing_poster")
		tool_ratio_schema = poster_tool["function"]["parameters"]["properties"]["aspect_ratio"]
		self.assertNotIn("enum", tool_ratio_schema)

		brief_schema = build_poster_brief_response_format()["json_schema"]["schema"]
		self.assertNotIn("enum", brief_schema["properties"]["aspect_ratio"])

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		mgr = get_manager("marketing")
		usage_records: list[dict] = []
		result_holder: list[str] = []
		created_ids: list[str] = []

		brief_json = json.dumps(
			{
				"revision_mode": "initial",
				"approved_by_user": True,
				"missing_requirement": None,
				"design_plan_summary": "1. Tema: Natal\n2. Headline: \"Selamat Hari Natal\"",
				"prompt": "Minimalist Christmas light wood product stage",
				"aspect_ratio": "4:5",
				"style_key": "minimalist-clean",
				"file_name": None,
				"scene_overrides": {
					"camera_angle": None,
					"lighting": None,
					"layout_pattern": None,
					"product_placement": None,
					"typography_zone": None,
					"badge_placement": "None",
					"prompt_guidance": None,
				},
			}
		)

		def fake_gen_mapped(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			return {
				"bytes": _png_bytes((220, 210, 190)),
				"mime": "image/png",
				"provider": "agnes_ai",
				"model": "agnes-image-2.5-flash",
				"aspect_ratio": "3:4",
				"requested_aspect_ratio": aspect_ratio,
			}

		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", return_value=brief_json),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen_mapped),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			events = list(
				mgr._run_subagent(
					"poster-designer",
					"Buat poster Natal 4:5",
					{"reference_file_id": ref_id},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=created_ids,
				)
			)

		tool_ev = next(ev for ev in events if ev.get("type") == "trace_subagent_tool")
		self.assertNotIn("scene_overrides", tool_ev["args"])
		parsed_out = json.loads(result_holder[0])
		self.assertIn("3:4", parsed_out["summary"])
		self.assertIn("4:5", parsed_out["summary"])
		art = next(ev for ev in events if ev.get("type") == "artifact_created")
		self._track_url(art["artifact"]["file_url"], art["artifact"]["file_name"])

	def test_spatial_recompose_releases_base_poster_keeps_style_and_prioritizes_spatial_header(self):
		from aios_v1.lib.marketing_poster_workflow import build_poster_brief_response_format
		from aios_v1.lib.marketing_styles import get_poster_style

		schemas = get_tools_schema_for_worker("marketing", "poster-designer", user=self.USER)
		poster_tool = next(s for s in schemas if s["function"]["name"] == "generate_marketing_poster")
		tool_props = poster_tool["function"]["parameters"]["properties"]
		self.assertIn("spatial_recompose", tool_props)
		self.assertEqual(tool_props["spatial_recompose"].get("type"), "boolean")

		brief_schema = build_poster_brief_response_format()["json_schema"]["schema"]
		self.assertIn("spatial_recompose", brief_schema["required"])
		self.assertEqual(brief_schema["properties"]["spatial_recompose"], {"type": "boolean"})

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		prev_gen = save_private_file(f"prev_{uuid.uuid4().hex[:5]}.png", _png_bytes((10, 20, 30)), conv.name, self.USER)
		self._track_url(prev_gen["file_url"], prev_gen["file_name"])
		asst_msg = frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": str(conv.name),
				"role": "manager",
				"worker_key": "manager",
				"content": "Poster lama",
			}
		).insert(ignore_permissions=True)
		from aios_v1.lib.workspace import attach_private_files_to_message

		attach_private_files_to_message([prev_gen["file_id"]], asst_msg.name, str(conv.name), self.USER)

		mgr = get_manager("marketing")
		usage_records: list[dict] = []
		result_holder: list[str] = []
		created_ids: list[str] = []
		captured_calls: list[dict] = []

		recompose_brief = json.dumps(
			{
				"revision_mode": "in_place_edit",
				"spatial_recompose": True,
				"approved_by_user": True,
				"missing_requirement": None,
				"design_plan_summary": "1. Tema: 12.12\n2. Headline: \"12.12 FREE ONGKIR\"\n4. Konsep: futuristic-tech laptop menghadap ke kanan",
				"prompt": "Sleek futuristic tech studio with electric blue lighting, laptop oriented facing right",
				"aspect_ratio": "1:1",
				"style_key": "futuristic-tech",
				"file_name": None,
				"scene_overrides": {
					"camera_angle": "Three-quarter front-right view rotated so the laptop screen faces right",
					"lighting": None,
					"layout_pattern": "Asymmetrical split composition with typography on upper-left and laptop on right",
					"product_placement": "Anchored in lower-right with open screen facing cleanly towards the right",
					"typography_zone": None,
					"badge_placement": None,
					"prompt_guidance": None,
				},
			}
		)

		def fake_gen(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			captured_calls.append({"prompt": prompt, "refs": [r["file_name"] for r in (reference_images or [])]})
			return {"bytes": _png_bytes((40, 100, 200)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

		tech_style = get_poster_style("futuristic-tech")
		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", return_value=recompose_brief),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={"passed": True, "product_match": True, "label_readable": True, "no_garbled_text": True, "issues": []},
			),
		):
			events = list(
				mgr._run_subagent(
					"poster-designer",
					"Balik arah hadap laptop ke kanan tanpa mengubah gaya futuristic-tech",
					{"reference_file_id": ref_id},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=created_ids,
				)
			)

		tool_ev = next(ev for ev in events if ev.get("type") == "trace_subagent_tool")
		self.assertTrue(tool_ev["args"].get("spatial_recompose"))
		self.assertNotIn("base_poster_file_id", tool_ev["args"])
		self.assertEqual(tool_ev["args"].get("style_key"), "futuristic-tech")
		self.assertEqual(len(captured_calls[0]["refs"]), 1)
		self.assertEqual(captured_calls[0]["refs"][0], frappe.db.get_value("File", ref_id, "file_name"))

		sent_prompt = captured_calls[0]["prompt"]
		spatial_idx = sent_prompt.find("REQUIRED CAMERA & SPATIAL DIRECTION")
		preserve_idx = sent_prompt.find("faithful to the reference image")
		self.assertGreaterEqual(spatial_idx, 0)
		self.assertGreater(preserve_idx, spatial_idx)
		self.assertIn(tech_style["lighting"], sent_prompt)
		art = next(ev for ev in events if ev.get("type") == "artifact_created")
		self._track_url(art["artifact"]["file_url"], art["artifact"]["file_name"])

	def test_spatial_recompose_with_environment_poster_index_transfers_env_and_runs_pairwise_verifier(self):
		from aios_v1.lib.marketing_poster_workflow import build_poster_brief_response_format
		from aios_v1.lib.workspace import attach_private_files_to_message

		brief_schema = build_poster_brief_response_format()["json_schema"]["schema"]
		self.assertIn("environment_poster_index", brief_schema["required"])
		self.assertEqual(brief_schema["properties"]["environment_poster_index"], {"type": ["integer", "null"]})

		conv, ref_id = self._create_marketing_conv(with_prior_assistant=True)
		gen_1 = save_private_file(f"env_first_{uuid.uuid4().hex[:5]}.png", _png_bytes((10, 20, 90)), conv.name, self.USER)
		gen_2 = save_private_file(f"env_second_{uuid.uuid4().hex[:5]}.png", _png_bytes((20, 40, 120)), conv.name, self.USER)
		for item in (gen_1, gen_2):
			self._track_url(item["file_url"], item["file_name"])

		asst_msg = frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": str(conv.name),
				"role": "manager",
				"worker_key": "manager",
				"content": "Dua poster sebelumnya",
			}
		).insert(ignore_permissions=True)
		attach_private_files_to_message([gen_1["file_id"], gen_2["file_id"]], asst_msg.name, str(conv.name), self.USER)
		# Ensure distinct creation timestamps so chronological indexing (#1 vs #2) is deterministic
		frappe.db.set_value("File", gen_1["file_id"], "creation", "2026-12-09 10:00:01")
		frappe.db.set_value("File", gen_2["file_id"], "creation", "2026-12-09 10:00:02")

		mgr = get_manager("marketing")
		captured_sys = []

		def capture_mgr_stream(messages, usage=None, tools=None, tool_calls=None):
			captured_sys.append(messages[0]["content"])
			if usage is not None:
				usage.update({"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7, "finish_reason": "stop"})
			return iter(["Siap"])

		with patch("aios_v1.managers.base_manager.chat_stream", side_effect=capture_mgr_stream):
			list(
				mgr.handle_stream(
					user_message="cek konteks gambar",
					conversation_id=int(conv.name),
					user=self.USER,
					attachments=[],
				)
			)

		self.assertIn("ARSIP HASIL SEBELUMNYA - hanya dipakai bila client eksplisit menunjuk file ini (Hasil #1, pertama)", captured_sys[0])
		self.assertIn("ARSIP HASIL SEBELUMNYA - hanya dipakai bila client eksplisit menunjuk file ini (Hasil #2, terbaru)", captured_sys[0])

		usage_records: list[dict] = []
		result_holder: list[str] = []
		created_ids: list[str] = []
		gen_calls: list[dict] = []
		env_verify_calls: list[bytes] = []

		brief_env = json.dumps(
			{
				"revision_mode": "in_place_edit",
				"spatial_recompose": True,
				"environment_poster_index": 1,
				"approved_by_user": True,
				"missing_requirement": None,
				"design_plan_summary": "1. Tema: 12.12\n2. Headline: \"FREE ONGKIR 12.12\"\n4. Konsep: laptop menghadap kamera, environment sama persis hasil pertama",
				"prompt": "Laptop facing front camera cleanly on dark navy studio desk matching environment reference",
				"aspect_ratio": "1:1",
				"style_key": "futuristic-tech",
				"file_name": None,
				"scene_overrides": {
					"camera_angle": "Eye-level straight-on view facing directly toward camera",
					"lighting": None,
					"layout_pattern": None,
					"product_placement": "Centered facing straight forward toward camera",
					"typography_zone": None,
					"badge_placement": None,
					"prompt_guidance": None,
				},
			}
		)

		def fake_gen(prompt, reference_images=None, aspect_ratio="1:1", size=None):
			gen_calls.append({"prompt": prompt, "refs": [r["file_name"] for r in (reference_images or [])]})
			return {"bytes": _png_bytes((12, 24, 95)), "mime": "image/png", "provider": "agnes_ai", "model": "m1"}

		env_results = iter(
			[
				{
					"env_observation": "Foto 2 berlatar putih kantor, beda dengan Foto 1 biru gelap.",
					"env_match": False,
					"issues": ["Latar harus biru gelap studio seperti acuan environment"],
				},
				{
					"env_observation": "Latar studio biru gelap cocok dengan acuan.",
					"env_match": True,
					"issues": [],
				},
			]
		)

		def fake_env_verify(environment_bytes, environment_mime, generated_bytes, generated_mime, design_plan, user, branch="marketing"):
			env_verify_calls.append(environment_bytes)
			return next(env_results)

		with (
			patch("aios_v1.lib.marketing_poster_workflow.chat_completion", return_value=brief_env),
			patch("aios_v1.lib.marketing_poster_tool.get_image_config", return_value={"provider": "agnes_ai"}),
			patch("aios_v1.lib.marketing_poster_tool.generate_image", side_effect=fake_gen),
			patch(
				"aios_v1.lib.marketing_poster_tool.verify_poster",
				return_value={
					"spatial_observation": "Laptop menghadap ke kamera.",
					"passed": True,
					"product_match": True,
					"label_readable": True,
					"no_garbled_text": True,
					"issues": [],
				},
			),
			patch("aios_v1.lib.marketing_poster_tool.verify_poster_environment", side_effect=fake_env_verify),
		):
			events = list(
				mgr._run_subagent(
					"poster-designer",
					"Arahkan laptop ke kamera tapi pertahankan environment persis seperti hasil generate pertama",
					{"reference_file_id": ref_id},
					self.USER,
					usage_records,
					result_holder,
					conversation_id=int(conv.name),
					created_file_ids=created_ids,
				)
			)

		tool_ev = next(ev for ev in events if ev.get("type") == "trace_subagent_tool")
		self.assertEqual(tool_ev["args"].get("environment_reference_file_id"), gen_1["file_id"])
		self.assertNotIn("base_poster_file_id", tool_ev["args"])
		self.assertEqual(len(gen_calls), 2)
		self.assertEqual(gen_calls[0]["refs"], [frappe.db.get_value("File", ref_id, "file_name"), gen_1["file_name"]])
		self.assertIn("Latar harus biru gelap studio", gen_calls[1]["prompt"])
		self.assertEqual(len(env_verify_calls), 2)
		self.assertEqual(env_verify_calls[0], _png_bytes((10, 20, 90)))
		res_out = json.loads(result_holder[0])
		self.assertTrue(res_out["verification_passed"])
		art = next(ev for ev in events if ev.get("type") == "artifact_created")
		self._track_url(art["artifact"]["file_url"], art["artifact"]["file_name"])
