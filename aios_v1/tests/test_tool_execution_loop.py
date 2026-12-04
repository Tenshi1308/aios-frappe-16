"""Tool-call SSE parsing and BaseManager execution loop integration tests."""

import json
from copy import deepcopy
from unittest.mock import MagicMock, patch

import frappe

from aios_v1.lib.context_manager import UNTRUSTED_TOOL_CLOSE_TAG, UNTRUSTED_TOOL_OPEN_PREFIX, unwrap_untrusted_tool_result
from aios_v1.lib.llm_client import chat_stream
from aios_v1.managers.base_manager import MAX_TOOL_ROUNDS, BaseManager

try:
    from frappe.tests import IntegrationTestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


class TestToolExecutionLoop(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        self.original_commit = frappe.db.commit
        frappe.db.commit = lambda *args, **kwargs: None
        self._cleaned_up = False
        self.addCleanup(self._restore_and_rollback)
        self.manager = BaseManager({"key": "finance", "name": "Finance"})
        self.doc = MagicMock()
        self.llm_message_snapshots = []
        self.llm_tool_snapshots = []

    def _restore_and_rollback(self):
        if getattr(self, "_cleaned_up", False):
            return
        self._cleaned_up = True
        frappe.db.commit = self.original_commit
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def tearDown(self):
        self._restore_and_rollback()
        super().tearDown()

    def _run_manager(self, chat_side_effect, tool_result=None, tool_error=None):
        tool_result = tool_result or '{"ok": true}'
        self.llm_message_snapshots = []
        self.llm_tool_snapshots = []

        def chat(messages, usage=None, tools=None, tool_calls=None):
            self.llm_message_snapshots.append(deepcopy(messages))
            self.llm_tool_snapshots.append(deepcopy(tools))
            return chat_side_effect(len(self.llm_message_snapshots), usage, tool_calls)

        with (
            patch.object(self.manager, "ensure_conversation", return_value=7),
            patch.object(self.manager, "get_worker_def", return_value=None),
            patch.object(self.manager, "build_system_prompt", return_value="_Test prompt"),
            patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[{"type": "function"}]),
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=chat),
            patch("aios_v1.managers.base_manager.frappe.new_doc", return_value=self.doc),
            patch("aios_v1.managers.base_manager.frappe.get_list", return_value=[]),
            patch("aios_v1.managers.base_manager.record_token_usage_batch") as record_usage,
            patch("aios_v1.managers.base_manager.execute_tool", return_value=tool_result) as execute,
            patch("aios_v1.managers.base_manager.log_exception") as log_exception,
        ):
            if tool_error:
                from aios_v1.lib.tool_registry import ToolContextError

                execute.side_effect = ToolContextError("_Test context error")
            events = list(self.manager.handle_stream("_Test request", conversation_id=7, user="_test@example.com"))
        return events, record_usage, execute, log_exception

    def _tool_call(self, index=0, tool_name="erpnext_doc_list"):
        return {
            "id": f"call_{index}",
            "type": "function",
            "function": {"name": tool_name, "arguments": '{"doctype":"Sales Order"}'},
        }

    def test_tool_call_fragments_are_joined_by_index(self):
        response = MagicMock()
        response.ok = True
        response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_0","function":{"name":"erpnext_doc_list","arguments":"{\\"doctype\\":"}}]}}]}',
                'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_0","function":{"name":"erpnext_doc_list","arguments":"\\"Sales Order\\"}"}}]}}]}',
                "data: [DONE]",
            ]
        )
        output_calls = []
        with (
            patch("aios_v1.lib.llm_client.get_llm_config", return_value={"base_url": "https://llm.example", "api_key": "_test", "model": "_test", "temperature": 0, "timeout": 1}),
            patch("aios_v1.lib.llm_client.requests.post", return_value=response),
        ):
            self.assertEqual(list(chat_stream([], tools=[{"type": "function"}], tool_calls=output_calls)), [])
        self.assertEqual(output_calls, [self._tool_call()])

    def test_tool_result_is_sent_with_id_and_second_llm_round_usage_is_summed(self):
        def scripted(round_number, usage, calls):
            if round_number == 1:
                usage.update(prompt_tokens=10, completion_tokens=2, total_tokens=12, provider="llm", model="m")
                calls.append(self._tool_call())
                return iter(())
            usage.update(prompt_tokens=20, completion_tokens=3, total_tokens=23, provider="llm", model="m")
            return iter(["Jawaban akhir"])

        events, record_usage, execute, _ = self._run_manager(scripted)
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(
            execute.call_args.kwargs["context"],
            {
                "user": "_test@example.com",
                "branch": "finance",
                "worker_key": "manager",
                "delegation_depth": 0,
                "conversation_id": "7",
                "_created_file_ids": [],
            },
        )
        self.assertEqual(len(self.llm_message_snapshots), 2)
        tool_messages = [message for message in self.llm_message_snapshots[1] if message.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 1)
        self.assertTrue(tool_messages[0]["content"].startswith(UNTRUSTED_TOOL_OPEN_PREFIX))
        self.assertTrue(tool_messages[0]["content"].endswith(UNTRUSTED_TOOL_CLOSE_TAG))
        self.assertEqual(unwrap_untrusted_tool_result(tool_messages[0]["content"]), '{"ok": true}')
        record_usage.assert_called_once()
        self.assertEqual(record_usage.call_args.args[0], "_test@example.com")
        records = record_usage.call_args.args[1]
        manager_record = records[-1]
        self.assertEqual(manager_record["input_tokens"], 30)
        self.assertEqual(manager_record["output_tokens"], 5)
        self.assertEqual(manager_record["total_tokens"], 35)
        self.assertTrue(any("Jawaban akhir" in event for event in events))

    def test_cross_branch_trace_is_emitted_once_and_masks_internal_args(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name="cross_branch_consultation"))
                calls[-1]["function"]["arguments"] = json.dumps({
                    "to_branch": "sales", "message_type": "consultation",
                    "payload": {"customer": "_Test Customer", "api_token": "secret",
                                "allowed_company": "_Test Company", "user_id": "_Test User"},
                })
                return iter(())
            return iter(["hasil konsultasi"])

        events, _, _, _ = self._run_manager(scripted, tool_result='{"ok":true,"response":{"status":"DELIVERED"}}')
        trace = [json.loads(event[6:]) for event in events if event.startswith("data: {")]
        cross = [event for event in trace if event.get("type") == "trace_cross_branch"]
        self.assertEqual(len(cross), 1)
        self.assertEqual(cross[0]["from_branch"], "finance")
        self.assertEqual(cross[0]["to_branch"], "sales")
        self.assertEqual(cross[0]["payload"]["api_token"], "[REDACTED]")
        self.assertNotIn("allowed_company", cross[0]["payload"])
        self.assertNotIn("user_id", cross[0]["payload"])

    def test_main_manager_emits_approval_card_artifact_for_created_draft(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name="erpnext_action_draft_create"))
                return iter(())
            return iter(["draf siap ditinjau"])

        result = json.dumps({
            "status": "PENDING_APPROVAL", "draft_id": "DRF-_Test-1",
            "action_type": "UPDATE_DRAFT", "doctype": "Sales Order",
        })
        events, _, _, _ = self._run_manager(scripted, tool_result=result)
        trace = [json.loads(event[6:]) for event in events if event.startswith("data: {")]
        artifacts = [event for event in trace if event.get("type") == "artifact_created"]
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]["artifact"], {
            "type": "APPROVAL_CARD", "draft_id": "DRF-_Test-1",
            "action_type": "UPDATE_DRAFT", "doctype": "Sales Order", "branch": "finance",
        })

    def test_workspace_create_file_emits_file_artifact_without_file_id(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name="workspace_create_file"))
                return iter(())
            return iter(["file kerja sudah dibuat"])

        result = json.dumps({
            "status": "created",
            "file_name": "laporan.xlsx",
            "format": "xlsx",
            "artifact": {
                "type": "FILE",
                "file_name": "laporan.xlsx",
                "file_url": "/private/files/laporan.xlsx",
                "format": "xlsx",
                "size": 1234,
                "conversation_id": "7",
                "file_id": "SHOULD-NOT-LEAK",
            },
        })
        events, _, _, _ = self._run_manager(scripted, tool_result=result)
        trace = [json.loads(event[6:]) for event in events if event.startswith("data: {")]
        artifacts = [event for event in trace if event.get("type") == "artifact_created"]
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]["artifact"], {
            "type": "FILE",
            "file_name": "laporan.xlsx",
            "file_url": "/private/files/laporan.xlsx",
            "format": "xlsx",
            "size": 1234,
            "conversation_id": "7",
        })

        failed = self._run_manager(
            scripted, tool_result=json.dumps({"success": False, "code": "WORKSPACE_ARTIFACT_FAILED"})
        )
        failed_trace = [json.loads(event[6:]) for event in failed[0] if event.startswith("data: {")]
        self.assertEqual([event for event in failed_trace if event.get("type") == "artifact_created"], [])

    def test_tool_error_result_does_not_stop_loop(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call())
                return iter(())
            return iter(["lanjut"])

        events, _, execute, _ = self._run_manager(scripted, tool_result='{"success":false,"code":"TOOL_FAILED"}')
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(len(self.llm_message_snapshots), 2)
        tool_messages = [message for message in self.llm_message_snapshots[1] if message.get("role") == "tool"]
        self.assertTrue(tool_messages[0]["content"].startswith(UNTRUSTED_TOOL_OPEN_PREFIX))
        self.assertEqual(
            unwrap_untrusted_tool_result(tool_messages[0]["content"]),
            '{"success":false,"code":"TOOL_FAILED"}',
        )
        self.assertTrue(any("lanjut" in event for event in events))

    def test_mcp_alias_result_is_returned_to_model_with_same_tool_call_id(self):
        alias = "mcp__market__lookup__12345678"

        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name=alias))
                return iter(())
            return iter(["nonce _Test MCP result"])

        events, _, execute, _ = self._run_manager(scripted, tool_result='{"content":"nonce _Test MCP result"}')
        self.assertEqual(execute.call_args.args[0], alias)
        tool_messages = [message for message in self.llm_message_snapshots[1] if message.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 1)
        self.assertEqual(tool_messages[0]["tool_call_id"], "call_0")
        self.assertTrue(tool_messages[0]["content"].startswith(UNTRUSTED_TOOL_OPEN_PREFIX))
        self.assertEqual(
            unwrap_untrusted_tool_result(tool_messages[0]["content"]),
            '{"content":"nonce _Test MCP result"}',
        )
        self.assertTrue(any("nonce _Test MCP result" in event for event in events))

    def test_tool_round_limit_logs_and_returns_safe_message(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            calls.append(self._tool_call(round_number))
            return iter(())

        events, _, execute, log_exception = self._run_manager(scripted)
        self.assertEqual(len(self.llm_message_snapshots), MAX_TOOL_ROUNDS)
        self.assertEqual(execute.call_count, MAX_TOOL_ROUNDS)
        self.assertTrue(any("Batas langkah penggunaan tool tercapai" in event for event in events))
        log_exception.assert_called_once()

    def test_repeated_same_tool_error_code_triggers_breaker_and_final_turn_without_tools(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number <= 3:
                calls.append(
                    {
                        "id": f"call_err_{round_number}",
                        "type": "function",
                        "function": {
                            "name": "erpnext_action_draft_create",
                            "arguments": json.dumps({"attempt": round_number}),
                        },
                    }
                )
                return iter(())
            return iter(["Maaf, tanggal pengiriman belum lengkap."])

        err_payload = json.dumps({"success": False, "error": "Tanggal wajib diisi", "code": "DELIVERY_DATE_REQUIRED"})
        events, _, execute, log_exception = self._run_manager(scripted, tool_result=err_payload)
        self.assertEqual(execute.call_count, 3)
        self.assertEqual(len(self.llm_message_snapshots), 4)
        self.assertTrue(all(tools is not None for tools in self.llm_tool_snapshots[:3]))
        self.assertIsNone(self.llm_tool_snapshots[3])
        log_exception.assert_called_once()
        self.assertEqual(log_exception.call_args.args[0], "AIOS Repeated Tool Failure Breaker")
        self.assertIn("same_error_code_x3", log_exception.call_args.kwargs.get("context", ""))
        delta_text = "".join(
            json.loads(ev[6:])["text"]
            for ev in events
            if ev.startswith("data: {") and json.loads(ev[6:]).get("type") == "delta"
        )
        self.assertIn("Maaf, tanggal pengiriman belum lengkap.", delta_text)
        self.assertNotIn("Batas langkah penggunaan tool tercapai", delta_text)

    def test_repeated_identical_tool_error_args_triggers_breaker_and_final_turn_without_tools(self):
        args_variants = [
            '{"doctype":"Sales Order","data":{"qty":1,"item_code":"ITEM-A"}}',
            '{"data": {"item_code": "ITEM-A", "qty": 1}, "doctype": "Sales Order"}',
        ]

        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number <= 2:
                calls.append(
                    {
                        "id": f"call_dup_{round_number}",
                        "type": "function",
                        "function": {
                            "name": "erpnext_action_draft_create",
                            "arguments": args_variants[round_number - 1],
                        },
                    }
                )
                return iter(())
            return iter(["Kendala berulang dengan argumen sama sudah dihentikan."])

        err_payload = json.dumps({"success": False, "error": "Data gagal divalidasi", "code": "VALIDATION_FAILED"})
        events, _, execute, log_exception = self._run_manager(scripted, tool_result=err_payload)
        self.assertEqual(execute.call_count, 2)
        self.assertEqual(len(self.llm_message_snapshots), 3)
        self.assertTrue(all(tools is not None for tools in self.llm_tool_snapshots[:2]))
        self.assertIsNone(self.llm_tool_snapshots[2])
        log_exception.assert_called_once()
        self.assertEqual(log_exception.call_args.args[0], "AIOS Repeated Tool Failure Breaker")
        self.assertIn("identical_args_x2", log_exception.call_args.kwargs.get("context", ""))
        delta_text = "".join(
            json.loads(ev[6:])["text"]
            for ev in events
            if ev.startswith("data: {") and json.loads(ev[6:]).get("type") == "delta"
        )
        self.assertIn("Kendala berulang dengan argumen sama sudah dihentikan.", delta_text)

    def test_successful_tool_rounds_do_not_trigger_failure_breaker(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            calls.append(self._tool_call(round_number))
            return iter(())

        events, _, execute, log_exception = self._run_manager(scripted, tool_result='{"ok": true}')
        self.assertEqual(execute.call_count, MAX_TOOL_ROUNDS)
        self.assertEqual(len(self.llm_message_snapshots), MAX_TOOL_ROUNDS)
        self.assertTrue(all(tools is not None for tools in self.llm_tool_snapshots))
        delta_text = "".join(
            json.loads(ev[6:])["text"]
            for ev in events
            if ev.startswith("data: {") and json.loads(ev[6:]).get("type") == "delta"
        )
        self.assertIn("Batas langkah penggunaan tool tercapai", delta_text)
        log_exception.assert_called_once()
        self.assertEqual(log_exception.call_args.args[0], "AIOS Tool Loop Limit")

    def test_tool_context_error_stops_loop_with_safe_message(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            calls.append(self._tool_call())
            return iter(())

        events, _, execute, log_exception = self._run_manager(scripted, tool_error=True)
        self.assertEqual(len(self.llm_message_snapshots), 1)
        self.assertEqual(execute.call_count, 1)
        self.assertTrue(any("Konteks sesi" in event for event in events))
        log_exception.assert_called_once()

    def test_prompt_includes_company_and_user_persona_context(self):
        setting = MagicMock()
        setting.get.return_value = "_Test Company Persona"
        user_context = {"aios_persona": "finance", "aios_persona_context": "_Test user context"}
        with (
            patch("aios_v1.managers.base_manager.frappe.get_single", return_value=setting),
            patch("aios_v1.managers.base_manager.frappe.db.get_value", return_value=user_context),
        ):
            prompt = self.manager.build_system_prompt(None, "_test@example.com")
        self.assertIn("_Test Company Persona", prompt)
        self.assertIn("finance", prompt)
        self.assertIn("_Test user context", prompt)

    def test_guest_system_prompt_uses_cs_persona_and_excludes_internal_manager_claims(self):
        from aios_v1.managers import get_manager

        sales_mgr = get_manager("sales")
        setting = MagicMock()
        setting.get.side_effect = lambda k, default=None: {
            "default_company": "_Test Company",
            "company_context_persona": "_Test Bidang Usaha",
        }.get(k, default)
        with (
            patch("aios_v1.managers.base_manager.frappe.get_single", return_value=setting),
            patch("aios_v1.managers.base_manager.frappe.db.get_value") as mock_user_get_value,
        ):
            prompt = sales_mgr.build_system_prompt(None, user="Guest")

        self.assertIn("Asisten Layanan Pelanggan resmi perusahaan kami.", prompt)
        self.assertIn("Menampilkan daftar produk beserta spesifikasi dasar dari katalog perusahaan.", prompt)
        self.assertIn("Membantu mencatat pesanan pembelian baru dan permintaan penawaran harga", prompt)
        self.assertIn("Perusahaan: _Test Company", prompt)
        self.assertIn("Bidang usaha: _Test Bidang Usaha", prompt)
        self.assertIn(
            "5. Tulis katalog sebagai daftar poin, satu produk satu poin dengan format: • Nama produk - Harga.",
            prompt,
        )
        self.assertIn(
            "6. Sampaikan nama produk, ketersediaan, dan harga persis seperti tertulis di data katalog.",
            prompt,
        )
        self.assertNotIn("|", prompt)
        for required_tax_label in ("Harga Dasar", "PPN 11%", "Total = Harga Dasar + PPN 11%"):
            self.assertIn(required_tax_label, prompt)
        for point_prefix in ("6. ", "7. ", "8. ", "9. "):
            point_line = next(line for line in prompt.splitlines() if line.startswith(point_prefix))
            for required_label in ("Harga Dasar", "PPN 11%", "Total = Harga Dasar + PPN 11%"):
                self.assertIn(required_label, point_line)
        self.assertNotIn("(belum termasuk pajak/PPN)", prompt)
        mock_user_get_value.assert_not_called()

        for forbidden in (
            "AI Manager",
            "AI MANAGER",
            "HomeHub",
            "Ekasa Desk",
            "open_module",
            "orchestrator_delegate_to_subagent",
            "Task Orchestration and Delegation Workflow",
        ):
            self.assertNotIn(forbidden, prompt)

    def test_employee_system_prompt_unchanged(self):
        from aios_v1.managers import get_manager

        sales_mgr = get_manager("sales")
        setting = MagicMock()
        setting.get.return_value = "_Test Company Persona"
        user_context = {"aios_persona": "sales", "aios_persona_context": "_Test sales context"}
        with (
            patch("aios_v1.managers.base_manager.frappe.get_single", return_value=setting),
            patch("aios_v1.managers.base_manager.frappe.db.get_value", return_value=user_context),
        ):
            prompt = sales_mgr.build_system_prompt(None, user="_test.employee@example.com")

        self.assertIn("AI Manager bidang Sales and Distribution", prompt)
        self.assertIn("Ekosistem 10 Cabang ERP AIOS", prompt)
        self.assertIn("Task Orchestration and Delegation Workflow", prompt)

    def test_guest_handle_stream_injects_cs_active_directive_and_guest_tool_schemas(self):
        from aios_v1.managers import get_manager

        sales_mgr = get_manager("sales")
        captured_messages = []
        captured_tools = []

        def fake_chat(messages, usage=None, tools=None, tool_calls=None):
            captured_messages.append(deepcopy(messages))
            captured_tools.append(deepcopy(tools or []))
            if usage is not None:
                usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            return iter(["Halo, saya Asisten Layanan Pelanggan."])

        setting = MagicMock()
        setting.get.return_value = "_Test Co"
        with (
            patch.object(sales_mgr, "ensure_conversation", return_value=99),
            patch("aios_v1.managers.base_manager.frappe.get_single", return_value=setting),
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_chat),
            patch("aios_v1.managers.base_manager.frappe.new_doc", return_value=self.doc),
            patch("aios_v1.managers.base_manager.frappe.get_list", return_value=[]),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
            patch("aios_v1.lib.tool_registry._plugin_enabled", return_value=True),
            patch("aios_v1.lib.tool_registry._plugin_scope_allows", return_value=True),
            patch("aios_v1.lib.mcp_client.get_mcp_tools_schema_for_worker", return_value=[]),
        ):
            list(sales_mgr.handle_stream("Disini ada apa aja?", conversation_id=99, user="Guest"))

        from aios_v1.shared.guest_persona import GUEST_ACTIVE_DIRECTIVE

        self.assertEqual(len(captured_messages), 1)
        sys_contents = [m["content"] for m in captured_messages[0] if m.get("role") == "system"]
        self.assertEqual(len(sys_contents), 1)
        self.assertTrue(any(GUEST_ACTIVE_DIRECTIVE in c for c in sys_contents))
        for required_label in ("Harga Dasar", "PPN 11%", "Total = Harga Dasar + PPN 11%"):
            self.assertIn(required_label, GUEST_ACTIVE_DIRECTIVE)
        self.assertNotIn("(belum termasuk pajak/PPN)", GUEST_ACTIVE_DIRECTIVE)
        self.assertFalse(any("AI MANAGER SALES AND DISTRIBUTION" in c for c in sys_contents))

        tool_names = {t["function"]["name"] for t in captured_tools[0]}
        guest_allowed = {
            "erpnext_doc_list",
            "erpnext_doc_get",
            "erpnext_doctype_schema",
            "erpnext_action_draft_create",
            "get_current_time",
        }
        self.assertTrue(tool_names.issubset(guest_allowed), f"Tool bocor ke Guest: {tool_names - guest_allowed}")
        self.assertEqual(tool_names, guest_allowed)
        for t in captured_tools[0]:
            fname = t["function"]["name"]
            if fname in {"erpnext_doc_list", "erpnext_doc_get", "erpnext_doctype_schema"}:
                desc = t["function"]["description"]
                self.assertIn("Item", desc)
                self.assertIn("Item Price", desc)
                self.assertNotIn("Sales Order", desc)
                self.assertNotIn("Sales Invoice", desc)
                self.assertNotIn("Customer", desc)

    def test_new_conversation_flag_reaches_ensure_conversation(self):
        def chat(messages, usage=None, tools=None, tool_calls=None):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            return iter(["ok"])

        base_patches = dict(
            get_worker_def=patch.object(self.manager, "get_worker_def", return_value=None),
            build_system_prompt=patch.object(self.manager, "build_system_prompt", return_value="_Test prompt"),
            schema=patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[]),
            chat=patch("aios_v1.managers.base_manager.chat_stream", side_effect=chat),
            new_doc=patch("aios_v1.managers.base_manager.frappe.new_doc", return_value=self.doc),
            get_list=patch("aios_v1.managers.base_manager.frappe.get_list", return_value=[]),
            usage=patch("aios_v1.managers.base_manager.record_token_usage_batch"),
        )

        with patch.object(self.manager, "ensure_conversation", return_value=7) as ensure:
            with (
                base_patches["get_worker_def"],
                base_patches["build_system_prompt"],
                base_patches["schema"],
                base_patches["chat"],
                base_patches["new_doc"],
                base_patches["get_list"],
                base_patches["usage"],
            ):
                list(
                    self.manager.handle_stream(
                        "hai", conversation_id=None, user="_test@example.com", new_conversation=True
                    )
                )
        ensure.assert_called_once_with("_test@example.com", force_new=True)

        with patch.object(self.manager, "ensure_conversation", return_value=7) as ensure:
            with (
                base_patches["get_worker_def"],
                base_patches["build_system_prompt"],
                base_patches["schema"],
                base_patches["chat"],
                base_patches["new_doc"],
                base_patches["get_list"],
                base_patches["usage"],
            ):
                list(self.manager.handle_stream("hai", conversation_id=None, user="_test@example.com"))
        ensure.assert_called_once_with("_test@example.com")

    def test_manager_tool_call_emits_orchestrator_trace(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name="erpnext_doc_list"))
                return iter(())
            return iter(["selesai"])

        events, _, _, _ = self._run_manager(scripted)
        trace = [json.loads(event[6:]) for event in events if event.startswith("data: {")]
        traces = [event for event in trace if event.get("type") == "trace_subagent_tool"]
        self.assertEqual(len(traces), 1, "tool manager harus mengirim satu trace")
        self.assertEqual(traces[0]["agent"], "Orchestrator")
        self.assertEqual(traces[0]["tool"], "erpnext_doc_list")

    def test_manager_delegate_and_cross_branch_have_no_double_trace(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name="cross_branch_consultation"))
                calls[-1]["function"]["arguments"] = json.dumps(
                    {"to_branch": "accounting", "message_type": "consultation", "payload": {"question": "Total debit?"}}
                )
                return iter(())
            return iter(["ok"])

        events, _, _, _ = self._run_manager(scripted)
        trace = [json.loads(event[6:]) for event in events if event.startswith("data: {")]
        cross_events = [event for event in trace if event["type"] == "trace_cross_branch"]
        self.assertEqual([event["type"] for event in cross_events], ["trace_cross_branch"])
        self.assertEqual(cross_events[0]["to_branch"], "accounting")
        self.assertEqual(
            [event for event in trace if event["type"] == "trace_subagent_tool"],
            [],
            "cross_branch_consultation tidak boleh dobel trace",
        )

    def test_handoff_to_branch_does_not_emit_subagent_tool_trace(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append(self._tool_call(tool_name="handoff_to_branch"))
                calls[-1]["function"]["arguments"] = json.dumps(
                    {"to_branch": "accounting", "reason": "Analisis jurnal mendalam"}
                )
                return iter(())
            return iter(["Dialihkan ke Accounting"])

        handoff_json = json.dumps({
            "ok": True,
            "from_branch": "finance",
            "from_branch_name": "Finance",
            "to_branch": "accounting",
            "to_branch_name": "Accounting",
            "reason": "Analisis jurnal mendalam",
            "handoff_summary": "",
        })
        with patch("aios_v1.api.desktop.get_user_handoff_mode", return_value="confirm"):
            events, _, _, _ = self._run_manager(scripted, tool_result=handoff_json)
        payloads = [json.loads(event[6:]) for event in events if event.startswith("data: {")]
        handoffs = [p for p in payloads if p.get("type") == "handoff"]
        self.assertEqual(len(handoffs), 1)
        self.assertEqual(handoffs[0]["to_branch"], "accounting")
        self.assertFalse(handoffs[0]["auto_send"])
        self.assertEqual(
            [p for p in payloads if p.get("type") == "trace_subagent_tool"],
            [],
            "handoff_to_branch tidak boleh memancarkan trace_subagent_tool",
        )


class TestTruncationMarker(IntegrationTestCase):
    """Regresi bug 2026-10-24: jawaban manager terpotong mid-word (finish_reason
    length) tanpa penanda jujur; marker hanya mengikuti turn jawaban terakhir."""

    def setUp(self):
        super().setUp()
        self.original_commit = frappe.db.commit
        frappe.db.commit = lambda *args, **kwargs: None
        self._cleaned_up = False
        self.addCleanup(self._restore_and_rollback)
        self.manager = BaseManager({"key": "finance", "name": "Finance"})
        self.doc = MagicMock()
        self.llm_message_snapshots = []
        self.llm_tool_snapshots = []

    def _restore_and_rollback(self):
        if getattr(self, "_cleaned_up", False):
            return
        self._cleaned_up = True
        frappe.db.commit = self.original_commit
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def tearDown(self):
        self._restore_and_rollback()
        super().tearDown()

    def _run_with_truncation(self, chat_side_effect):
        self.llm_message_snapshots = []

        def chat(messages, usage=None, tools=None, tool_calls=None):
            self.llm_message_snapshots.append(deepcopy(messages))
            return chat_side_effect(len(self.llm_message_snapshots), usage, tool_calls)

        with (
            patch.object(self.manager, "ensure_conversation", return_value=7),
            patch.object(self.manager, "get_worker_def", return_value=None),
            patch.object(self.manager, "build_system_prompt", return_value="_Test prompt"),
            patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[]),
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=chat),
            patch("aios_v1.managers.base_manager.frappe.new_doc", return_value=self.doc),
            patch("aios_v1.managers.base_manager.frappe.get_list", return_value=[]),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
            patch("aios_v1.managers.base_manager.execute_tool", return_value='{"ok": true}'),
            patch("aios_v1.managers.base_manager.frappe.log_error") as log_error,
        ):
            events = list(self.manager.handle_stream("_Test request", conversation_id=7, user="_test@example.com"))
        return events, log_error

    def test_truncated_final_answer_gets_honest_marker(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append({
                    "id": "call_0", "type": "function",
                    "function": {"name": "erpnext_doc_list", "arguments": '{"doctype":"Sales Order"}'},
                })
                usage["finish_reason"] = "length"
                return iter(())
            usage["finish_reason"] = "length"
            return iter(["jawaban panjang yang terpotong"])

        events, log_error = self._run_with_truncation(scripted)
        self.assertTrue(any("Jawaban terpotong karena batas output model" in event for event in events))
        log_error.assert_called_once()
        title = str(log_error.call_args.args[0])
        self.assertEqual(title, "AIOS LLM Output Truncated")

    def test_final_turn_with_stop_has_no_marker(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append({
                    "id": "call_0", "type": "function",
                    "function": {"name": "erpnext_doc_list", "arguments": '{"doctype":"Sales Order"}'},
                })
                usage["finish_reason"] = "length"
                return iter(())
            usage["finish_reason"] = "stop"
            return iter(["jawaban lengkap"])

        events, log_error = self._run_with_truncation(scripted)
        self.assertTrue(any("jawaban lengkap" in event for event in events))
        self.assertNotIn("Jawaban terpotong", "".join(events))
        log_error.assert_not_called()

    def test_final_turn_without_finish_reason_clears_earlier_length(self):
        def scripted(round_number, usage, calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            if round_number == 1:
                calls.append({
                    "id": "call_0", "type": "function",
                    "function": {"name": "erpnext_doc_list", "arguments": '{"doctype":"Sales Order"}'},
                })
                usage["finish_reason"] = "length"
                return iter(())
            return iter(["jawaban final tanpa finish_reason"])

        events, log_error = self._run_with_truncation(scripted)
        self.assertTrue(any("jawaban final tanpa finish_reason" in event for event in events))
        self.assertNotIn("Jawaban terpotong", "".join(events))
        log_error.assert_not_called()


class TestPhase2aEvents(IntegrationTestCase):
    """C2 fase 2a: kartu approval dari loop sub-agent."""

    def setUp(self):
        super().setUp()
        self.original_commit = frappe.db.commit
        frappe.db.commit = lambda *args, **kwargs: None
        self._cleaned_up = False
        self.addCleanup(self._restore_and_rollback)

    def _restore_and_rollback(self):
        if getattr(self, "_cleaned_up", False):
            return
        self._cleaned_up = True
        frappe.db.commit = self.original_commit
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def tearDown(self):
        self._restore_and_rollback()
        super().tearDown()

    def test_subagent_draft_create_emits_approval_card(self):
        from aios_v1.plugin_manager.registry import get_branch

        draft_result = json.dumps({
            "status": "PENDING_APPROVAL",
            "draft_id": "DRF-_Test-2a",
            "action_type": "CREATE",
            "doctype": "Sales Order",
        })

        rounds = []

        def fake_chat(messages, usage, tools, tool_calls):
            usage.update(prompt_tokens=1, completion_tokens=1, total_tokens=2)
            rounds.append(1)
            if len(rounds) == 1:
                tool_calls.append({
                    "id": "t1", "type": "function",
                    "function": {"name": "erpnext_action_draft_create", "arguments": "{}"},
                })
                return iter(())
            return iter(["draft dibuat"])

        manager = BaseManager(get_branch("finance"))
        with (
            patch.object(manager, "build_system_prompt", return_value="prompt"),
            patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[]),
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_chat),
            patch("aios_v1.managers.base_manager.execute_tool", return_value=draft_result),
        ):
            events = list(manager._run_subagent(
                "treasurer", "buat draft", {}, "Administrator", [], result_holder=[],
            ))
        artifacts = [event for event in events if event.get("type") == "artifact_created"]
        self.assertEqual(len(artifacts), 1, "sub-agent yang membuat draft harus meng-emit kartu")
        self.assertEqual(artifacts[0]["artifact"], {
            "type": "APPROVAL_CARD",
            "draft_id": "DRF-_Test-2a",
            "action_type": "CREATE",
            "doctype": "Sales Order",
            "branch": "finance",
        })


class TestMultiModelToolLoopCompatibility(IntegrationTestCase):
    """Regresi multi-model (Gemini extra_content/parallel & reasoning_content lintas loop)."""

    def setUp(self):
        super().setUp()
        self.original_commit = frappe.db.commit
        frappe.db.commit = lambda *args, **kwargs: None
        self._cleaned_up = False
        self.addCleanup(self._restore_and_rollback)
        self.manager = BaseManager({"key": "finance", "name": "Finance"})
        self.doc = MagicMock()

    def _restore_and_rollback(self):
        if getattr(self, "_cleaned_up", False):
            return
        self._cleaned_up = True
        frappe.db.commit = self.original_commit
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def tearDown(self):
        self._restore_and_rollback()
        super().tearDown()

    def _mock_sse_response(self, lines):
        resp = MagicMock()
        resp.ok = True
        resp.iter_lines.return_value = iter(lines)
        return resp

    def _llm_config(self):
        return {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "api_key": "_test",
            "model": "gemini-3.5-flash-lite",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }

    def _run_real_stream_handle(self, round_responses):
        captured_payloads = []
        responses = list(round_responses)

        def fake_post(url, headers=None, json=None, stream=True, timeout=None):
            captured_payloads.append(deepcopy(json))
            return self._mock_sse_response(responses.pop(0))

        with (
            patch.object(self.manager, "ensure_conversation", return_value=7),
            patch.object(self.manager, "get_worker_def", return_value=None),
            patch.object(self.manager, "build_system_prompt", return_value="_Test prompt"),
            patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[{"type": "function"}]),
            patch("aios_v1.lib.llm_client.get_llm_config", return_value=self._llm_config()),
            patch("aios_v1.lib.llm_client.requests.post", side_effect=fake_post),
            patch("aios_v1.managers.base_manager.frappe.new_doc", return_value=self.doc),
            patch("aios_v1.managers.base_manager.frappe.get_list", return_value=[]),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
            patch("aios_v1.managers.base_manager.execute_tool", return_value='{"ok": true}'),
        ):
            events = list(self.manager.handle_stream("_Test request", conversation_id=7, user="_test@example.com"))
        return events, captured_payloads

    def test_handle_stream_echoes_thought_signature_across_sequential_rounds(self):
        sig_1 = {"google": {"thought_signature": "sig_round_1"}}
        sig_2 = {"google": {"thought_signature": "sig_round_2"}}
        rounds = [
            [
                f'data: {json.dumps({"choices": [{"delta": {"role": "assistant", "tool_calls": [{"id": "call_seq_1", "type": "function", "function": {"name": "erpnext_doc_list", "arguments": "{}"}, "extra_content": sig_1}]}}]})}',
                "data: [DONE]",
            ],
            [
                f'data: {json.dumps({"choices": [{"delta": {"role": "assistant", "tool_calls": [{"id": "call_seq_2", "type": "function", "function": {"name": "erpnext_doc_get", "arguments": "{}"}, "extra_content": sig_2}]}}]})}',
                "data: [DONE]",
            ],
            [
                'data: {"choices":[{"delta":{"content":"Selesai berurutan"}}]}',
                "data: [DONE]",
            ],
        ]

        events, payloads = self._run_real_stream_handle(rounds)
        self.assertEqual(len(payloads), 3)
        self.assertTrue(any("Selesai berurutan" in ev for ev in events))

        round2_asst = [m for m in payloads[1]["messages"] if m.get("role") == "assistant"]
        self.assertEqual(len(round2_asst), 1)
        self.assertEqual(round2_asst[0]["tool_calls"][0].get("extra_content"), sig_1)

        round3_asst = [m for m in payloads[2]["messages"] if m.get("role") == "assistant"]
        self.assertEqual(len(round3_asst), 2)
        self.assertEqual(round3_asst[0]["tool_calls"][0].get("extra_content"), sig_1)
        self.assertEqual(round3_asst[1]["tool_calls"][0].get("extra_content"), sig_2)

    def test_handle_stream_echoes_parallel_tool_calls_without_index_non_interleaved(self):
        sig_par = {"google": {"thought_signature": "sig_par_a"}}
        item_args = json.dumps({"doctype": "Item"})
        rounds = [
            [
                f'data: {json.dumps({"choices": [{"delta": {"role": "assistant", "tool_calls": [{"id": "call_p1", "type": "function", "function": {"name": "erpnext_doc_list", "arguments": item_args}, "extra_content": sig_par}]}}]})}',
                f'data: {json.dumps({"choices": [{"delta": {"role": "assistant", "tool_calls": [{"id": "call_p2", "type": "function", "function": {"name": "get_current_time", "arguments": "{}"}}]}}]})}',
                "data: [DONE]",
            ],
            [
                'data: {"choices":[{"delta":{"content":"Hasil paralel"}}]}',
                "data: [DONE]",
            ],
        ]

        events, payloads = self._run_real_stream_handle(rounds)
        self.assertEqual(len(payloads), 2)
        self.assertTrue(any("Hasil paralel" in ev for ev in events))

        tail = payloads[1]["messages"][-3:]
        self.assertEqual([m["role"] for m in tail], ["assistant", "tool", "tool"])
        calls = tail[0]["tool_calls"]
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["id"], "call_p1")
        self.assertEqual(calls[0].get("extra_content"), sig_par)
        self.assertEqual(calls[1]["id"], "call_p2")
        self.assertNotIn("extra_content", calls[1])
        self.assertEqual(tail[1]["tool_call_id"], "call_p1")
        self.assertEqual(tail[2]["tool_call_id"], "call_p2")

    def test_subagent_and_consult_readonly_echo_thought_signature(self):
        from aios_v1.plugin_manager.registry import get_branch

        sig_sub = {"google": {"thought_signature": "sig_sub"}}
        sig_con = {"google": {"thought_signature": "sig_consult"}}
        sub_payloads = []
        con_payloads = []

        sub_responses = [
            [
                f'data: {json.dumps({"choices": [{"delta": {"tool_calls": [{"id": "call_sub_1", "type": "function", "function": {"name": "erpnext_doc_list", "arguments": "{}"}, "extra_content": sig_sub}]}}]})}',
                "data: [DONE]",
            ],
            ['data: {"choices":[{"delta":{"content":"Subagent selesai"}}]}', "data: [DONE]"],
        ]
        con_responses = [
            [
                f'data: {json.dumps({"choices": [{"delta": {"tool_calls": [{"id": "call_con_1", "type": "function", "function": {"name": "erpnext_doc_list", "arguments": "{}"}, "extra_content": sig_con}]}}]})}',
                "data: [DONE]",
            ],
            ['data: {"choices":[{"delta":{"content":"Konsultasi selesai"}}]}', "data: [DONE]"],
        ]

        def fake_sub_post(url, headers=None, json=None, stream=True, timeout=None):
            sub_payloads.append(deepcopy(json))
            return self._mock_sse_response(sub_responses.pop(0))

        def fake_con_post(url, headers=None, json=None, stream=True, timeout=None):
            con_payloads.append(deepcopy(json))
            return self._mock_sse_response(con_responses.pop(0))

        mgr = BaseManager(get_branch("finance"))
        with (
            patch.object(mgr, "build_system_prompt", return_value="prompt"),
            patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[{"type": "function"}]),
            patch("aios_v1.lib.llm_client.get_llm_config", return_value=self._llm_config()),
            patch("aios_v1.lib.llm_client.requests.post", side_effect=fake_sub_post),
            patch("aios_v1.managers.base_manager.execute_tool", return_value='{"ok": true}'),
        ):
            list(mgr._run_subagent("treasurer", "cek", {}, "Administrator", [], result_holder=[]))

        self.assertEqual(len(sub_payloads), 2)
        sub_asst = next(m for m in sub_payloads[1]["messages"] if m.get("role") == "assistant")
        self.assertEqual(sub_asst["tool_calls"][0].get("extra_content"), sig_sub)

        with (
            patch("aios_v1.managers.base_manager.is_branch_enabled", return_value=True),
            patch.object(mgr, "build_system_prompt", return_value="prompt"),
            patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[{"type": "function"}]),
            patch("aios_v1.lib.llm_client.get_llm_config", return_value=self._llm_config()),
            patch("aios_v1.lib.llm_client.requests.post", side_effect=fake_con_post),
            patch("aios_v1.managers.base_manager.execute_tool", return_value='{"doctype": "Sales Order"}'),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
        ):
            res = mgr.consult_readonly("cek saldo?", "sales", "Administrator")

        self.assertEqual(res["answer"], "Konsultasi selesai")
        self.assertEqual(len(con_payloads), 2)
        con_asst = next(m for m in con_payloads[1]["messages"] if m.get("role") == "assistant")
        self.assertEqual(con_asst["tool_calls"][0].get("extra_content"), sig_con)

    def test_prune_intra_turn_tool_results_preserves_extra_content_and_reasoning_content(self):
        from aios_v1.lib.context_manager import prune_intra_turn_tool_results, wrap_untrusted_tool_result

        long_json = json.dumps({"status": "ok", "doctype": "Item", "name": "ITEM-1", "blob": "x" * 500})
        llm_messages = [{"role": "system", "content": "sys"}, {"role": "user", "content": "q"}]
        for idx in range(4):
            llm_messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "reasoning_content": f"reason_{idx}",
                    "tool_calls": [
                        {
                            "id": f"call_{idx}",
                            "type": "function",
                            "function": {"name": "erpnext_doc_list", "arguments": "{}"},
                            "extra_content": {"google": {"thought_signature": f"sig_{idx}"}},
                        }
                    ],
                }
            )
            llm_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": f"call_{idx}",
                    "content": wrap_untrusted_tool_result("erpnext_doc_list", long_json),
                }
            )

        with patch("aios_v1.lib.context_manager.log_exception"):
            pruned = prune_intra_turn_tool_results(llm_messages, context_limit=100)

        tool_msgs = [m for m in pruned if m.get("role") == "tool"]
        self.assertIn("_pruned", tool_msgs[0]["content"])
        asst_msgs = [m for m in pruned if m.get("role") == "assistant"]
        self.assertEqual(len(asst_msgs), 4)
        for idx, msg in enumerate(asst_msgs):
            self.assertEqual(msg.get("reasoning_content"), f"reason_{idx}")
            self.assertEqual(
                msg["tool_calls"][0].get("extra_content"),
                {"google": {"thought_signature": f"sig_{idx}"}},
            )

    def test_reasoning_content_echoed_in_all_three_loops_without_leaking_to_user_or_db(self):
        from aios_v1.plugin_manager.registry import get_branch

        def make_rounds():
            return [
                [
                    'data: {"choices":[{"delta":{"reasoning_content":"Analisis internal rahasia"}}]}',
                    'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_r","type":"function","function":{"name":"erpnext_doc_list","arguments":"{}"}}]}}]}',
                    "data: [DONE]",
                ],
                [
                    'data: {"choices":[{"delta":{"content":"Jawaban final"}}]}',
                    "data: [DONE]",
                ],
            ]

        # 1. handle_stream
        events, handle_payloads = self._run_real_stream_handle(make_rounds())
        self.assertEqual(len(handle_payloads), 2)
        h_asst = next(m for m in handle_payloads[1]["messages"] if m.get("role") == "assistant")
        self.assertEqual(h_asst.get("reasoning_content"), "Analisis internal rahasia")
        self.assertFalse(any("Analisis internal rahasia" in ev for ev in events))
        self.assertNotIn("Analisis internal rahasia", str(self.doc.content or ""))

        # 2. _run_subagent & 3. consult_readonly
        mgr = BaseManager(get_branch("finance"))
        for mode in ("subagent", "consult"):
            rounds = make_rounds()
            payloads = []

            def fake_post(url, headers=None, json=None, stream=True, timeout=None, _rounds=rounds, _payloads=payloads):
                _payloads.append(deepcopy(json))
                return self._mock_sse_response(_rounds.pop(0))

            with (
                patch("aios_v1.managers.base_manager.is_branch_enabled", return_value=True),
                patch.object(mgr, "build_system_prompt", return_value="prompt"),
                patch("aios_v1.managers.base_manager.get_tools_schema_for_worker", return_value=[{"type": "function"}]),
                patch("aios_v1.lib.llm_client.get_llm_config", return_value=self._llm_config()),
                patch("aios_v1.lib.llm_client.requests.post", side_effect=fake_post),
                patch("aios_v1.managers.base_manager.execute_tool", return_value='{"doctype": "Sales Order"}'),
                patch("aios_v1.managers.base_manager.record_token_usage_batch"),
            ):
                if mode == "subagent":
                    list(mgr._run_subagent("treasurer", "cek", {}, "Administrator", [], result_holder=[]))
                else:
                    mgr.consult_readonly("cek?", "sales", "Administrator")

            self.assertEqual(len(payloads), 2, f"loop={mode} harus 2 round")
            asst = next(m for m in payloads[1]["messages"] if m.get("role") == "assistant")
            self.assertEqual(asst.get("reasoning_content"), "Analisis internal rahasia", f"loop={mode}")

    def test_non_thinking_provider_payload_has_no_extra_metadata_keys(self):
        rounds = [
            [
                'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_ds","type":"function","function":{"name":"erpnext_doc_list","arguments":"{}"}}]}}]}',
                "data: [DONE]",
            ],
            [
                'data: {"choices":[{"delta":{"content":"OK non-thinking"}}]}',
                "data: [DONE]",
            ],
        ]

        events, payloads = self._run_real_stream_handle(rounds)
        self.assertEqual(len(payloads), 2)
        self.assertTrue(any("OK non-thinking" in ev for ev in events))
        asst_msg = next(m for m in payloads[1]["messages"] if m.get("role") == "assistant")
        self.assertEqual(set(asst_msg.keys()), {"role", "content", "tool_calls"})
        self.assertNotIn("reasoning_content", asst_msg)
        self.assertEqual(set(asst_msg["tool_calls"][0].keys()), {"id", "type", "function"})
        self.assertNotIn("extra_content", asst_msg["tool_calls"][0])
