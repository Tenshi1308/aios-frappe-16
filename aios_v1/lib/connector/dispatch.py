"""Thread resolution and inbound message dispatch for the Telegram channel.

One job: turn an inbound update into (a) an `AIOS Channel Thread` bound to an
existing workspace user, and (b) a reply produced by the existing Sales manager
stream. No ERPNext writes happen here — the manager's tool loop only creates
`Pending Action Draft` documents, which a human approves in Ekasa Desk.

Identity: the whole block runs as the resolved channel user (linked user or Guest) because the chat
path (`handle_stream`, `create_draft`, `save_private_file`) reads
`frappe.session.user`. In a background worker `frappe.connect()` leaves the
session as `Administrator`, which would bypass every permission — so the user is
set explicitly and restored in `finally`.
"""

from __future__ import annotations

import json
import re
import time

import frappe
from frappe.utils import now_datetime

from aios_v1.lib.connector import BRANCH, CHANNEL, audit, rules, telegram_client
from aios_v1.lib.connector.explain import explain_flag
from aios_v1.lib.connector.notify import get_channel_recipients, notify_flag
from aios_v1.lib.error_utils import log_exception, safe_error
from aios_v1.managers import get_manager
from aios_v1.services.usage import check_site_token_quota

SETTING_DOCTYPE = "AIOS Telegram Setting"
THREAD_DOCTYPE = "AIOS Channel Thread"
FLAG_DOCTYPE = "AIOS Conversation Flag"
MESSAGE_DOCTYPE = "AIOS Message"
CONVERSATION_DOCTYPE = "AIOS Conversation"

NO_OWNER_REPLY = "Maaf, layanan ini belum siap. Silakan hubungi admin."
BUSY_REPLY = "Maaf, sedang ada kendala di sistem kami. Boleh coba lagi sebentar lagi?"
QUOTA_REPLY = "Maaf, layanan sedang tidak tersedia. Silakan hubungi admin."
RATE_LIMIT_MSG = "Maaf, Anda telah mencapai batas pengiriman pesan sementara. Mohon tunggu beberapa saat sebelum mengirim pesan kembali."

RATE_LIMIT_MINUTE = 15
RATE_LIMIT_HOUR = 60
RATE_LIMIT_DAY = 200
GUEST_DRAFT_LIMIT_DAY = 5
TELEGRAM_MAX_MESSAGE_LENGTH = 4096

GUEST_COMMANDS: list[dict[str, str]] = [
    {"command": "start", "description": "Mulai percakapan baru"},
    {"command": "clear", "description": "Bersihkan riwayat percakapan"},
]

EMPLOYEE_COMMANDS: list[dict[str, str]] = [
    *GUEST_COMMANDS,
    {"command": "unlink", "description": "Putuskan tautan akun karyawan"},
]


def _sync_chat_commands(chat_id, is_linked: bool) -> bool:
    """Best-effort sync of per-chat Telegram slash commands; never raises."""
    commands = EMPLOYEE_COMMANDS if is_linked else GUEST_COMMANDS
    try:
        return bool(telegram_client.set_my_commands(chat_id, commands))
    except Exception as exc:
        log_exception("AIOS Connector Commands Sync", exc=exc, context=f"chat={chat_id}")
        return False


def _is_active_linked_employee(user: str) -> bool:
    """Verifikasi bahwa linked_user masih aktif (enabled=1, aios_status='Active', role AIOS Client)."""
    if not user or user in ("Guest", "Administrator"):
        return False
    row = frappe.db.get_value("User", user, ["enabled", "aios_status"], as_dict=True)
    if not row or int(row.get("enabled") or 0) != 1:
        return False
    if str(row.get("aios_status") or "").strip() != "Active":
        return False
    return "AIOS Client" in set(frappe.get_roles(user))


def _resolve_effective_thread_user(thread: dict, chat_id: str | int) -> str:
    """Kembalikan linked_user bila masih aktif; jika tidak, cabut tautan, rotasi sesi, dan layani sebagai Guest."""
    linked_user = str(thread.get("linked_user") or "").strip()
    if not linked_user:
        return "Guest"
    if _is_active_linked_employee(linked_user):
        return linked_user

    log_exception(
        "AIOS Connector Inactive Linked User",
        context=f"thread={thread.get('name')}; user={linked_user}; chat={chat_id}",
    )
    from aios_v1.lib.connector.linking import unlink_thread

    try:
        unlink_thread(chat_id)
    except Exception as exc:
        log_exception("AIOS Connector Auto-Unlink Failed", exc=exc, context=f"chat={chat_id}")
    thread["linked_user"] = None
    refreshed_conv = frappe.db.get_value(THREAD_DOCTYPE, thread.get("name"), "conversation")
    if refreshed_conv:
        thread["conversation"] = str(refreshed_conv)
    _sync_chat_commands(chat_id, False)
    return "Guest"


