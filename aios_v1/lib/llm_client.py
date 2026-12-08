import json
import time
from copy import deepcopy
from urllib.parse import urlparse

import frappe
import requests

from aios_v1.lib.error_utils import log_exception, sanitize_text

_THINK_TAG_PAIRS = (("<thought>", "</thought>"), ("<think>", "</think>"))
_MAX_OPEN_THINK_TAG_LEN = max(len(open_tag) for open_tag, _ in _THINK_TAG_PAIRS)


class _ThinkingStreamSplitter:
    """State machine pemisah tag <thought>/<think> lintas chunk streaming tanpa hardcode model."""

    def __init__(self) -> None:
        self._buf = ""
        self._active_close: str | None = None

    @property
    def in_thinking(self) -> bool:
        return self._active_close is not None

    def feed(self, chunk: str) -> tuple[str, str]:
        if not chunk:
            return ("", "")
        self._buf += chunk
        vis_parts: list[str] = []
        think_parts: list[str] = []

        while self._buf:
            lowered = self._buf.lower()
            if self._active_close is None:
                best_idx = -1
                best_pair: tuple[str, str] | None = None
                for open_tag, close_tag in _THINK_TAG_PAIRS:
                    idx = lowered.find(open_tag)
                    if idx != -1 and (best_idx == -1 or idx < best_idx):
                        best_idx = idx
                        best_pair = (open_tag, close_tag)
                if best_pair is not None:
                    if best_idx > 0:
                        vis_parts.append(self._buf[:best_idx])
                    self._buf = self._buf[best_idx + len(best_pair[0]) :]
                    self._active_close = best_pair[1]
                    continue

                last_lt = self._buf.rfind("<")
                if last_lt != -1 and (len(self._buf) - last_lt) < _MAX_OPEN_THINK_TAG_LEN:
                    tail = lowered[last_lt:]
                    if any(open_tag.startswith(tail) for open_tag, _ in _THINK_TAG_PAIRS):
                        if last_lt > 0:
                            vis_parts.append(self._buf[:last_lt])
                        self._buf = self._buf[last_lt:]
                        break
                vis_parts.append(self._buf)
                self._buf = ""
                break

            close_tag = self._active_close
            close_idx = lowered.find(close_tag)
            if close_idx != -1:
                if close_idx > 0:
                    think_parts.append(self._buf[:close_idx])
                self._buf = self._buf[close_idx + len(close_tag) :]
                self._active_close = None
                continue

            last_lt = self._buf.rfind("<")
            if last_lt != -1 and (len(self._buf) - last_lt) < len(close_tag):
                tail = lowered[last_lt:]
                if close_tag.startswith(tail):
                    if last_lt > 0:
                        think_parts.append(self._buf[:last_lt])
                    self._buf = self._buf[last_lt:]
                    break
            think_parts.append(self._buf)
            self._buf = ""
            break

        return ("".join(vis_parts), "".join(think_parts))

    def flush(self) -> tuple[str, str]:
        if not self._buf:
            return ("", "")
        rem = self._buf
        self._buf = ""
        if self._active_close is not None:
            return ("", rem)
        return (rem, "")


def strip_thinking_blocks(text: str) -> tuple[str, str]:
    """Pisahkan blok <thought>/<think> dari teks lengkap; kembalikan (visible_text, thinking_text)."""
    if not text:
        return ("", "")
    splitter = _ThinkingStreamSplitter()
    vis_a, think_a = splitter.feed(text)
    vis_b, think_b = splitter.flush()
    visible = vis_a + vis_b
    thinking = think_a + think_b
    if thinking:
        visible = visible.strip()
    return (visible, thinking)


def get_llm_config():
    setting = frappe.get_single("AIOS Setting")
    meta = frappe.get_meta("AIOS Setting")
    base_url = (setting.base_url or "").strip()
    api_key = (setting.get_password("api_key", raise_exception=False) or "").strip()
    model = (setting.model_name or "").strip()

    if setting.temperature is not None:
        temperature = float(setting.temperature)
    else:
        temperature = float(meta.get_field("temperature").default)

    meta_max_tokens = int(meta.get_field("default_max_tokens").default)
    raw_max_tokens = setting.get("default_max_tokens")
    if raw_max_tokens:
        try:
            default_max_tokens = int(raw_max_tokens)
        except (TypeError, ValueError) as exc:
            log_exception("AIOS LLM Setting Max Tokens", exc=exc)
            default_max_tokens = meta_max_tokens
    else:
        default_max_tokens = meta_max_tokens

    if not api_key:
        frappe.throw("API Key belum diisi di AIOS Setting pada Frappe Desk.")
    if not base_url:
        frappe.throw("Base URL belum diisi di AIOS Setting pada Frappe Desk.")
    if not model:
        frappe.throw("Model Name belum diisi di AIOS Setting pada Frappe Desk.")

    return {
        "base_url": base_url.rstrip("/"),
        "api_key": api_key,
        "model": model,
        "temperature": temperature,
        "default_max_tokens": default_max_tokens,
        "timeout": 90.0,
    }


