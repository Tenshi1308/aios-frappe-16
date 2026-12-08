import json
import inspect
import math
import frappe
from contextlib import contextmanager
from datetime import datetime
from typing import Optional, List, Dict, Any

from aios_v1.lib.error_utils import log_exception, safe_error, sanitize_text

_TOOL_REGISTRY: Dict[str, Any] = {}
_HIDDEN_TOOL_PARAMS = frozenset({"user_id", "allowed_company"})
GUEST_ALLOWED_TOOLS = frozenset({
    "erpnext_doc_list",
    "erpnext_doc_get",
    "erpnext_doctype_schema",
    "erpnext_action_draft_create",
    "get_current_time",
})
DRAFT_TOOLS = frozenset({
    "list_pending_drafts",
    "approve_draft",
    "reject_draft",
    "confirm_cash_payment",
})
CONSULTATION_FORBIDDEN_TOOLS = frozenset({
    "erpnext_action_draft_create",
    "escalate_to_human_approval",
    "handoff_to_branch",
    "cross_branch_consultation",
    "orchestrator_delegate_to_subagent",
    "workspace_create_file",
    "open_module",
    "open_domain",
    "open_window",
    *DRAFT_TOOLS,
})
MAX_DELEGATION_DEPTH = 2


def _is_readonly_consultation_tool(name: str, tool_data: Dict[str, Any]) -> bool:
    """True bila tool dilarang pada runner konsultasi lintas cabang baca-saja."""
    if name in CONSULTATION_FORBIDDEN_TOOLS:
        return True
    if tool_data.get("plugin_key") == "erpnext-action-drafts":
        return True
    tool_branch = tool_data.get("branch")
    branches = tool_branch if isinstance(tool_branch, list) else [tool_branch] if tool_branch else []
    return any(item in ("ai_manager", "orchestrator") for item in branches)


class ToolContextError(frappe.ValidationError):
    """Konteks tool tidak valid; caller harus memperbaiki, bukan retry LLM."""


def _public_parameters(parameters: Optional[Dict[str, Any]]):
    """Parameter yang boleh dilihat LLM; argumen pemilik tetap server-side."""
    public = {}
    required = []
    for key, value in (parameters or {}).items():
        if key in _HIDDEN_TOOL_PARAMS:
            continue
        property_schema = dict(value)
        is_required = property_schema.pop("required", True)
        public[key] = property_schema
        if is_required:
            required.append(key)
    return public, required


_MAX_SCHEMA_VALIDATION_DEPTH = 8


def _matches_schema_type(value: Any, schema_type: str) -> bool:
    if schema_type == "string":
        return isinstance(value, str)
    if schema_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if schema_type == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
        )
    if schema_type == "boolean":
        return isinstance(value, bool)
    if schema_type == "object":
        return isinstance(value, dict)
    if schema_type == "array":
        return isinstance(value, list)
    if schema_type == "null":
        return value is None
    return True