def _strip_inline_markdown(line: str) -> str:
    """Convert inline markdown syntax in one line to readable plain text."""
    line = re.sub(r"\[([^\[\]]+)\]\(([^()\s]+)\)", r"\1 (\2)", line)
    line = re.sub(r"`([^`]+)`", r"\1", line)
    line = line.replace("`", "")
    line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
    line = re.sub(r"__(.+?)__", r"\1", line)
    line = line.replace("**", "")
    line = re.sub(r"(?<!\w)\*([^\s*](?:[^*\n]*?[^\s*])?)\*(?!\w)", r"\1", line)
    line = re.sub(
        r"(?<![A-Za-z0-9])_([^\s_](?:[^_\n]*?[^\s_])?)_(?![A-Za-z0-9])",
        r"\1",
        line,
    )
    return line


def sanitize_guest_telegram_reply(text: str) -> str:
    """Sanitasi keluaran AI untuk tamu Telegram agar nama field/DocType internal tidak bocor."""
    from aios_v1.managers.base_manager import sanitize_guest_internal_leaks

    return sanitize_guest_internal_leaks(text)


def format_telegram_plain_text(text: str) -> str:
    """Convert AI markdown output into clean plain text for Telegram without dropping content."""
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    output_lines: list[str] = []

    for raw_line in normalized.split("\n"):
        if re.match(r"^\s*```.*$", raw_line):
            continue

        stripped = raw_line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1:
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(not c or re.match(r"^:?-{2,}:?$", c) for c in cells):
                continue
            cleaned_cells = [c for c in (_strip_inline_markdown(c).strip() for c in cells) if c]
            if cleaned_cells:
                output_lines.append(f"- {' — '.join(cleaned_cells)}")
            continue

        line = re.sub(r"^\s*#{1,6}\s+", "", raw_line)
        line = re.sub(r"^(\s*)\*\s+", r"\1- ", line)
        output_lines.append(_strip_inline_markdown(line).rstrip())

    result = re.sub(r"\n{3,}", "\n\n", "\n".join(output_lines))
    return result.strip()


def _pack_units(units: list[str], sep: str, max_length: int) -> list[str]:
    """Pack text units with separator without exceeding `max_length`."""
    chunks: list[str] = []
    current = ""
    for unit in units:
        if not unit:
            continue
        if len(unit) > max_length:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(unit), max_length):
                chunks.append(unit[i : i + max_length])
            continue
        candidate = unit if not current else f"{current}{sep}{unit}"
        if len(candidate) <= max_length:
            current = candidate
        else:
            chunks.append(current)
            current = unit
    if current:
        chunks.append(current)
    return chunks


def _split_long_line(line: str, max_length: int) -> list[str]:
    """Split a single line longer than `max_length` at sentence then word boundaries."""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", line) if s]
    expanded_units: list[str] = []
    for sentence in sentences:
        if len(sentence) <= max_length:
            expanded_units.append(sentence)
        else:
            expanded_units.extend(w for w in sentence.split(" ") if w)
    return _pack_units(expanded_units, " ", max_length)


def _split_long_block(block: str, max_length: int) -> list[str]:
    """Split a block longer than `max_length` along line boundaries before falling back to sentences."""
    chunks: list[str] = []
    current_lines: list[str] = []
    current_len = 0

    for line in block.split("\n"):
        if len(line) > max_length:
            if current_lines:
                chunks.append("\n".join(current_lines))
                current_lines = []
                current_len = 0
            chunks.extend(_split_long_line(line, max_length))
            continue

        if not current_lines:
            current_lines = [line]
            current_len = len(line)
        elif current_len + 1 + len(line) <= max_length:
            current_lines.append(line)
            current_len += 1 + len(line)
        else:
            chunks.append("\n".join(current_lines))
            current_lines = [line]
            current_len = len(line)

    if current_lines:
        chunks.append("\n".join(current_lines))
    return chunks


