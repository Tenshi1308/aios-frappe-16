import unittest
from unittest.mock import MagicMock, patch

from aios_v1.lib.llm_client import chat_completion, chat_stream, get_llm_config


class TestLLMClient(unittest.TestCase):

    @unittest.skip("target #7: mengharap fallback hardcoded yang dihapus di 5016ad9")
    @patch('aios_v1.lib.llm_client.frappe.get_single')
    def test_get_llm_config_fallback(self, mock_get_single):
        # Test fallback when DB setting throws exception
        mock_get_single.side_effect = Exception("DB not ready")
        config = get_llm_config()
        self.assertEqual(config["api_key"], "ollama")
        self.assertEqual(config["model"], "llama3")

    @unittest.skip("target #7: mock SSE mengeluarkan bytes; runtime nyata decode_unicode=True -> str")
    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_success(self, mock_get_config, mock_post):
        # Mock LLM config
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        # Mock requests.post response
        mock_response = MagicMock()
        mock_response.ok = True

        # Simulate Server-Sent Events (SSE) stream
        def iter_lines(decode_unicode=True):
            yield b'data: {"choices": [{"delta": {"content": "Halo"}}]}'
            yield b'data: {"choices": [{"delta": {"content": " Dunia!"}}]}'
            yield b'data: [DONE]'

        mock_response.iter_lines = iter_lines
        mock_post.return_value = mock_response

        messages = [{"role": "user", "content": "Tes 123"}]

        # Collect the streamed outputs
        result = "".join(list(chat_stream(messages)))

        self.assertEqual(result, "Halo Dunia!")

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_captures_usage(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "https://mock-api.com/v1",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        mock_response = MagicMock()
        mock_response.ok = True

        def iter_lines(decode_unicode=True):
            yield 'data: {"choices": [{"delta": {"content": "Halo"}}]}'
            yield 'data: {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}}'
            yield 'data: [DONE]'

        mock_response.iter_lines = iter_lines
        mock_post.return_value = mock_response

        usage = {}
        result = "".join(list(chat_stream([{"role": "user", "content": "Tes"}], usage=usage)))

        self.assertEqual(result, "Halo")
        self.assertEqual(usage["prompt_tokens"], 7)
        self.assertEqual(usage["completion_tokens"], 3)
        self.assertEqual(usage["total_tokens"], 10)
        self.assertEqual(usage["provider"], "mock-api.com")
        self.assertEqual(usage["model"], "mock-model")
        self.assertEqual(
            mock_post.call_args.kwargs["json"]["stream_options"],
            {"include_usage": True},
        )

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    @patch('aios_v1.lib.llm_client.frappe.log_error')
    def test_chat_stream_logs_bad_chunk(self, mock_log_error, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        mock_response = MagicMock()
        mock_response.ok = True

        def iter_lines(decode_unicode=True):
            yield 'data: bukan-json'
            yield 'data: {"choices": [{"delta": {"content": "ok"}}]}'
            yield 'data: [DONE]'

        mock_response.iter_lines = iter_lines
        mock_post.return_value = mock_response

        result = "".join(list(chat_stream([{"role": "user", "content": "Tes"}])))

        self.assertEqual(result, "ok")
        mock_log_error.assert_called()

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_captures_finish_reason_length(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        mock_response = MagicMock()
        mock_response.ok = True

        def iter_lines(decode_unicode=True):
            yield 'data: {"choices": [{"delta": {"content": "jawaban terpotong"}}]}'
            yield 'data: {"choices": [{"delta": {}, "finish_reason": "length"}]}'
            yield 'data: [DONE]'

        mock_response.iter_lines = iter_lines
        mock_post.return_value = mock_response

        usage = {}
        result = "".join(list(chat_stream([{"role": "user", "content": "Tes"}], usage=usage)))

        self.assertEqual(result, "jawaban terpotong")
        self.assertEqual(usage["finish_reason"], "length")

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_captures_finish_reason_stop(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        mock_response = MagicMock()
        mock_response.ok = True

        def iter_lines(decode_unicode=True):
            yield 'data: {"choices": [{"delta": {"content": "jawaban lengkap"}}]}'
            yield 'data: {"choices": [{"delta": {}, "finish_reason": "stop"}]}'
            yield 'data: [DONE]'

        mock_response.iter_lines = iter_lines
        mock_post.return_value = mock_response

        usage = {}
        result = "".join(list(chat_stream([{"role": "user", "content": "Tes"}], usage=usage)))

        self.assertEqual(result, "jawaban lengkap")
        self.assertEqual(usage["finish_reason"], "stop")

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_without_finish_reason_keeps_usage_shape(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        mock_response = MagicMock()
        mock_response.ok = True

        def iter_lines(decode_unicode=True):
            yield 'data: {"choices": [{"delta": {"content": "Halo"}}]}'
            yield 'data: {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}}'
            yield 'data: [DONE]'

        mock_response.iter_lines = iter_lines
        mock_post.return_value = mock_response

        usage = {}
        result = "".join(list(chat_stream([{"role": "user", "content": "Tes"}], usage=usage)))

        self.assertEqual(result, "Halo")
        self.assertEqual(usage["prompt_tokens"], 7)
        self.assertNotIn("finish_reason", usage)

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    @patch('aios_v1.lib.llm_client.frappe.log_error')
    def test_chat_stream_failure(self, mock_log_error, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "timeout": 10
        }

        # Simulate network or API error
        mock_post.side_effect = Exception("Connection Timeout")

        messages = [{"role": "user", "content": "Tes 123"}]
        usage = {}
        result = list(chat_stream(messages, usage=usage))

        # Pesan aman ke pengguna; detail error hanya di Error Log.
        self.assertEqual(len(result), 1)
        self.assertIn("Mohon maaf", result[0])
        self.assertNotIn("Connection Timeout", result[0])
        self.assertTrue(usage.get("failed"))
        mock_log_error.assert_called()

    @patch('aios_v1.lib.llm_client.frappe.get_meta')
    @patch('aios_v1.lib.llm_client.frappe.get_single')
    def test_get_llm_config_reads_defaults_from_frappe_meta(self, mock_get_single, mock_get_meta):
        mock_doc = MagicMock()
        mock_doc.base_url = "https://mock.com"
        mock_doc.get_password.return_value = "secret"
        mock_doc.model_name = "test-model"
        mock_doc.temperature = 0.5
        mock_doc.default_max_tokens = 4096
        mock_doc.get.side_effect = lambda field, default=None: getattr(mock_doc, field, default)
        mock_get_single.return_value = mock_doc

        mock_meta = MagicMock()
        temp_field = MagicMock()
        temp_field.default = "0.2"
        tokens_field = MagicMock()
        tokens_field.default = "8192"
        mock_meta.get_field.side_effect = lambda field: temp_field if field == "temperature" else tokens_field
        mock_get_meta.return_value = mock_meta

        # Nilai eksplisit dari dokumen setting
        cfg = get_llm_config()
        self.assertEqual(cfg["temperature"], 0.5)
        self.assertEqual(cfg["default_max_tokens"], 4096)

        # Fallback saat field bernilai None/kosong -> membaca dari Frappe meta
        mock_doc.temperature = None
        mock_doc.default_max_tokens = None
        cfg_fallback = get_llm_config()
        self.assertEqual(cfg_fallback["temperature"], 0.2)
        self.assertEqual(cfg_fallback["default_max_tokens"], 8192)

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_uses_default_max_tokens_when_unspecified(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = ['data: {"choices": [{"delta": {"content": "ok"}}]}', 'data: [DONE]']
        mock_post.return_value = mock_response

        # Tanpa max_tokens spesifik -> menggunakan default_max_tokens dari config (8192)
        list(chat_stream([{"role": "user", "content": "Halo"}]))
        sent_payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["max_tokens"], 8192)

    @patch('aios_v1.lib.llm_client.requests.post')
    @patch('aios_v1.lib.llm_client.get_llm_config')
    def test_chat_stream_respects_explicit_max_tokens(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "http://mock-api.com",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.5,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = ['data: {"choices": [{"delta": {"content": "ok"}}]}', 'data: [DONE]']
        mock_post.return_value = mock_response

        # Dengan max_tokens eksplisit (misal dari bot Telegram: 1500)
        list(chat_stream([{"role": "user", "content": "Halo"}], max_tokens=1500))
        sent_payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["max_tokens"], 1500)

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_preserves_extra_content_thought_signature(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "api_key": "mock_key",
            "model": "gemini-3.5-flash-lite",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"role":"assistant","tool_calls":[{"id":"call_1","type":"function","function":{"name":"erpnext_doc_list","arguments":"{\\"doctype\\":\\"Item\\"}"},"extra_content":{"google":{"thought_signature":"sig_abc_123"}}}]}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        output_calls = []
        list(chat_stream([{"role": "user", "content": "Katalog"}], tool_calls=output_calls))
        self.assertEqual(len(output_calls), 1)
        self.assertEqual(
            output_calls[0].get("extra_content"),
            {"google": {"thought_signature": "sig_abc_123"}},
        )

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_omits_extra_content_when_absent(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "https://mock-api.com/v1",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_std","type":"function","function":{"name":"erpnext_doc_list","arguments":"{\\"doctype\\":\\"Item\\"}"}}]}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        output_calls = []
        list(chat_stream([{"role": "user", "content": "Katalog"}], tool_calls=output_calls))
        self.assertEqual(len(output_calls), 1)
        self.assertNotIn("extra_content", output_calls[0])

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_separates_parallel_tool_calls_without_index_and_keeps_first_signature(
        self, mock_get_config, mock_post
    ):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "api_key": "mock_key",
            "model": "gemini-3.5-flash-lite",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"role":"assistant","tool_calls":[{"id":"call_a","type":"function","function":{"name":"get_weather","arguments":"{\\"city\\":\\"Jakarta\\"}"},"extra_content":{"google":{"thought_signature":"sig_par_1"}}}]}}]}',
                'data: {"choices":[{"delta":{"role":"assistant","tool_calls":[{"id":"call_b","type":"function","function":{"name":"get_time","arguments":"{\\"city\\":\\"Jakarta\\"}"}}]}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        output_calls = []
        list(chat_stream([{"role": "user", "content": "Cuaca dan jam"}], tool_calls=output_calls))
        self.assertEqual(len(output_calls), 2)
        self.assertEqual(output_calls[0]["id"], "call_a")
        self.assertEqual(output_calls[0]["function"]["name"], "get_weather")
        self.assertEqual(output_calls[0]["function"]["arguments"], '{"city":"Jakarta"}')
        self.assertEqual(
            output_calls[0].get("extra_content"),
            {"google": {"thought_signature": "sig_par_1"}},
        )
        self.assertEqual(output_calls[1]["id"], "call_b")
        self.assertEqual(output_calls[1]["function"]["name"], "get_time")
        self.assertEqual(output_calls[1]["function"]["arguments"], '{"city":"Jakarta"}')
        self.assertNotIn("extra_content", output_calls[1])

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_handles_continuation_fragments_without_index_or_id(
        self, mock_get_config, mock_post
    ):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "api_key": "mock_key",
            "model": "gemini-3.5-flash-lite",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"tool_calls":[{"id":"call_c","type":"function","function":{"name":"erpnext_doc_list","arguments":"{\\"doctype\\":"},"extra_content":{"google":{"thought_signature":"sig_c"}}}]}}]}',
                'data: {"choices":[{"delta":{"tool_calls":[{"function":{"arguments":"\\"Item\\"}"}}]}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        output_calls = []
        list(chat_stream([{"role": "user", "content": "Katalog"}], tool_calls=output_calls))
        self.assertEqual(len(output_calls), 1)
        self.assertEqual(output_calls[0]["function"]["arguments"], '{"doctype":"Item"}')
        self.assertEqual(
            output_calls[0].get("extra_content"),
            {"google": {"thought_signature": "sig_c"}},
        )

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_captures_reasoning_content_without_yielding_to_user_text(
        self, mock_get_config, mock_post
    ):
        mock_get_config.return_value = {
            "base_url": "https://api.minimax.io/v1",
            "api_key": "mock_key",
            "model": "MiniMax-M3.1-Flash",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"reasoning_content":"Langkah 1. "}}]}',
                'data: {"choices":[{"delta":{"reasoning_content":"Panggil tool."}}]}',
                'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_r1","type":"function","function":{"name":"erpnext_doc_list","arguments":"{}"}}]}}]}',
                'data: {"choices":[{"delta":{"content":"Sebentar ya."}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        usage = {}
        calls = []
        yielded = "".join(
            list(chat_stream([{"role": "user", "content": "Cek"}], usage=usage, tool_calls=calls))
        )
        self.assertEqual(yielded, "Sebentar ya.")
        self.assertEqual(usage.get("reasoning_content"), "Langkah 1. Panggil tool.")

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_omits_reasoning_content_when_absent(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "https://mock-api.com/v1",
            "api_key": "mock_key",
            "model": "mock-model",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"content":"Halo"}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        usage = {}
        yielded = "".join(list(chat_stream([{"role": "user", "content": "Halo"}], usage=usage)))
        self.assertEqual(yielded, "Halo")
        self.assertNotIn("reasoning_content", usage)

    @patch("aios_v1.lib.llm_client.time.sleep")
    @patch("aios_v1.lib.llm_client.log_exception")
    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_resets_reasoning_content_between_retry_attempts(
        self, mock_get_config, mock_post, _mock_log, _mock_sleep
    ):
        mock_get_config.return_value = {
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "mock_key",
            "model": "deepseek-chat",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        resp1 = MagicMock()
        resp1.ok = True

        def iter_fail(decode_unicode=True):
            yield 'data: {"choices":[{"delta":{"reasoning_content":"gagal_awal"}}]}'
            raise Exception("stream putus")

        resp1.iter_lines = iter_fail

        resp2 = MagicMock()
        resp2.ok = True
        resp2.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"reasoning_content":"bersih_attempt_2"}}]}',
                'data: {"choices":[{"delta":{"content":"OK"}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.side_effect = [resp1, resp2]

        usage = {}
        yielded = "".join(list(chat_stream([{"role": "user", "content": "Tes"}], usage=usage)))
        self.assertEqual(yielded, "OK")
        self.assertEqual(usage.get("reasoning_content"), "bersih_attempt_2")

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_completion_forwards_response_format_and_captures_usage(self, mock_get_config, mock_post):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": "mock_key",
            "model": "gemini-3.5-flash-lite",
            "temperature": 0.2,
            "default_max_tokens": 4096,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.json.return_value = {
            "choices": [{"message": {"content": '{"intent": "order"}'}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 5, "total_tokens": 16},
        }
        mock_post.return_value = mock_response

        rf = {"type": "json_schema", "json_schema": {"name": "guest_turn", "strict": True, "schema": {"type": "object"}}}
        usage = {}
        result = chat_completion(
            [{"role": "user", "content": "Halo"}],
            temperature=0.0,
            response_format=rf,
            usage=usage,
        )

        self.assertEqual(result, '{"intent": "order"}')
        self.assertEqual(mock_post.call_args.kwargs["json"]["response_format"], rf)
        self.assertEqual(usage["provider"], "generativelanguage.googleapis.com")
        self.assertEqual(usage["model"], "gemini-3.5-flash-lite")
        self.assertEqual(usage["prompt_tokens"], 11)
        self.assertEqual(usage["completion_tokens"], 5)
        self.assertEqual(usage["total_tokens"], 16)
        self.assertFalse(usage.get("failed"))

    @patch("aios_v1.lib.llm_client.time.sleep")
    @patch("aios_v1.lib.llm_client.log_exception")
    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_completion_marks_usage_failed_on_http_error(
        self, mock_get_config, mock_post, _mock_log, _mock_sleep
    ):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": "mock_key",
            "model": "gemini-3.5-flash-lite",
            "temperature": 0.2,
            "default_max_tokens": 4096,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = False
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        mock_post.return_value = mock_response

        usage = {}
        result = chat_completion([{"role": "user", "content": "Halo"}], usage=usage)

        self.assertEqual(result, "")
        self.assertTrue(usage.get("failed"))
        self.assertEqual(usage.get("provider"), "generativelanguage.googleapis.com")
        self.assertEqual(usage.get("model"), "gemini-3.5-flash-lite")

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_strips_split_thought_and_think_tags_and_routes_to_thinking_events(
        self, mock_get_config, mock_post
    ):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": "mock_key",
            "model": "gemma-4-31b-it",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"content":"<tho"}}]}',
                'data: {"choices":[{"delta":{"content":"ught>analisis rahasia"}}]}',
                'data: {"choices":[{"delta":{"content":"</tho"}}]}',
                'data: {"choices":[{"delta":{"content":"ught>Jawaban A "}}]}',
                'data: {"choices":[{"delta":{"content":"<think>langkah 2</think>Jawaban B"}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        usage = {"_emit_thinking_events": True}
        events = list(chat_stream([{"role": "user", "content": "Halo"}], usage=usage))
        thinking_text = "".join(chunk for kind, chunk in events if kind == "thinking")
        visible_text = "".join(chunk for kind, chunk in events if kind == "delta")

        self.assertEqual(visible_text, "Jawaban A Jawaban B")
        self.assertIn("analisis rahasia", thinking_text)
        self.assertIn("langkah 2", thinking_text)
        self.assertNotIn("_emit_thinking_events", usage)

    @patch("aios_v1.lib.llm_client.frappe.log_error")
    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_handles_unclosed_thought_tag_and_logs_incomplete(
        self, mock_get_config, mock_post, mock_log_error
    ):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": "mock_key",
            "model": "gemma-4-31b-it",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"content":"<thought>masih berpikir terputus"}}]}',
                'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        usage = {"_emit_thinking_events": True}
        events = list(chat_stream([{"role": "user", "content": "Halo"}], usage=usage))
        thinking_text = "".join(chunk for kind, chunk in events if kind == "thinking")
        visible_text = "".join(chunk for kind, chunk in events if kind == "delta")

        self.assertEqual(visible_text, "")
        self.assertEqual(thinking_text, "masih berpikir terputus")
        self.assertTrue(usage.get("unclosed_thinking"))
        mock_log_error.assert_called()

    @patch("aios_v1.lib.llm_client.frappe.log_error")
    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_stream_captures_gateway_reasoning_field_and_logs_sse_error_chunk(
        self, mock_get_config, mock_post, mock_log_error
    ):
        mock_get_config.return_value = {
            "base_url": "https://openrouter.ai/api/v1",
            "api_key": "mock_key",
            "model": "qwen/qwen3-32b",
            "temperature": 0.2,
            "default_max_tokens": 8192,
            "timeout": 10,
        }
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.iter_lines.return_value = iter(
            [
                'data: {"choices":[{"delta":{"reasoning":"R1 "}}]}',
                'data: {"choices":[],"error":{"code":503,"message":"overload"}}',
                'data: {"choices":[{"delta":{"content":"OK"}}]}',
                "data: [DONE]",
            ]
        )
        mock_post.return_value = mock_response

        usage = {"_emit_thinking_events": True}
        events = list(chat_stream([{"role": "user", "content": "Halo"}], usage=usage))
        thinking_text = "".join(chunk for kind, chunk in events if kind == "thinking")
        visible_text = "".join(chunk for kind, chunk in events if kind == "delta")

        self.assertEqual(visible_text, "OK")
        self.assertEqual(thinking_text, "R1 ")
        self.assertEqual(usage.get("reasoning"), "R1 ")
        self.assertTrue(usage.get("stream_error"))
        self.assertNotIn("overload", visible_text)
        mock_log_error.assert_called()

    @patch("aios_v1.lib.llm_client.requests.post")
    @patch("aios_v1.lib.llm_client.get_llm_config")
    def test_chat_completion_strips_thinking_tags_and_retries_once_on_length_truncation(
        self, mock_get_config, mock_post
    ):
        mock_get_config.return_value = {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": "mock_key",
            "model": "gemma-4-31b-it",
            "temperature": 0.0,
            "default_max_tokens": 4096,
            "timeout": 10,
        }
        resp1 = MagicMock()
        resp1.ok = True
        resp1.json.return_value = {
            "choices": [{"message": {"content": "<thought>berpikir panjang"}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 0, "total_tokens": 394},
        }
        resp2 = MagicMock()
        resp2.ok = True
        resp2.json.return_value = {
            "choices": [
                {"message": {"content": '<thought>selesai</thought>{"ok":true}'}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 30},
        }
        mock_post.side_effect = [resp1, resp2]

        usage = {}
        result = chat_completion(
            [{"role": "user", "content": "Ekstrak"}],
            max_tokens=384,
            temperature=0.0,
            usage=usage,
        )

        self.assertEqual(result, '{"ok":true}')
        self.assertEqual(mock_post.call_count, 2)
        self.assertEqual(mock_post.call_args_list[0].kwargs["json"]["max_tokens"], 384)
        self.assertEqual(mock_post.call_args_list[1].kwargs["json"]["max_tokens"], 4096)
        self.assertEqual(usage["total_tokens"], 424)
