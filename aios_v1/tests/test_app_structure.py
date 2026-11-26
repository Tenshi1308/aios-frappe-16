"""Kontrak struktur app (K3/A3/A4/A9/A11). Hijau sejak #2 — penjaga regresi."""

import json
import unittest
from pathlib import Path

# 16 skrip debug/test di root package (docs/05.2 §E, K3) — dihapus #2
K3_SCRIPTS = [
    "check_db.py",
    "fix_perms.py",
    "migrate_schema.py",
    "seed_auth.py",
    "get_error.py",
    "create_dummy_draft.py",
    "test_stream.py",
    "test_whitelist.py",
    "test_dispatcher_direct.py",
    "test_login_direct.py",
    "add_page.py",
    "add_shortcuts.py",
    "setup_tahap2.py",
    "check_draft.py",
    "inspect_setting.py",
    "read_setting.py",
]

# 13 sebelum aktivasi cabang per client (Tahap 2 menambah 2 DocType);
# +2 di fitur aktivasi cabang (AIOS Branch Activation & Item) +1 AIOS Proactive Detector Threshold = 16.
EXPECTED_DOCTYPE_COUNT = 16

# test file: apps/aios_v1/aios_v1/tests/test_app_structure.py
REPO_ROOT = Path(__file__).resolve().parents[2]  # apps/aios_v1/
OUTER_PKG = REPO_ROOT / "aios_v1"  # apps/aios_v1/aios_v1/ (K3, api.py, doctype, page)
INNER_PKG = Path(__file__).resolve().parent.parent  # apps/aios_v1/aios_v1/ (managers, www)


class TestAppStructure(unittest.TestCase):
    def test_no_doctype_or_page_outside_package(self):
        self.assertFalse((OUTER_PKG / "doctype").exists(), "doctype/ di luar package")
        self.assertFalse((OUTER_PKG / "page").exists(), "page/ di luar package")

    def test_no_shadowed_api_module(self):
        self.assertFalse((OUTER_PKG / "api.py").exists(), "aios_v1/api.py ter-shadow oleh api/")

    def test_no_empty_managers(self):
        managers = INNER_PKG / "managers"
        empty = [p.name for p in managers.glob("*.py") if p.stat().st_size == 0]
        self.assertEqual(empty, [], f"File 0 byte di managers/: {empty}")

    def test_no_web_handler_html(self):
        self.assertFalse(
            (INNER_PKG / "www" / "aios_web_handler.html").exists(),
            "www/aios_web_handler.html (A11) masih ada",
        )

    def test_no_k3_debug_scripts(self):
        leftover = [s for s in K3_SCRIPTS if (OUTER_PKG / s).exists()]
        self.assertEqual(leftover, [], f"Skrip K3 masih ada: {leftover}")

    def test_doctype_count_is_16(self):
        # doctype hidup di aios_v1/aios_v1/aios_v1/doctype/ (paket frappe yang di-walk bench migrate);
        # salinan lama aios_v1/aios_v1/doctype/{aios_mapping,aios_mapping_entry} dihapus di #2 (A4).
        pkg_doctype = Path(__file__).resolve().parents[1] / "aios_v1" / "doctype"
        found = sorted(
            d.name for d in pkg_doctype.iterdir() if d.is_dir() and (d / "__init__.py").exists()
        )
        self.assertEqual(
            len(found), EXPECTED_DOCTYPE_COUNT, f"Doctype terdeteksi {len(found)}: {found}"
        )

    def test_frontend_does_not_depend_on_xlsx(self):
        pkg = json.loads((REPO_ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
        self.assertNotIn("xlsx", pkg.get("dependencies", {}))
        self.assertNotIn("xlsx", pkg.get("devDependencies", {}))
        artifact_vue = (
            REPO_ROOT / "frontend" / "src" / "components" / "windows" / "ArtifactWindow.vue"
        ).read_text(encoding="utf-8")
        self.assertNotIn("from 'xlsx'", artifact_vue)
        self.assertNotIn('from "xlsx"', artifact_vue)