def split_telegram_bubbles(text: str, max_length: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split formatted Telegram text into ordered message bubbles per logical block."""
    if max_length < 1:
        raise ValueError("max_length must be positive")
    if not text or not text.strip():
        return []

    blocks = [b.strip() for b in re.split(r"\n\s*\n+", text.strip()) if b.strip()]
    bubbles: list[str] = []
    for block in blocks:
        if len(block) <= max_length:
            bubbles.append(block)
        else:
            bubbles.extend(_split_long_block(block, max_length))
    return bubbles


def check_and_increment_rate_limit(chat_id: str | int) -> tuple[bool, str | None]:
    """Enforce multi-tiered rate limits per chat: 15/min, 60/hr, 200/day.

    Counts are isolated per chat_id in frappe.cache() using time-bucket keys.
    Returns (allowed: bool, warning_message: str | None).
    """
    chat_str = str(chat_id)
    now = time.time()
    m_bucket = int(now // 60)
    h_bucket = int(now // 3600)
    d_bucket = int(now // 86400)

    cache = frappe.cache()
    key_m = f"aios_tg_rate_m:{chat_str}:{m_bucket}"
    key_h = f"aios_tg_rate_h:{chat_str}:{h_bucket}"
    key_d = f"aios_tg_rate_d:{chat_str}:{d_bucket}"

    def _get_count(k: str) -> int:
        val = cache.get_value(k)
        try:
            return int(val) if val is not None else 0
        except (TypeError, ValueError) as exc:
            frappe.log_error(title="AIOS Rate Limit Count Error", message=str(exc))
            return 0

    c_m = _get_count(key_m)
    c_h = _get_count(key_h)
    c_d = _get_count(key_d)

    if c_m >= RATE_LIMIT_MINUTE or c_h >= RATE_LIMIT_HOUR or c_d >= RATE_LIMIT_DAY:
        warn_key = f"aios_tg_rate_warned:{chat_str}"
        already_warned = cache.get_value(warn_key)
        if not already_warned:
            cache.set_value(warn_key, "1", expires_in_sec=60)
            return False, RATE_LIMIT_MSG
        return False, None

    cache.set_value(key_m, str(c_m + 1), expires_in_sec=120)
    cache.set_value(key_h, str(c_h + 1), expires_in_sec=7200)
    cache.set_value(key_d, str(c_d + 1), expires_in_sec=172800)
    return True, None


def clear_rate_limit(chat_id: str | int) -> None:
    """Clear rate limit counters for chat_id (e.g. for testing or reset)."""
    chat_str = str(chat_id)
    now = time.time()
    cache = frappe.cache()
    m_bucket = int(now // 60)
    h_bucket = int(now // 3600)
    d_bucket = int(now // 86400)
    cache.delete_value(f"aios_tg_rate_m:{chat_str}:{m_bucket}")
    cache.delete_value(f"aios_tg_rate_h:{chat_str}:{h_bucket}")
    cache.delete_value(f"aios_tg_rate_d:{chat_str}:{d_bucket}")
    cache.delete_value(f"aios_tg_rate_warned:{chat_str}")
    clear_guest_draft_limit(chat_str, now=now)


def _guest_draft_day_key(chat_id: str | int, now: float | None = None) -> str:
    ts = time.time() if now is None else now
    d_bucket = int(ts // 86400)
    return f"aios_tg_draft_d:{chat_id}:{d_bucket}"


def _read_guest_draft_count(cache, key: str) -> int:
    val = cache.get_value(key)
    try:
        return int(val) if val is not None else 0
    except (TypeError, ValueError) as exc:
        log_exception("AIOS Guest Draft Limit Error", exc=exc)
        return 0


def is_guest_draft_limit_reached(chat_id: str | int, now: float | None = None) -> bool:
    """Return True when guest chat_id has reached GUEST_DRAFT_LIMIT_DAY for today."""
    chat_str = str(chat_id or "").strip()
    if not chat_str:
        return False
    key = _guest_draft_day_key(chat_str, now=now)
    return _read_guest_draft_count(frappe.cache(), key) >= GUEST_DRAFT_LIMIT_DAY


def increment_guest_draft_count(chat_id: str | int, now: float | None = None) -> int:
    """Increment and return today's created order draft count for guest chat_id."""
    chat_str = str(chat_id or "").strip()
    if not chat_str:
        return 0
    cache = frappe.cache()
    key = _guest_draft_day_key(chat_str, now=now)
    next_count = _read_guest_draft_count(cache, key) + 1
    cache.set_value(key, str(next_count), expires_in_sec=172800)
    return next_count


def clear_guest_draft_limit(chat_id: str | int, now: float | None = None) -> None:
    """Clear guest daily order draft counter for chat_id."""
    chat_str = str(chat_id or "").strip()
    if not chat_str:
        return
    frappe.cache().delete_value(_guest_draft_day_key(chat_str, now=now))


class ConnectorConfigError(Exception):
    """Connector is not usable; the message is safe to log, never to send."""


def get_or_create_thread(chat_id, user_info: dict | None = None) -> dict:
    """Return the thread for this chat, creating conversation + thread once.

    Field separation:
    - `thread.owner`: set to linked_user or first recipient in `get_channel_recipients()`.
    - `conversation`: created with effective_user 'Guest' for new unlinked threads.
    """
    external_id = str(chat_id)
    name = frappe.db.get_value(
        THREAD_DOCTYPE,
        {"channel": CHANNEL, "external_thread_id": external_id},
        "name",
    )
    if name:
        return frappe.get_doc(THREAD_DOCTYPE, name).as_dict()

    recipients = get_channel_recipients()
    if not recipients:
        raise ConnectorConfigError(
            "Belum ada penerima notifikasi aktif (AIOS Channel Receiver / AIOS Client Owner)."
        )
    # Satu conversation per thread: `ensure_conversation` tanpa `force_new` akan
    # mengembalikan conversation terakhir user+branch, sehingga dua chat_id
    # berbeda berbagi transkrip. Hanya thread baru yang sampai ke baris ini.
    # Thread baru dimulai sebagai tamu (Guest).
    conversation = str(get_manager(BRANCH).ensure_conversation("Guest", force_new=True))
    info = user_info or {}
    doc = frappe.new_doc(THREAD_DOCTYPE)
    doc.channel = CHANNEL
    doc.external_thread_id = external_id
    doc.conversation = conversation
    doc.linked_user = None
    doc.linked_at = None
    target_owner = doc.linked_user or recipients[0]
    doc.owner = target_owner
    doc.display_name = " ".join(
        part for part in (info.get("first_name"), info.get("last_name")) if part
    ).strip()
    doc.username = info.get("username") or ""
    doc.status = "Open"
    doc.insert(ignore_permissions=True)
    if doc.owner != target_owner:
        frappe.db.set_value(THREAD_DOCTYPE, doc.name, "owner", target_owner, update_modified=False)
        doc.owner = target_owner
    return doc.as_dict()


def _collect_reply(manager, conversation: str, user: str, text: str, worker_key: str | None = None) -> str:
    """Drain the manager stream and keep only the answer text.

    SSE framing is stripped: the connector is a text channel, so trace and
    artifact events are not forwarded. The manager persists both messages and
    records token usage itself, so nothing is written twice here.
    """
    resolved_worker_key = worker_key if worker_key is not None else ("customer-service" if user == "Guest" else None)
    chunks: list[str] = []
    for raw in manager.handle_stream(
        user_message=text,
        worker_key=resolved_worker_key,
        conversation_id=conversation,
        user=user,
    ):
        line = (raw or "").strip()
        if not line.startswith("data:"):
            continue
        try:
            event = json.loads(line[5:].strip())
        except (TypeError, ValueError) as exc:
            log_exception("AIOS Connector Stream Parse", exc=exc, context=line[:120])
            continue
        if event.get("type") == "delta":
            chunks.append(event.get("text") or "")
    return "".join(chunks).strip()


def _last_user_message(conversation: str) -> dict | None:
    rows = frappe.get_all(
        MESSAGE_DOCTYPE,
        filters={"conversation": conversation, "role": "user"},
        fields=["name", "content"],
        order_by="creation desc",
        limit_page_length=1,
    )
    return rows[0] if rows else None


def _ensure_inbound_recorded(conversation: str, text: str, worker_key: str = "manager") -> str | None:
    """Guarantee the inbound text exists in the transcript and return its name.

    `handle_stream` persists the user message itself, so normally this finds it
    and does nothing. If the manager failed before writing (provider down, or a
    caller that does not persist), the channel keeps the message itself —
    otherwise the audit and the flag evidence would point at nothing.
    """
    last = _last_user_message(conversation)
    if last and (last.get("content") or "").strip() == text.strip():
        return last["name"]

    doc = frappe.new_doc(MESSAGE_DOCTYPE)
    doc.conversation = conversation
    doc.role = "user"
    doc.worker_key = worker_key or "manager"
    doc.content = text
    doc.insert(ignore_permissions=True)
    return doc.name


def _transcript(conversation: str) -> list[dict]:
    return frappe.get_all(
        MESSAGE_DOCTYPE,
        filters={"conversation": conversation},
        fields=["role", "content", "creation"],
        order_by="creation asc",
        limit_page_length=0,
    )


def _has_high_injection_hit(hits: list[dict]) -> bool:
    return any(
        hit.get("rule_key") == "prompt_injection" and hit.get("severity") == "high"
        for hit in hits
    )


def _raise_flags(
    thread: dict,
    text: str,
    message_name: str | None,
    hits: list[dict] | None = None,
) -> list[str]:
    """Create flags for deterministic hits; the LLM only explains them."""
    if hits is None:
        hits = rules.evaluate(text, rules.load_config())
    if not hits:
        return []

    transcript = _transcript(thread["conversation"])
    created: list[str] = []
    for hit in hits:
        target_owner = thread["owner"]
        flag = frappe.new_doc(FLAG_DOCTYPE)
        flag.thread = thread["name"]
        flag.conversation = thread["conversation"]
        flag.owner = target_owner
        flag.rule_key = hit["rule_key"]
        flag.severity = hit["severity"]
        flag.status = "Open"
        flag.label = hit["label"]
        flag.excerpt = hit["excerpt"]
        flag.message_ids = message_name or ""
        flag.insert(ignore_permissions=True)
        if flag.owner != target_owner:
            frappe.db.set_value(FLAG_DOCTYPE, flag.name, "owner", target_owner, update_modified=False)
            flag.owner = target_owner
        # Explanation is best-effort and never blocks the flag.
        reason = explain_flag(hit["label"], hit["excerpt"], transcript)
        if reason:
            frappe.db.set_value(FLAG_DOCTYPE, flag.name, "reason_text", reason, update_modified=False)
        created.append(flag.name)
        notify_flag(flag)
    return created


def process_message(update: dict) -> dict:
    """Handle one Telegram `message` update end to end."""
    message = update.get("message") or {}
    text = (message.get("text") or "").strip()
    chat_id = (message.get("chat") or {}).get("id")
    from_user = message.get("from") or {}

    if not text or chat_id is None:
        return {"success": False, "code": "CONNECTOR_IGNORED"}

    allowed, rate_limit_warning = check_and_increment_rate_limit(chat_id)
    if not allowed:
        if rate_limit_warning:
            telegram_client.send_message(chat_id, rate_limit_warning)
        return {"success": False, "code": "CONNECTOR_RATE_LIMITED"}

    recipients = get_channel_recipients()
    if not recipients:
        existing_linked = frappe.db.get_value(
            THREAD_DOCTYPE,
            {"channel": CHANNEL, "external_thread_id": str(chat_id)},
            "linked_user",
        )
        if not existing_linked:
            log_exception(
                "AIOS Connector Config",
                context="Belum ada penerima notifikasi aktif (AIOS Channel Receiver / AIOS Client Owner).",
            )
            telegram_client.send_message(chat_id, NO_OWNER_REPLY)
            return {"success": False, "code": "CONNECTOR_NOT_CONFIGURED"}

    if not check_site_token_quota():
        log_exception("AIOS Connector Quota", context=f"chat={chat_id}")
        telegram_client.send_message(chat_id, QUOTA_REPLY)
        return {"success": False, "code": "CONNECTOR_QUOTA_EXHAUSTED"}

    clean_text = text.strip()

    # 1. Deep link linking handler: /start LINK_<token>
    if clean_text.startswith("/start LINK_"):
        raw_token = clean_text[len("/start LINK_"):].strip()
        from aios_v1.lib.connector.linking import link_thread_to_user, verify_and_consume_token

        success, msg, target_user = verify_and_consume_token(chat_id, raw_token)
        thread = get_or_create_thread(chat_id, from_user)
        if success and target_user:
            new_conv = link_thread_to_user(chat_id, target_user, thread["name"])
            thread["linked_user"] = target_user
            if new_conv:
                thread["conversation"] = new_conv
            reply = (
                f"Akun Telegram Anda berhasil ditautkan ke akun AIOS '{target_user}'. "
                "Sekarang Anda dapat menggunakan layanan karyawan."
            )
        else:
            reply = msg

        _sync_chat_commands(chat_id, bool(thread.get("linked_user")))
        telegram_client.send_message(chat_id, reply)
        return {
            "success": success,
            "thread": thread["name"],
            "conversation": thread["conversation"],
            "action": "link",
            "reply": reply,
        }

    # 2. Greeting /start without token (rotates conversation)
    if clean_text == "/start":
        from aios_v1.lib.connector.guest_state import reset_guest_state
        from aios_v1.lib.connector.linking import rotate_thread_conversation

        thread = get_or_create_thread(chat_id, from_user)
        old_conversation = thread.get("conversation")
        if old_conversation:
            reset_guest_state(chat_id, old_conversation)
        effective_user = _resolve_effective_thread_user(thread, chat_id)
        thread["conversation"] = rotate_thread_conversation(thread["name"], effective_user)
        if effective_user != "Guest":
            reply = f"Halo {effective_user}! Anda terhubung sebagai karyawan. Ada yang bisa dibantu untuk urusan penjualan hari ini?"
        else:
            reply = "Halo! Selamat datang di layanan kami. Ada informasi barang atau katalog produk yang ingin Anda tanyakan?"
        _sync_chat_commands(chat_id, effective_user != "Guest")
        telegram_client.send_message(chat_id, reply)
        return {
            "success": True,
            "thread": thread["name"],
            "conversation": thread["conversation"],
            "action": "start",
            "reply": reply,
        }

    # 3. Clear context command: /clear
    if clean_text == "/clear":
        from aios_v1.lib.connector.guest_state import reset_guest_state
        from aios_v1.lib.connector.linking import rotate_thread_conversation

        thread = get_or_create_thread(chat_id, from_user)
        old_conversation = thread.get("conversation")
        if old_conversation:
            reset_guest_state(chat_id, old_conversation)
        effective_user = _resolve_effective_thread_user(thread, chat_id)
        thread["conversation"] = rotate_thread_conversation(thread["name"], effective_user)
        if effective_user != "Guest":
            reply = (
                f"Riwayat percakapan telah dibersihkan. Halo {effective_user}! "
                "Silakan mulai percakapan baru sebagai karyawan."
            )
        else:
            reply = (
                "Riwayat percakapan telah dibersihkan. Halo! Selamat datang di layanan kami. "
                "Ada informasi barang atau katalog produk yang ingin Anda tanyakan?"
            )
        _sync_chat_commands(chat_id, effective_user != "Guest")
        telegram_client.send_message(chat_id, reply)
        return {
            "success": True,
            "thread": thread["name"],
            "conversation": thread["conversation"],
            "action": "clear",
            "reply": reply,
        }

    # 4. Unlink command: /unlink
    if clean_text == "/unlink":
        from aios_v1.lib.connector.linking import unlink_thread

        thread = get_or_create_thread(chat_id, from_user)
        if thread.get("linked_user"):
            unlink_thread(chat_id)
            thread["linked_user"] = None
            thread["conversation"] = str(
                frappe.db.get_value(THREAD_DOCTYPE, thread["name"], "conversation")
                or thread["conversation"]
            )
            reply = "Tautan akun Telegram telah diputuskan. Anda kini dilayani sebagai tamu."
        else:
            reply = "Chat Telegram ini belum tertaut ke akun karyawan mana pun."

        _sync_chat_commands(chat_id, False)
        telegram_client.send_message(chat_id, reply)
        return {
            "success": True,
            "thread": thread["name"],
            "conversation": thread["conversation"],
            "action": "unlink",
            "reply": reply,
        }

    # 4. Standard message processing
    thread = get_or_create_thread(chat_id, from_user)
    effective_user = _resolve_effective_thread_user(thread, chat_id)
    conversation = thread["conversation"]

    previous_user = frappe.session.user
    previous_channel = getattr(frappe.local, "aios_channel", None)
    previous_thread = getattr(frappe.local, "aios_channel_thread", None)
    previous_hold = getattr(frappe.local, "aios_hold_draft_creation", None)
    frappe.set_user(effective_user)
    frappe.local.aios_channel = CHANNEL
    frappe.local.aios_channel_thread = thread
    try:
        pre_hits = rules.evaluate(text, rules.load_config())
        frappe.local.aios_hold_draft_creation = _has_high_injection_hit(pre_hits)

        telegram_client.send_chat_action(chat_id, "typing")

        target_worker_key = "customer-service" if effective_user == "Guest" else None
        recorded_worker_key = target_worker_key or "manager"

        try:
            if effective_user == "Guest":
                from aios_v1.lib.connector.guest_order_flow import handle_guest_message

                reply = handle_guest_message(
                    chat_id=chat_id,
                    conversation_id=conversation,
                    user_message=text,
                    channel_thread=thread,
                )
            else:
                reply = _collect_reply(
                    get_manager(BRANCH),
                    conversation,
                    effective_user,
                    text,
                )
        except Exception as exc:
            log_exception("AIOS Connector Reply", exc=exc, context=f"thread={thread['name']}")
            reply = ""

        if not reply:
            reply = BUSY_REPLY
            doc = frappe.new_doc(MESSAGE_DOCTYPE)
            doc.conversation = conversation
            doc.role = "manager"
            doc.worker_key = recorded_worker_key
            doc.content = reply
            doc.insert(ignore_permissions=True)
            frappe.db.commit()

        if effective_user == "Guest":
            reply = sanitize_guest_telegram_reply(reply)
        plain_reply = format_telegram_plain_text(reply)
        for bubble in split_telegram_bubbles(plain_reply):
            telegram_client.send_message(chat_id, bubble)

        message_name = _ensure_inbound_recorded(conversation, text, worker_key=recorded_worker_key)
        flags = _raise_flags(thread, text, message_name, hits=pre_hits)

        frappe.db.set_value(
            THREAD_DOCTYPE,
            thread["name"],
            {"last_inbound_at": now_datetime(), "last_outbound_at": now_datetime()},
            update_modified=False,
        )
        frappe.db.commit()

        return {
            "success": True,
            "thread": thread["name"],
            "conversation": conversation,
            "flags": flags,
        }
    finally:
        frappe.set_user(previous_user)
        if previous_channel is None:
            if hasattr(frappe.local, "aios_channel"):
                delattr(frappe.local, "aios_channel")
        else:
            frappe.local.aios_channel = previous_channel
        if previous_thread is None:
            if hasattr(frappe.local, "aios_channel_thread"):
                delattr(frappe.local, "aios_channel_thread")
        else:
            frappe.local.aios_channel_thread = previous_thread
        if previous_hold is None:
            if hasattr(frappe.local, "aios_hold_draft_creation"):
                delattr(frappe.local, "aios_hold_draft_creation")
        else:
            frappe.local.aios_hold_draft_creation = previous_hold


def process_update(update: dict) -> dict:
    """Route one update. Callback queries are intentionally ignored in v1."""
    if update.get("callback_query"):
        # Inline-keyboard checkout is out of scope for v1 (docs/02 §2.4).
        log_exception("AIOS Connector Callback Ignored", context=str(update.get("update_id")))
        return {"success": False, "code": "CONNECTOR_CALLBACK_IGNORED"}
    if update.get("message"):
        return process_message(update)
    return {"success": False, "code": "CONNECTOR_IGNORED"}


def health() -> dict:
    """Cheap read-only status for the poller and for tests."""
    try:
        config = telegram_client.get_config()
    except Exception as exc:
        log_exception("AIOS Connector Health", exc=exc)
        return safe_error("Konfigurasi kanal tidak terbaca.", "CONNECTOR_UNHEALTHY")
    return {
        "success": True,
        "channel": CHANNEL,
        "branch": BRANCH,
        "is_active": config["is_active"],
        "has_token": bool(config["bot_token"]),
        "offset": frappe.db.get_single_value(SETTING_DOCTYPE, "poll_offset") or 0,
    }


def audit_snapshot(thread_name: str) -> dict:
    """Deterministic audit numbers for one thread (read-only)."""
    thread = frappe.get_doc(THREAD_DOCTYPE, thread_name)
    return audit.summarize(thread.conversation)
