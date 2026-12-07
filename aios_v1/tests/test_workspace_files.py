"""Integration tests for the read-only conversation file explorer endpoint."""

import io
import json
import os
import uuid
from unittest.mock import patch

import frappe
from openpyxl import Workbook

from aios_v1.lib import workspace
from aios_v1.lib.workspace import (
    PREVIEW_MAX_BYTES,
    attach_private_files_to_message,
    list_my_files,
    preview_xlsx,
    save_private_file,
)

try:
    from frappe.tests import IntegrationTestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


def _make_user(email, first_name):
    if frappe.db.exists("User", email):
        return frappe.get_doc("User", email)
    return frappe.get_doc(
        {
            "doctype": "User",
            "email": email,
            "first_name": first_name,
            "enabled": 1,
            "send_welcome_email": 0,
            "user_type": "Website User",
            "aios_status": "Active",
            "roles": [{"role": "AIOS Client"}],
        }
    ).insert(ignore_permissions=True)


class TestWorkspaceFiles(IntegrationTestCase):
    USER_A = "_test.workspace.files.alpha@example.com"
    USER_B = "_test.workspace.files.beta@example.com"

    def setUp(self):
        super().setUp()
        self.original_commit = frappe.db.commit
        frappe.db.commit = lambda *args, **kwargs: None
        self._cleaned_up = False
        self.addCleanup(self._restore_and_rollback)
        self._physical_files = []
        _make_user(self.USER_A, "_Test Workspace Files Alpha")
        _make_user(self.USER_B, "_Test Workspace Files Beta")
        frappe.set_user("Administrator")
        self.conv_a = frappe.get_doc(
            {"doctype": "AIOS Conversation", "user": self.USER_A, "branch": "sales", "title": "Alpha"}
        ).insert(ignore_permissions=True)
        self.conv_a2 = frappe.get_doc(
            {
                "doctype": "AIOS Conversation",
                "user": self.USER_A,
                "branch": "sales",
                "title": "Alpha second",
            }
        ).insert(ignore_permissions=True)
        self.conv_b = frappe.get_doc(
            {"doctype": "AIOS Conversation", "user": self.USER_B, "branch": "sales", "title": "Beta"}
        ).insert(ignore_permissions=True)

    def _restore_and_rollback(self):
        if getattr(self, "_cleaned_up", False):
            return
        self._cleaned_up = True
        frappe.set_user("Administrator")
        for email in (self.USER_A, self.USER_B):
            for conv_name in frappe.get_all("AIOS Conversation", filters={"user": email}, pluck="name"):
                for f_name in frappe.get_all("File", filters={"attached_to_doctype": "AIOS Conversation", "attached_to_name": str(conv_name)}, pluck="name"):
                    frappe.delete_doc("File", f_name, ignore_permissions=True, force=True, delete_permanently=True)
                for msg_name in frappe.get_all("AIOS Message", filters={"conversation": conv_name}, pluck="name"):
                    for f_name in frappe.get_all("File", filters={"attached_to_doctype": "AIOS Message", "attached_to_name": str(msg_name)}, pluck="name"):
                        frappe.delete_doc("File", f_name, ignore_permissions=True, force=True, delete_permanently=True)
                    frappe.delete_doc("AIOS Message", msg_name, ignore_permissions=True, force=True, delete_permanently=True)
                frappe.delete_doc("AIOS Conversation", conv_name, ignore_permissions=True, force=True, delete_permanently=True)
            for contact_name in frappe.get_all("Contact", filters={"user": email}, pluck="name"):
                frappe.delete_doc("Contact", contact_name, ignore_permissions=True, force=True, delete_permanently=True)
            if frappe.db.exists("Notification Settings", email):
                frappe.delete_doc("Notification Settings", email, ignore_permissions=True, force=True, delete_permanently=True)
            if frappe.db.exists("User", email):
                frappe.delete_doc("User", email, ignore_permissions=True, force=False, delete_permanently=True)
        frappe.db.commit = self.original_commit
        frappe.db.rollback()
        for path in getattr(self, "_physical_files", []):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass

    def tearDown(self):
        self._restore_and_rollback()
        super().tearDown()

    def _save(self, conversation, user, marker):
        frappe.set_user(user)
        file_name = f"{marker}-{uuid.uuid4().hex[:8]}.csv"
        content_marker = f"PRIVATE-BODY-{uuid.uuid4().hex}"
        content = f"name\n{content_marker}\n".encode()
        saved = save_private_file(file_name, content, conversation.name, user)
        directory = frappe.get_site_path("private", "files")
        self._physical_files.extend(
            [os.path.join(directory, file_name), os.path.join(directory, os.path.basename(saved["file_url"]))]
        )
        return saved, content_marker

    def test_list_my_files_endpoint_is_exposed(self):
        self.assertTrue(
            callable(getattr(workspace, "list_my_files", None)),
            "workspace.list_my_files must expose the read-only file listing endpoint",
        )

    def test_user_a_sees_only_private_files_from_owned_conversations(self):
        own, _ = self._save(self.conv_a, self.USER_A, "alpha-owned")
        second, _ = self._save(self.conv_a2, self.USER_A, "alpha-second")
        self._save(self.conv_b, self.USER_B, "beta-private")

        frappe.set_user(self.USER_A)
        files = list_my_files()

        self.assertEqual({row["file_name"] for row in files}, {own["file_name"], second["file_name"]})
        self.assertEqual({row["conversation_id"] for row in files}, {str(self.conv_a.name), str(self.conv_a2.name)})
        self.assertNotIn(self.USER_B, json.dumps(files, default=str))

    def test_user_a_sees_files_attached_to_owned_messages(self):
        message_a = frappe.get_doc(
            {
                "doctype": "AIOS Message",
                "conversation": self.conv_a.name,
                "role": "user",
                "content": "Alpha message",
            }
        ).insert(ignore_permissions=True)
        message_b = frappe.get_doc(
            {
                "doctype": "AIOS Message",
                "conversation": self.conv_b.name,
                "role": "user",
                "content": "Beta message",
            }
        ).insert(ignore_permissions=True)
        file_a, _ = self._save(self.conv_a, self.USER_A, "alpha-message-file")
        file_b, _ = self._save(self.conv_b, self.USER_B, "beta-message-file")
        frappe.set_user(self.USER_A)
        attach_private_files_to_message([file_a["file_id"]], message_a.name, self.conv_a.name, self.USER_A)
        frappe.set_user(self.USER_B)
        attach_private_files_to_message([file_b["file_id"]], message_b.name, self.conv_b.name, self.USER_B)

        frappe.set_user(self.USER_A)
        files = list_my_files(str(self.conv_a.name))

        self.assertEqual([row["file_name"] for row in files], [file_a["file_name"]])
        self.assertEqual(files[0]["conversation_id"], str(self.conv_a.name))
        self.assertEqual(files[0]["conversation_title"], "Alpha")
        self.assertNotIn(file_b["file_url"], json.dumps(files, default=str))

    def test_file_cannot_be_attached_to_another_users_message(self):
        message_b = frappe.get_doc(
            {
                "doctype": "AIOS Message",
                "conversation": self.conv_b.name,
                "role": "user",
                "content": "Beta message",
            }
        ).insert(ignore_permissions=True)
        file_a, _ = self._save(self.conv_a, self.USER_A, "alpha-foreign-message")

        frappe.set_user(self.USER_A)
        with self.assertRaises(workspace.WorkspaceError):
            attach_private_files_to_message([file_a["file_id"]], message_b.name, self.conv_b.name, self.USER_A)

        bound = frappe.db.get_value(
            "File", file_a["file_id"], ["attached_to_doctype", "attached_to_name"], as_dict=True
        )
        self.assertEqual(bound.attached_to_doctype, "AIOS Conversation")
        self.assertEqual(str(bound.attached_to_name), str(self.conv_a.name))

    def test_conversation_filter_is_owner_scoped(self):
        first, _ = self._save(self.conv_a, self.USER_A, "alpha-filter-first")
        second, _ = self._save(self.conv_a2, self.USER_A, "alpha-filter-second")
        self._save(self.conv_b, self.USER_B, "beta-filter")

        frappe.set_user(self.USER_A)
        filtered = list_my_files(str(self.conv_a2.name))
        self.assertEqual([row["file_name"] for row in filtered], [second["file_name"]])
        self.assertEqual(list_my_files(str(self.conv_b.name)), [])
        self.assertNotEqual(first["file_name"], second["file_name"])

    def test_payload_has_file_id_but_no_filesystem_path_or_content(self):
        saved, content_marker = self._save(self.conv_a, self.USER_A, "private-content-marker")
        frappe.set_user(self.USER_A)

        files = list_my_files(str(self.conv_a.name))

        self.assertEqual(len(files), 1)
        self.assertEqual(
            set(files[0]),
            {
                "file_id",
                "conversation_id",
                "conversation_title",
                "branch",
                "file_name",
                "file_url",
                "file_size",
                "format",
                "creation",
                "message_role",
            },
        )
        self.assertTrue(files[0]["file_url"].startswith("/private/files/"))
        self.assertEqual(files[0]["file_id"], saved["file_id"])
        serialized = json.dumps(files, default=str)
        self.assertNotIn(content_marker, serialized)
        self.assertNotIn(frappe.get_site_path("private", "files"), serialized)

    def test_identical_file_rows_have_unique_file_id_and_remain_listed(self):
        marker = uuid.uuid4().hex[:8]
        content = f"duplicate\n{marker}\n".encode()
        frappe.set_user(self.USER_A)
        first = save_private_file(f"identik-satu-{marker}.csv", content, self.conv_a.name, self.USER_A)
        second = save_private_file(f"identik-dua-{marker}.csv", content, self.conv_a.name, self.USER_A)
        self._physical_files.extend(
            os.path.join(frappe.get_site_path("private", "files"), os.path.basename(file_url))
            for file_url in (first["file_url"], second["file_url"])
        )

        frappe.set_user(self.USER_A)
        listed = list_my_files(str(self.conv_a.name))
        matching = [row for row in listed if row.get("file_id") in {first["file_id"], second["file_id"]}]

        self.assertEqual({row["file_id"] for row in matching}, {first["file_id"], second["file_id"]})
        self.assertEqual(len(matching), 2)

    def test_conversation_without_files_returns_empty_list(self):
        frappe.set_user(self.USER_A)
        self.assertEqual(list_my_files(str(self.conv_a.name)), [])

    def test_file_query_is_explicitly_scoped_and_excludes_folders(self):
        frappe.set_user(self.USER_A)
        frappe_get_all = frappe.get_all
        with patch("aios_v1.lib.workspace.frappe.get_all", wraps=frappe_get_all) as get_all:
            self.assertEqual(list_my_files(str(self.conv_a.name)), [])

        file_calls = [call for call in get_all.call_args_list if call.args and call.args[0] == "File"]
        self.assertEqual(len(file_calls), 1)
        file_call = file_calls[0]
        self.assertEqual(file_call.kwargs["filters"]["owner"], self.USER_A)
        self.assertEqual(file_call.kwargs["filters"]["is_private"], 1)
        self.assertEqual(file_call.kwargs["filters"]["is_folder"], 0)
        self.assertEqual(file_call.kwargs["filters"]["attached_to_doctype"], "AIOS Conversation")
        self.assertEqual(file_call.kwargs["filters"]["attached_to_name"], ["in", [str(self.conv_a.name)]])
        self.assertTrue(file_call.kwargs["ignore_permissions"])
        self.assertEqual(file_call.kwargs["limit"], 500)

    def test_guest_is_rejected(self):
        frappe.set_user("Guest")
        with self.assertRaises(frappe.ValidationError):
            list_my_files()

    def _set_active_branches(self, keys):
        from aios_v1.lib import branch_activation

        doc = frappe.get_single(branch_activation.DOCTYPE)
        doc.set("branches", [])
        for key in sorted(keys):
            doc.append("branches", {"branch_key": key, "enabled": 1})
        doc.seeded = 1
        doc.save(ignore_permissions=True)
        branch_activation.clear_cache()

    def test_files_of_disabled_branch_are_hidden_then_restored(self):
        """D6 (Batch B): file riwayat cabang mati disembunyikan, bukan dihapus."""
        from aios_v1.lib import branch_activation

        saved, _ = self._save(self.conv_a, self.USER_A, "alpha-sales-file")
        frappe.set_user(self.USER_A)

        original = set(branch_activation.get_active_branches())
        self.addCleanup(self._set_active_branches, original)
        self._set_active_branches({"finance", "accounting", "purchasing"})
        self.assertEqual(list_my_files(), [])
        self.assertEqual(list_my_files(str(self.conv_a.name)), [])

        # D6: data tetap ada; setelah cabang dinyalakan, file muncul kembali.
        self.assertTrue(frappe.db.exists("AIOS Conversation", self.conv_a.name))
        self.assertTrue(frappe.db.exists("File", saved["file_id"]))
        self._set_active_branches({"sales", "finance", "accounting", "purchasing"})
        files = list_my_files()
        self.assertIn(saved["file_id"], {row["file_id"] for row in files})

    def _save_xlsx(self, conversation, user, marker, rows=None):
        wb = Workbook()
        ws = wb.active
        ws.title = "Ringkasan"
        for row in rows or [["Produk", "Qty"], ["AIOS Pro", 3]]:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        frappe.set_user(user)
        file_name = f"{marker}-{uuid.uuid4().hex[:8]}.xlsx"
        saved = save_private_file(file_name, buf.getvalue(), conversation.name, user)
        directory = frappe.get_site_path("private", "files")
        self._physical_files.extend(
            [os.path.join(directory, file_name), os.path.join(directory, os.path.basename(saved["file_url"]))]
        )
        return saved

    def test_preview_xlsx_allows_owner_by_id_or_url_and_blocks_others_and_guest(self):
        self.assertEqual(
            frappe.allowed_http_methods_for_whitelisted_func.get(preview_xlsx),
            ["GET"],
        )
        saved = self._save_xlsx(self.conv_a, self.USER_A, "alpha-sheet")

        frappe.set_user(self.USER_A)
        by_id = preview_xlsx(file_id=saved["file_id"])
        self.assertEqual(by_id["sheet"], "Ringkasan")
        self.assertEqual(by_id["rows"], [["Produk", "Qty"], ["AIOS Pro", "3"]])
        self.assertFalse(by_id["truncated"])

        # Fallback via file_url untuk artefak live-stream SSE yang tidak mengirim file_id
        by_url = preview_xlsx(file_url=saved["file_url"])
        self.assertEqual(by_url, by_id)

        frappe.set_user(self.USER_B)
        with self.assertRaises(frappe.DoesNotExistError):
            preview_xlsx(file_id=saved["file_id"])
        with self.assertRaises(frappe.DoesNotExistError):
            preview_xlsx(file_url=saved["file_url"])

        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            preview_xlsx(file_id=saved["file_id"])

    def test_preview_xlsx_rejects_non_xlsx_and_oversized_file(self):
        saved_csv, _ = self._save(self.conv_a, self.USER_A, "alpha-csv")
        frappe.set_user(self.USER_A)
        with self.assertRaises(frappe.ValidationError):
            preview_xlsx(file_id=saved_csv["file_id"])

        saved_xlsx = self._save_xlsx(self.conv_a, self.USER_A, "alpha-large")
        frappe.db.set_value("File", saved_xlsx["file_id"], "file_size", PREVIEW_MAX_BYTES + 1)
        frappe.set_user(self.USER_A)
        with self.assertRaises(frappe.ValidationError):
            preview_xlsx(file_id=saved_xlsx["file_id"])


if __name__ == "__main__":
    import unittest

    unittest.main()