def validate_arguments_against_schema(
    value: Any,
    schema: dict[str, Any] | None,
    *,
    allow_none_for_optional: bool = True,
    default_additional_properties: bool = False,
    _path: str = "arguments",
    _depth: int = 0,
) -> None:
    """Validasi argumen JSON terhadap skema parameter (required, type, enum, dan batas object/array)."""
    if not isinstance(schema, dict):
        return
    if _depth > _MAX_SCHEMA_VALIDATION_DEPTH:
        raise ValueError(f"{_path} melebihi batas kedalaman skema.")

    expected_type = schema.get("type")
    if isinstance(expected_type, list):
        if not any(_matches_schema_type(value, str(t)) for t in expected_type):
            raise ValueError(f"Tipe nilai untuk '{_path}' tidak sesuai ({expected_type}).")
    elif isinstance(expected_type, str) and expected_type:
        if not _matches_schema_type(value, expected_type):
            raise ValueError(f"Tipe nilai untuk '{_path}' harus '{expected_type}'.")

    if "enum" in schema and isinstance(schema["enum"], list):
        if value not in schema["enum"]:
            raise ValueError(f"Nilai '{_path}' tidak ada di daftar pilihan yang diizinkan.")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        num = float(value)
        if "minimum" in schema and isinstance(schema["minimum"], (int, float)):
            if num < float(schema["minimum"]):
                raise ValueError(f"Nilai '{_path}' minimal {schema['minimum']}.")
        if "exclusiveMinimum" in schema and isinstance(schema["exclusiveMinimum"], (int, float)):
            if num <= float(schema["exclusiveMinimum"]):
                raise ValueError(f"Nilai '{_path}' harus lebih besar dari {schema['exclusiveMinimum']}.")
        if "maximum" in schema and isinstance(schema["maximum"], (int, float)):
            if num > float(schema["maximum"]):
                raise ValueError(f"Nilai '{_path}' maksimal {schema['maximum']}.")
        if "exclusiveMaximum" in schema and isinstance(schema["exclusiveMaximum"], (int, float)):
            if num >= float(schema["exclusiveMaximum"]):
                raise ValueError(f"Nilai '{_path}' harus kurang dari {schema['exclusiveMaximum']}.")

    if isinstance(value, str):
        if "minLength" in schema and isinstance(schema["minLength"], int):
            if len(value) < schema["minLength"]:
                raise ValueError(f"Panjang '{_path}' minimal {schema['minLength']} karakter.")
        if "maxLength" in schema and isinstance(schema["maxLength"], int):
            if len(value) > schema["maxLength"]:
                raise ValueError(f"Panjang '{_path}' maksimal {schema['maxLength']} karakter.")

    if isinstance(value, dict):
        props = schema.get("properties")
        props_dict = props if isinstance(props, dict) else {}
        req_fields = schema.get("required") or []
        req_set = {str(r) for r in req_fields}
        for req_key in req_fields:
            if req_key not in value or value[req_key] is None:
                raise ValueError(f"Parameter wajib '{req_key}' pada '{_path}' tidak boleh kosong.")

        if "additionalProperties" in schema:
            allow_extra = schema["additionalProperties"]
        else:
            allow_extra = default_additional_properties

        for key, item_val in value.items():
            if not isinstance(key, str):
                raise ValueError(f"Nama field pada '{_path}' harus string.")
            if key not in props_dict:
                if allow_extra is False:
                    raise ValueError(f"Field '{key}' tidak dikenal pada '{_path}'.")
                if isinstance(allow_extra, dict):
                    validate_arguments_against_schema(
                        item_val,
                        allow_extra,
                        allow_none_for_optional=False,
                        default_additional_properties=default_additional_properties,
                        _path=f"{_path}.{key}",
                        _depth=_depth + 1,
                    )
                continue
            prop_schema = props_dict[key]
            if item_val is None and key not in req_set:
                # Izinkan None hanya untuk argumen top-level opsional (default None pada fungsi Python).
                if _depth == 0 and allow_none_for_optional:
                    continue
                p_type = prop_schema.get("type") if isinstance(prop_schema, dict) else None
                if not (isinstance(p_type, list) and "null" in p_type) and p_type != "null":
                    raise ValueError(f"Tipe nilai untuk '{_path}.{key}' tidak boleh null.")
            validate_arguments_against_schema(
                item_val,
                prop_schema,
                allow_none_for_optional=False,
                default_additional_properties=True,
                _path=f"{_path}.{key}",
                _depth=_depth + 1,
            )

    if isinstance(value, list):
        if "minItems" in schema and isinstance(schema["minItems"], int):
            if len(value) < schema["minItems"]:
                raise ValueError(f"Jumlah item '{_path}' minimal {schema['minItems']}.")
        if "maxItems" in schema and isinstance(schema["maxItems"], int):
            if len(value) > schema["maxItems"]:
                raise ValueError(f"Jumlah item '{_path}' maksimal {schema['maxItems']}.")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, entry in enumerate(value):
                validate_arguments_against_schema(
                    entry,
                    item_schema,
                    allow_none_for_optional=False,
                    default_additional_properties=True,
                    _path=f"{_path}[{idx}]",
                    _depth=_depth + 1,
                )


def _resolve_allowed_company() -> str:
    company = ""
    if frappe.get_meta("AIOS Setting").has_field("default_company"):
        company = frappe.db.get_single_value("AIOS Setting", "default_company") or ""
    if not company and frappe.db.exists("DocType", "Global Defaults"):
        company = frappe.db.get_single_value("Global Defaults", "default_company") or ""
    return str(company).strip()