def _merge_extra_content(target: dict, incoming: dict) -> None:
    """Gabungkan dict extra_content secara rekursif tanpa menimpa nilai non-kosong dengan kosong."""
    for key, value in incoming.items():
        if isinstance(value, dict):
            existing = target.get(key)
            if isinstance(existing, dict):
                _merge_extra_content(existing, value)
            else:
                target[key] = deepcopy(value)
        elif value not in (None, "") or key not in target:
            target[key] = value


def chat_stream(messages, max_tokens=None, temperature=None, timeout=None, usage=None, tools=None, tool_calls=None):
    """Stream content delta and aggregate fragmented tool calls into `tool_calls`."""
    cfg = get_llm_config()
    meta = frappe.get_meta("AIOS Setting")
    meta_default_tokens = int(meta.get_field("default_max_tokens").default)
    token_limit = (
        max_tokens
        if max_tokens is not None
        else (cfg.get("default_max_tokens") or meta_default_tokens)
    )
    if usage is not None:
        usage["provider"] = urlparse(cfg["base_url"]).netloc or ""
        usage["model"] = cfg["model"]
    req_timeout = timeout if timeout is not None else cfg["timeout"]
    url = f"{cfg['base_url']}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['api_key']}"
    }
    payload = {
        "model": cfg["model"],
        "messages": messages,
        "max_tokens": token_limit,
        "temperature": temperature if temperature is not None else cfg["temperature"],
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        payload["tools"] = tools

    max_attempts = 2
    emit_thinking_events = bool(usage.pop("_emit_thinking_events", False)) if isinstance(usage, dict) else False

    for attempt in range(1, max_attempts + 1):
        collected_calls = {}
        call_id_to_index = {}
        reasoning_parts = []
        gateway_reasoning_parts = []
        splitter = _ThinkingStreamSplitter()
        stream_error = False
        finish_reason = ""
        try:
            res = requests.post(url, headers=headers, json=payload, stream=True, timeout=req_timeout)
            if not res.ok:
                raise Exception(f"HTTP {res.status_code}: {res.text[:200]}")

            res.encoding = "utf-8"

            for line in res.iter_lines(decode_unicode=True):
                if not line:
                    continue
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                except Exception as exc:
                    log_exception("AIOS LLM Stream Chunk", exc=exc)
                    continue
                if usage is not None and chunk.get("usage"):
                    usage.update(chunk["usage"])
                choices = chunk.get("choices") or []
                if not choices:
                    if chunk.get("error"):
                        stream_error = True
                        log_exception(
                            "AIOS LLM Stream Error Chunk",
                            context=sanitize_text(json.dumps(chunk["error"], ensure_ascii=False)[:300]),
                        )
                    continue
                if choices[0].get("finish_reason"):
                    finish_reason = choices[0]["finish_reason"]
                delta_obj = choices[0].get("delta") or {}
                reasoning_delta = delta_obj.get("reasoning_content")
                if isinstance(reasoning_delta, str) and reasoning_delta:
                    reasoning_parts.append(reasoning_delta)
                    if emit_thinking_events:
                        yield ("thinking", reasoning_delta)
                gateway_reasoning = delta_obj.get("reasoning")
                if isinstance(gateway_reasoning, str) and gateway_reasoning:
                    gateway_reasoning_parts.append(gateway_reasoning)
                    if emit_thinking_events and not (
                        isinstance(reasoning_delta, str) and reasoning_delta == gateway_reasoning
                    ):
                        yield ("thinking", gateway_reasoning)
                raw_content = delta_obj.get("content") or ""
                if raw_content:
                    vis_delta, think_delta = splitter.feed(raw_content)
                    if think_delta and emit_thinking_events:
                        yield ("thinking", think_delta)
                    if vis_delta:
                        yield ("delta", vis_delta) if emit_thinking_events else vis_delta
                for fragment in delta_obj.get("tool_calls") or []:
                    raw_index = fragment.get("index")
                    frag_id = fragment.get("id")
                    if raw_index is not None:
                        index = raw_index
                    elif frag_id and frag_id in call_id_to_index:
                        index = call_id_to_index[frag_id]
                    elif frag_id:
                        index = (max(collected_calls) + 1) if collected_calls else 0
                    else:
                        index = max(collected_calls) if collected_calls else 0
                    call = collected_calls.setdefault(
                        index,
                        {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                    )
                    if frag_id and not call["id"]:
                        call["id"] = frag_id
                    if call["id"]:
                        call_id_to_index[call["id"]] = index
                    function = fragment.get("function") or {}
                    if function.get("name") and not call["function"]["name"]:
                        call["function"]["name"] = function["name"]
                    if function.get("arguments"):
                        call["function"]["arguments"] += function["arguments"]
                    extra_content = fragment.get("extra_content")
                    if isinstance(extra_content, dict) and extra_content:
                        existing_extra = call.get("extra_content")
                        if isinstance(existing_extra, dict):
                            _merge_extra_content(existing_extra, extra_content)
                        else:
                            call["extra_content"] = deepcopy(extra_content)

            unclosed_thinking = splitter.in_thinking
            tail_vis, tail_think = splitter.flush()
            if tail_think and emit_thinking_events:
                yield ("thinking", tail_think)
            if tail_vis:
                yield ("delta", tail_vis) if emit_thinking_events else tail_vis

            if unclosed_thinking:
                log_exception(
                    "AIOS LLM Stream Incomplete Thinking",
                    context=f"model={cfg['model']}; finish_reason={finish_reason or '<none>'}",
                )
                if usage is not None:
                    usage["unclosed_thinking"] = True
            if stream_error and usage is not None:
                usage["stream_error"] = True
            if finish_reason and finish_reason not in ("stop", "tool_calls", "length"):
                log_exception(
                    "AIOS LLM Abnormal Finish Reason",
                    context=f"model={cfg['model']}; finish_reason={finish_reason}",
                )
            if finish_reason and usage is not None:
                usage["finish_reason"] = finish_reason
            if reasoning_parts and usage is not None:
                usage["reasoning_content"] = "".join(reasoning_parts)
            if gateway_reasoning_parts and usage is not None:
                usage["reasoning"] = "".join(gateway_reasoning_parts)
            if tool_calls is not None:
                tool_calls.extend(collected_calls[index] for index in sorted(collected_calls))

            return

        except Exception as exc:
            log_exception("AIOS LLM Request", exc=exc)
            if attempt < max_attempts:
                time.sleep(1)
                continue

    if usage is not None:
        usage["failed"] = True
    err_msg = "Mohon maaf, server AI memerlukan waktu lebih lama dari biasanya. Silakan coba ajukan pertanyaan kembali."
    yield ("delta", err_msg) if emit_thinking_events else err_msg


def _accumulate_completion_usage(usage: dict | None, chunk_usage: dict | None) -> None:
    """Akumulasikan metrik token lintas percobaan chat_completion tanpa menimpa attempt awal."""
    if usage is None or not isinstance(chunk_usage, dict):
        return
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if chunk_usage.get(key) is not None:
            usage[key] = int(usage.get(key) or 0) + int(chunk_usage[key] or 0)
    for key, val in chunk_usage.items():
        if key not in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage[key] = val


def _post_completion(url: str, headers: dict, payload: dict, req_timeout: float) -> dict | None:
    """Eksekusi satu panggilan non-streaming dengan retry 1x untuk error HTTP/jaringan."""
    max_attempts = 2
    for attempt in range(1, max_attempts + 1):
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=req_timeout)
            if not res.ok:
                raise Exception(f"HTTP {res.status_code}: {res.text[:200]}")
            return res.json()
        except Exception as exc:
            log_exception("AIOS LLM Completion Request", exc=exc)
            if attempt < max_attempts:
                time.sleep(1)
                continue
    return None


def chat_completion(
    messages,
    max_tokens=None,
    temperature=None,
    timeout=None,
    response_format: dict | None = None,
    usage: dict | None = None,
) -> str:
    """One-shot non-streaming completion untuk tugas internal seperti compaction/summarization/ekstraksi."""
    cfg = get_llm_config()
    meta = frappe.get_meta("AIOS Setting")
    meta_default_tokens = int(meta.get_field("default_max_tokens").default)
    default_tokens = int(cfg.get("default_max_tokens") or meta_default_tokens)
    token_limit = max_tokens if max_tokens is not None else default_tokens
    if usage is not None:
        usage["provider"] = urlparse(cfg["base_url"]).netloc or ""
        usage["model"] = cfg["model"]
    req_timeout = timeout if timeout is not None else cfg["timeout"]
    url = f"{cfg['base_url']}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['api_key']}",
    }
    base_payload = {
        "model": cfg["model"],
        "messages": messages,
        "max_tokens": token_limit,
        "temperature": temperature if temperature is not None else cfg["temperature"],
        "stream": False,
    }
    if isinstance(response_format, dict) and response_format:
        base_payload["response_format"] = response_format

    for pass_idx in range(2):
        payload = dict(base_payload)
        payload["max_tokens"] = token_limit if pass_idx == 0 else default_tokens
        data = _post_completion(url, headers, payload, req_timeout)
        if data is None:
            if usage is not None:
                usage["failed"] = True
            return ""
        _accumulate_completion_usage(usage, data.get("usage"))
        choices = data.get("choices") or []
        if not choices:
            return ""
        choice = choices[0]
        finish_reason = choice.get("finish_reason") or ""
        msg = choice.get("message") or {}
        clean_content, _ = strip_thinking_blocks(msg.get("content") or "")
        should_escalate = (
            pass_idx == 0
            and token_limit < default_tokens
            and (finish_reason == "length" or not clean_content.strip())
        )
        if should_escalate:
            continue
        return clean_content
    return ""
