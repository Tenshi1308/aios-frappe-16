"""Saat `frappe` tidak tersedia (CI), hanya test murni-statis yang dikumpulkan.

Sejumlah file di direktori ini meng-`import frappe` di module level. Tanpa frappe,
pytest berhenti di fase collect (`Interrupted: ... errors during collection`, exit 2) —
`@unittest.skip` tidak pernah dievaluasi. Karena itu suite integrasi dibuang dari
collection, bukan di-skip.
"""

import importlib.util
from pathlib import Path

if importlib.util.find_spec("frappe") is None:
    STATIC = {
        "test_app_structure.py",
        "test_repo_hygiene.py",
        "test_import_smoke.py",
        "test_no_adapter_refs.py",
        "test_security_baseline.py",
        "test_setup_hooks_schema.py",
        "test_auth_switch_contract.py",
        "test_doctype_exists.py",
        "test_draft_contract.py",
        "test_third_party_notices.py",
        "test_frontend_no_hardcode.py",
        "test_sales_command_center_frontend.py",
        "test_connector_contract.py",
        "test_connector_rules.py",
    }
    collect_ignore = [
        p.name for p in Path(__file__).parent.glob("test_*.py") if p.name not in STATIC
    ]