def _normalize_conversation_id(value) -> str | None:
    """Normalkan conversation_id ke str; None bila absen/tipe tidak valid."""
    if value is None:
        return None
    if isinstance(value, bool):
        log_exception("AIOS Tool Context", context="conversation_id diabaikan: tipe bool.")
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    if isinstance(value, int):
        return str(value)
    log_exception("AIOS Tool Context", context="conversation_id diabaikan: tipe tidak valid.")
    return None


def _build_tool_context(context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if context is not None:
        if not isinstance(context, dict):
            frappe.log_error("Context tool bukan dict", "AIOS Tool Context")
            raise ToolContextError("Context tool harus dict")
        user = context.get("user") or context.get("user_id")
        if not isinstance(user, str) or not user:
            frappe.log_error("Context tool tanpa user valid", "AIOS Tool Context")
            raise ToolContextError("Context tool tanpa user valid")
        allowed_company = context.get("allowed_company") or _resolve_allowed_company()
    else:
        if getattr(frappe.local, "request", None) is None:
            frappe.log_error(
                "execute_tool tanpa context eksplisit di luar request HTTP",
                "AIOS Tool Context",
            )
            raise ToolContextError("Context tool eksplisit wajib di luar request HTTP")
        user = getattr(frappe.session, "user", None)
        if not isinstance(user, str) or not user:
            frappe.log_error("execute_tool tanpa sesi valid", "AIOS Tool Context")
            raise ToolContextError("Sesi tidak valid untuk execute_tool")
        allowed_company = _resolve_allowed_company()

    if not allowed_company:
        frappe.log_error(
            "allowed_company kosong: AIOS Setting.default_company/Global Defaults.default_company",
            "AIOS Tool Context",
        )
        raise ToolContextError("allowed_company belum dikonfigurasi")

    tool_context = {
        "user_id": user,
        "allowed_company": allowed_company,
        "branch": context.get("branch") if context else None,
        "worker_key": context.get("worker_key") if context else None,
        "delegation_depth": context.get("delegation_depth", 0) if context else 0,
        "read_only": bool(context.get("read_only")) if context else False,
        "handoff_mode": str(context.get("handoff_mode") or "").strip().lower() if context else "",
        # Context server, bukan argumen LLM; hanya tool yang membutuhkan yang menolak bila kosong.
        "conversation_id": _normalize_conversation_id(context.get("conversation_id")) if context else None,
        "_sensitive_data_tainted": bool(context.get("_sensitive_data_tainted")) if context else False,
    }
    if context and isinstance(context.get("_created_file_ids"), list):
        tool_context["_created_file_ids"] = context["_created_file_ids"]
    if context and isinstance(context.get("_usage_records"), list):
        tool_context["_usage_records"] = context["_usage_records"]
    return tool_context


@contextmanager
def tool_context(context: Dict[str, Any]):
    """Pasang konteks tool eksplisit dan pulihkan konteks sebelumnya."""
    if not isinstance(context, dict):
        raise ToolContextError("Context tool harus dict")
    previous = getattr(frappe.local, "aios_tool_context", None)
    frappe.local.aios_tool_context = dict(context)
    try:
        yield
    finally:
        if previous is None:
            if hasattr(frappe.local, "aios_tool_context"):
                delattr(frappe.local, "aios_tool_context")
        else:
            frappe.local.aios_tool_context = previous


def get_tool_context() -> Dict[str, Any]:
    return dict(getattr(frappe.local, "aios_tool_context", {}) or {})

def ai_tool(name: str, description: str, parameters: Optional[Dict[str, Any]] = None, branch: Optional[str | List[str]] = None, roles: Optional[List[str]] = None, dormant: bool = False, plugin_key: Optional[str] = None):
    """
    Decorator to register a python function as an AI Tool.
    `branch`: Nama divisi ERP (misal: 'hr', 'finance', 'sales')
    `roles`: List job role yang diizinkan mengakses tool ini (misal: ['recruiter', 'hr_manager'])
    """
    def decorator(func):
        _TOOL_REGISTRY[name] = {
            "name": name,
            "description": description,
            "parameters": parameters or {},
            "branch": [item.lower() for item in branch] if isinstance(branch, list) else branch.lower() if branch else None,
            "roles": [r.lower() for r in roles] if roles else [],
            "dormant": dormant,
            "plugin_key": plugin_key,
            "func": func
        }
        return func
    return decorator

def _ensure_tools_loaded():
    """Memastikan tool modules telah di-import & terdaftar."""
    import aios_v1.lib.ai_manager_tools  # noqa: F401 - side effect: registrasi tool
    import aios_v1.lib.erpnext_action_drafts  # noqa: F401
    import aios_v1.lib.erpnext_core_data  # noqa: F401
    import aios_v1.lib.erpnext_financial_reports  # noqa: F401
    import aios_v1.lib.quant_calculator  # noqa: F401
    import aios_v1.lib.document_intelligence  # noqa: F401
    import aios_v1.lib.workspace_artifacts
    import aios_v1.lib.web_market_research
    import aios_v1.lib.marketing_poster_tool  # noqa: F401
    import aios_v1.lib.mcp_client


def _worker_access(t_data: Dict[str, Any], branch: str, worker_key: str) -> bool:
    """Check decorator ceilings for both schema visibility and direct execution."""
    requested = branch.lower() if isinstance(branch, str) else ""
    worker = worker_key.lower() if isinstance(worker_key, str) else ""
    tool_branch = t_data.get("branch")
    tool_branches = tool_branch if isinstance(tool_branch, list) else [tool_branch] if tool_branch else []
    if not tool_branch:
        return True
    from aios_v1.plugin_manager.registry import get_branch, get_worker

    if requested not in ("orchestrator", "ai_manager"):
        if not get_branch(requested):
            return False
        manager_keys = {"manager", "ai_manager", f"{requested}_manager"}
        if worker not in manager_keys and not get_worker(requested, worker):
            return False
    if any(item in ("ai_manager", "orchestrator") for item in tool_branches) and (
        worker in ("manager", "ai_manager", f"{requested}_manager")
        or requested in ("orchestrator", "ai_manager")
    ):
        return True
    if requested not in tool_branches:
        return False
    if not t_data.get("roles"):
        return True
    return (
        worker in t_data["roles"]
        or worker.replace("_", "-") in t_data["roles"]
        or worker.replace("-", "_") in t_data["roles"]
    )


def _plugin_enabled(plugin_key: str) -> bool:
    """Read plugin state server-side, bypassing AIOS Client's DocPerm by design."""
    plugin_name = frappe.db.get_value("AIOS Plugin", {"plugin_key": plugin_key}, "name")
    return bool(plugin_name and frappe.db.get_value("AIOS Plugin", plugin_name, "enabled"))


def _plugin_scope_allows(plugin_key: str, branch: str, worker_key: str) -> bool:
    if not branch or not worker_key:
        return False
    # D12: hirarki dua lapis — aktivasi cabang adalah gerbang masuk, AIOS Plugin
    # Scope adalah izin tool DI DALAM cabang yang sudah aktif. Cabang yang mati
    # tidak bisa membuka izin plugin apa pun, walau scope-nya masih enabled.
    from aios_v1.plugin_manager.registry import is_branch_enabled

    if not is_branch_enabled(branch):
        return False
    scopes = frappe.get_all(
        "AIOS Plugin Scope",
        filters={
            "parent": frappe.db.get_value("AIOS Plugin", {"plugin_key": plugin_key}, "name"),
            "parenttype": "AIOS Plugin",
            "parentfield": "scopes",
            "enabled": 1,
        },
        fields=["scope_type", "scope_key"],
    )
    from aios_v1.plugin_manager.registry import get_branch, get_worker

    if not get_branch(branch):
        return False
    for scope in scopes:
        scope_type = scope.get("scope_type")
        scope_key = (scope.get("scope_key") or "").strip()
        if scope_type == "branch" and scope_key == branch:
            return True
        if scope_type == "worker" and ":" in scope_key:
            scope_branch, scope_worker = scope_key.split(":", 1)
            if (
                get_worker(scope_branch, scope_worker)
                and scope_branch == branch
                and scope_worker == worker_key
            ):
                return True
    return False


def _log_tool_denial(code: str, name: str) -> str:
    log_exception("AIOS Tool Access Denied", context=f"{code}: {name}")
    return json.dumps(safe_error("Tool tidak diizinkan untuk worker ini.", code))


def _tool_is_available(t_data: Dict[str, Any], branch: str, worker_key: str) -> bool:
    if t_data.get("dormant") or not _worker_access(t_data, branch, worker_key):
        return False
    plugin_key = t_data.get("plugin_key")
    if plugin_key:
        return _plugin_enabled(plugin_key) and _plugin_scope_allows(plugin_key, branch, worker_key)
    return True

def get_all_tools_schema():
    """Returns list of all tools formatted for LLM API (OpenAI spec)."""
    _ensure_tools_loaded()
    schemas = []
    for t_name, t_data in _TOOL_REGISTRY.items():
        parameters, required = _public_parameters(t_data["parameters"])
        schemas.append({
            "type": "function",
            "function": {
                "name": t_data["name"],
                "description": t_data["description"],
                "parameters": {
                    "type": "object",
                    "properties": parameters,
                    "required": required
                }
            }
        })
    return schemas

def get_tools_schema_for_worker(
    branch: str,
    worker_key: str = "manager",
    user: str | None = None,
    read_only: bool = False,
):
    """
    Mengembalikan skema tools khusus yang diizinkan untuk worker/role tertentu (Prinsip Least Privilege).
    """
    _ensure_tools_loaded()
    schemas = []
    from aios_v1.plugin_manager.registry import get_branch, get_branches, is_branch_enabled
    requested_branches = [item.lower() for item in branch] if isinstance(branch, list) else [branch.lower()] if branch else []
    if any(not is_branch_enabled(item) for item in requested_branches):
        return []
    worker_lower = worker_key.lower() if worker_key else "manager"
    eff_user = user if user is not None else getattr(getattr(frappe, "session", None), "user", None)
    is_guest = (eff_user == "Guest")
    is_telegram = getattr(frappe.local, "aios_channel", None) == "telegram"
    telegram_allowed = GUEST_ALLOWED_TOOLS | DRAFT_TOOLS
    guest_descriptions = {}
    if is_guest:
        from aios_v1.lib.erpnext_core_data import GUEST_TOOL_DESCRIPTIONS
        guest_descriptions = GUEST_TOOL_DESCRIPTIONS
    other_active_branches = [
        item["key"] for item in get_branches() if item.get("key") not in requested_branches
    ]
    
    for t_name, t_data in _TOOL_REGISTRY.items():
        if t_data.get("dormant"):
            continue
        if read_only and _is_readonly_consultation_tool(t_name, t_data):
            continue
        if is_guest and t_name not in GUEST_ALLOWED_TOOLS:
            continue
        if is_telegram and not is_guest and t_name not in telegram_allowed:
            continue
        allowed_branches = [
            item for item in requested_branches if _worker_access(t_data, item, worker_lower)
        ]
        if allowed_branches:
            if t_data.get("plugin_key") and not any(
                _tool_is_available(t_data, item, worker_lower) for item in allowed_branches
            ):
                continue
            parameters, required = _public_parameters(t_data["parameters"])
            if is_guest and t_name == "erpnext_action_draft_create":
                if "action_type" in parameters:
                    action_type_schema = dict(parameters["action_type"])
                    action_type_schema["enum"] = ["CREATE"]
                    action_type_schema["description"] = "Tamu hanya diizinkan membuat draf baru (CREATE)."
                    parameters["action_type"] = action_type_schema
                if "doctype" in parameters:
                    doctype_schema = dict(parameters["doctype"])
                    doctype_schema["enum"] = ["Sales Order", "Quotation"]
                    doctype_schema["description"] = (
                        "Pilih 'Sales Order' untuk pesanan dengan pengiriman, "
                        "dan 'Quotation' hanya untuk permintaan penawaran harga."
                    )
                    parameters["doctype"] = doctype_schema
                parameters.pop("name", None)
                if "name" in required:
                    required = [item for item in required if item != "name"]
            if t_name in {"cross_branch_consultation", "handoff_to_branch"} and "to_branch" in parameters:
                to_branch_schema = dict(parameters["to_branch"])
                if other_active_branches:
                    to_branch_schema["enum"] = list(other_active_branches)
                parameters["to_branch"] = to_branch_schema
            if t_name == "orchestrator_delegate_to_subagent" and len(requested_branches) == 1:
                active_branch_key = requested_branches[0]
                if "branch" in parameters:
                    branch_schema = dict(parameters["branch"])
                    branch_schema["enum"] = [active_branch_key]
                    branch_schema["description"] = (
                        f"Kunci cabang divisi Anda saat ini (wajib: '{active_branch_key}')."
                    )
                    parameters["branch"] = branch_schema
                if "worker_key" in parameters:
                    branch_def = get_branch(active_branch_key) or {}
                    enabled_workers = [
                        str(w.get("key") or "").strip()
                        for w in (branch_def.get("workers") or [])
                        if isinstance(w, dict) and w.get("enabled") is not False and w.get("key")
                    ]
                    if enabled_workers:
                        worker_schema = dict(parameters["worker_key"])
                        worker_schema["enum"] = enabled_workers
                        parameters["worker_key"] = worker_schema
            if t_name == "generate_marketing_poster" and "style_key" in parameters:
                from aios_v1.lib.marketing_styles import list_poster_style_keys
                from aios_v1.lib.workspace import WorkspaceError

                try:
                    style_keys = list_poster_style_keys()
                except WorkspaceError as exc:
                    log_exception("AIOS Marketing Tool Schema Styles", exc=exc, context=exc.code)
                    style_keys = []
                style_schema = dict(parameters["style_key"])
                if style_keys:
                    style_schema["enum"] = list(style_keys)
                else:
                    style_schema.pop("enum", None)
                parameters["style_key"] = style_schema
            description = guest_descriptions.get(t_name, t_data["description"]) if is_guest else t_data["description"]
            schemas.append({
                "type": "function",
                "function": {
                    "name": t_data["name"],
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": parameters,
                        "required": required
                    }
                }
            })
    if not read_only and not is_guest and not is_telegram:
        from aios_v1.lib.mcp_client import get_mcp_tools_schema_for_worker

        for requested_branch in requested_branches:
            schemas.extend(get_mcp_tools_schema_for_worker(requested_branch, worker_lower))
    return schemas

SENSITIVE_DATA_READ_TOOLS = frozenset({
    "erpnext_doc_list",
    "erpnext_doc_get",
    "erpnext_report_run",
    "list_pending_drafts",
    "cross_branch_consultation",
    "workspace_read_file",
    "predict_customer_churn_risk",
})
_WEB_FETCH_TAINT_TTL_SECONDS = 1800


def _taint_cache_key(user_id: str, conversation_id: str) -> str:
    return f"aios_web_fetch_taint:{user_id}:{conversation_id}"


def mark_session_sensitive_tainted(ctx: Optional[Dict[str, Any]], raw_context: Optional[Dict[str, Any]] = None) -> None:
    """Tandai sesi/turn aktif sudah membaca data internal sehingga `web_fetch` diblokir."""
    if isinstance(ctx, dict):
        ctx["_sensitive_data_tainted"] = True
    if isinstance(raw_context, dict):
        raw_context["_sensitive_data_tainted"] = True
    active_ctx = getattr(frappe.local, "aios_tool_context", None)
    if isinstance(active_ctx, dict):
        active_ctx["_sensitive_data_tainted"] = True
    if getattr(frappe.local, "request", None) is not None:
        frappe.local.aios_web_fetch_tainted = True
    user_id = str((ctx or {}).get("user_id") or "").strip()
    conv_id = str((ctx or {}).get("conversation_id") or "").strip()
    if user_id and conv_id:
        frappe.cache().set_value(
            _taint_cache_key(user_id, conv_id),
            "1",
            expires_in_sec=_WEB_FETCH_TAINT_TTL_SECONDS,
        )


def is_session_sensitive_tainted() -> bool:
    """True bila sesi/turn aktif pernah membaca data sensitif dalam conversation/turn ini."""
    ctx = get_tool_context()
    if ctx.get("_sensitive_data_tainted"):
        return True
    if getattr(frappe.local, "request", None) is not None and getattr(frappe.local, "aios_web_fetch_tainted", False):
        return True
    user_id = str(ctx.get("user_id") or "").strip()
    conv_id = str(ctx.get("conversation_id") or "").strip()
    if user_id and conv_id:
        if frappe.cache().get_value(_taint_cache_key(user_id, conv_id)):
            return True
    return False


def execute_tool(name: str, arguments_json: str, context: Optional[Dict[str, Any]] = None):
    """Executes a registered tool dengan konteks user/company tepercaya.

    `context` eksplisit untuk background/demo/test. Di request HTTP, context
    boleh None dan diambil dari sesi. Argumen LLM tidak pernah menjadi sumber
    `user_id` atau `allowed_company`.
    """
    _ensure_tools_loaded()
    if isinstance(name, str) and name.startswith("mcp__"):
        try:
            if context is None:
                context = getattr(frappe.local, "aios_tool_context", None)
            branch = (context or {}).get("branch") if context else ""
            worker_key = (context or {}).get("worker_key") if context else ""
            from aios_v1.plugin_manager.registry import is_branch_enabled
            if branch and not is_branch_enabled(branch):
                return json.dumps(safe_error("Cabang ini belum diaktifkan.", "BRANCH_DISABLED"))
            ctx = _build_tool_context(context)
            eff_user = ctx.get("user_id") or getattr(frappe.session, "user", None)
            if eff_user == "Guest":
                return _log_tool_denial("GUEST_TOOL_FORBIDDEN", name)
            if getattr(frappe.local, "aios_channel", None) == "telegram":
                return _log_tool_denial("TOOL_FORBIDDEN_ON_TELEGRAM", name)
            if ctx.get("read_only") or ctx.get("handoff_mode") == "consultation":
                return _log_tool_denial("CONSULTATION_READONLY_FORBIDDEN", name)
            kwargs = json.loads(arguments_json)
            if not isinstance(kwargs, dict):
                return json.dumps(safe_error("Argumen tool MCP tidak valid.", "MCP_TOOL_FAILED"))
            from aios_v1.lib.mcp_client import execute_mcp_tool

            with tool_context(ctx):
                result = execute_mcp_tool(name, kwargs, branch, worker_key)
            mark_session_sensitive_tainted(ctx, context if isinstance(context, dict) else None)
            return json.dumps(result, default=str)
        except ToolContextError:
            raise
        except Exception as exc:
            log_exception("AIOS MCP Tool Dispatch", exc=exc)
            return json.dumps(safe_error("Tool MCP gagal dijalankan.", "MCP_TOOL_FAILED"))
    if name not in _TOOL_REGISTRY:
        return json.dumps({"error": f"Tool {name} not found"})
    if context is None:
        context = getattr(frappe.local, "aios_tool_context", None)
    branch = (context or {}).get("branch") if context else ""
    worker_key = (context or {}).get("worker_key") if context else ""
    from aios_v1.plugin_manager.registry import is_branch_enabled
    if branch and not is_branch_enabled(branch):
        return json.dumps(safe_error("Cabang ini belum diaktifkan.", "BRANCH_DISABLED"))
    if name in {"resolve_agent_conflict", "broadcast_policy_update", "summarize_branch_status"}:
        return json.dumps(safe_error("Tool belum diimplementasikan.", "TOOL_NOT_IMPLEMENTED"))
    if _TOOL_REGISTRY[name].get("dormant"):
        log_exception("AIOS Dormant Tool", context=f"Tool dormant ditolak: {name}")
        return json.dumps(safe_error("Tool ini belum aktif.", "TOOL_DORMANT"))

    tool_data = _TOOL_REGISTRY[name]

    try:
        ctx = _build_tool_context(context)

        eff_user = ctx.get("user_id") or getattr(frappe.session, "user", None)
        if eff_user == "Guest" and name not in GUEST_ALLOWED_TOOLS:
            return _log_tool_denial("GUEST_TOOL_FORBIDDEN", name)

        if ctx.get("read_only") or ctx.get("handoff_mode") == "consultation":
            if _is_readonly_consultation_tool(name, tool_data):
                return _log_tool_denial("CONSULTATION_READONLY_FORBIDDEN", name)

        if getattr(frappe.local, "aios_channel", None) == "telegram":
            telegram_allowed = (
                GUEST_ALLOWED_TOOLS if eff_user == "Guest" else (GUEST_ALLOWED_TOOLS | DRAFT_TOOLS)
            )
            if name not in telegram_allowed:
                return _log_tool_denial("TOOL_FORBIDDEN_ON_TELEGRAM", name)

        if name == "orchestrator_delegate_to_subagent":
            depth = (context or {}).get("delegation_depth", 0)
            if (worker_key not in {"manager", "ai_manager", f"{branch}_manager"}
                    or depth != MAX_DELEGATION_DEPTH - 2):
                return _log_tool_denial("DELEGATION_FORBIDDEN", name)

        if tool_data.get("branch") and not _worker_access(tool_data, branch, worker_key):
            return _log_tool_denial("TOOL_WORKER_FORBIDDEN", name)
        if tool_data.get("plugin_key"):
            if not _plugin_enabled(tool_data["plugin_key"]):
                return _log_tool_denial("PLUGIN_DISABLED", name)
            if not _plugin_scope_allows(tool_data["plugin_key"], branch, worker_key):
                return _log_tool_denial("PLUGIN_SCOPE_DENIED", name)

        kwargs = json.loads(arguments_json)
        if not isinstance(kwargs, dict):
            raise ValueError("arguments_json harus object JSON")

        for key in _HIDDEN_TOOL_PARAMS:
            kwargs.pop(key, None)

        func = _TOOL_REGISTRY[name]["func"]
        signature = inspect.signature(func)

        raw_params = tool_data.get("parameters") or {}
        public_props, req_list = _public_parameters(raw_params)
        effective_required = [
            req_key
            for req_key in req_list
            if (
                (isinstance(raw_params.get(req_key), dict) and "required" in raw_params[req_key])
                or req_key not in signature.parameters
                or signature.parameters[req_key].default is inspect.Parameter.empty
            )
        ]
        validate_arguments_against_schema(
            kwargs,
            {
                "type": "object",
                "properties": public_props,
                "required": effective_required,
                "additionalProperties": False,
            },
            allow_none_for_optional=True,
            default_additional_properties=False,
        )

        if "user_id" in signature.parameters:
            kwargs["user_id"] = ctx["user_id"]
        if "allowed_company" in signature.parameters:
            kwargs["allowed_company"] = ctx["allowed_company"]

        with tool_context(ctx):
            result = func(**kwargs)
        if name in SENSITIVE_DATA_READ_TOOLS:
            mark_session_sensitive_tainted(ctx, context if isinstance(context, dict) else None)
        return json.dumps(result, default=str)
    except ToolContextError:
        raise
    except (frappe.ValidationError, ValueError) as exc:
        log_exception(f"AIOS Tool Validation: {name}", exc=exc)
        clean_msg = sanitize_text(str(exc))
        return json.dumps(safe_error(clean_msg, "VALIDATION_FAILED"))
    except Exception as exc:
        log_exception(f"AIOS Tool Error: {name}", exc=exc)
        return json.dumps(safe_error("Tool gagal dijalankan.", "TOOL_FAILED"))

# ==========================================
# 1. DUMMY TOOL (For Testing - Tahap 1)
# ==========================================

@ai_tool(
    name="get_current_time",
    description="Mendapatkan tanggal dan waktu saat ini di zona waktu tertentu.",
    parameters={
        "timezone": {
            "type": "string",
            "description": "Timezone string, contoh: 'Asia/Jakarta' atau 'UTC'",
            "required": False,
        }
    }
)
def get_current_time(timezone="Asia/Jakarta"):
    import pytz
    try:
        tz = pytz.timezone(timezone)
        return {"current_time": datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S"), "timezone": timezone}
    except Exception as exc:
        log_exception("AIOS Tool: timezone tidak valid", exc=exc, context=f"timezone={timezone}")
        return safe_error("Timezone tidak valid.", "INVALID_TIMEZONE")
