import json
import io
from unittest.mock import Mock
from urllib.error import HTTPError

from cfqg.llm_client import LLMClient, LLMError, NoRedirect
from cfqg.utils import read_json

from _support import Fixture


class HttpClientTests(Fixture):
    """Real request construction/response handling with an offline transport."""
    def client(self, response=None, error=None):
        trace = self.trace(mock=False)
        client = LLMClient(self.cfg, trace)
        client.opener = Mock()
        if error:
            client.opener.open.side_effect = error
        else:
            client.opener.open.return_value = io.BytesIO(json.dumps(response).encode("utf-8"))
        return client, trace

    def test_wire_request_usage_and_auth_redaction(self):
        self.cfg["api"]["send_temperature"] = False
        self.cfg["api"]["token_limit_field"] = "max_completion_tokens"
        client, trace = self.client(response={"choices": [{"message": {"content": "test response"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 17, "completion_tokens": 5, "total_tokens": 22}})
        result = client.call("initialization", "system", "claim")
        request = client.opener.open.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(result.text, "test response")
        self.assertTrue(request.full_url.endswith("/v1/chat/completions"))
        self.assertEqual(request.get_header("Authorization"), "Bearer " + self.cfg["api"]["api_key"])
        self.assertNotIn("temperature", body)
        self.assertIn("max_completion_tokens", body)
        self.assertEqual(trace.totals["total_tokens"], 22)
        self.assertNotIn(self.cfg["api"]["api_key"], json.dumps(read_json(trace.directory / "calls/L00001.json")))

    def test_http_failure_not_retried_and_secret_echo_scrubbed(self):
        body = json.dumps({"error": "echo " + self.cfg["api"]["api_key"]}).encode("utf-8")
        client, trace = self.client(error=HTTPError("https://unit.test", 429, "rate limited", {}, io.BytesIO(body)))
        with self.assertRaises(LLMError) as caught:
            client.call("expansion", "system", "claim")
        self.assertNotIn(self.cfg["api"]["api_key"], str(caught.exception))
        self.assertEqual(client.opener.open.call_count, 1)
        self.assertEqual(trace.totals["calls_by_stage"]["expansion"], 1)
        self.assertEqual(trace.totals["failed_calls"], 1)

    def test_redirect_handler_is_installed_and_refuses_redirect(self):
        trace = self.trace(mock=False)
        client = LLMClient(self.cfg, trace)
        handlers = [h for h in client.opener.handlers if isinstance(h, NoRedirect)]
        self.assertEqual(len(handlers), 1)
        with self.assertRaises(LLMError):
            handlers[0].redirect_request(None, None, 302, "redirect", {}, "https://elsewhere.test")

    def test_truncated_model_output_retains_raw_and_usage(self):
        client, trace = self.client(response={"choices": [{"message": {"content": "incomplete"}, "finish_reason": "length"}], "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}})
        with self.assertRaises(LLMError):
            client.call("family", "system", "claim")
        logged = read_json(trace.directory / "calls/L00001.json")
        self.assertEqual(logged["response_text"], "incomplete")
        self.assertEqual(trace.totals["total_tokens"], 7)

    def test_malformed_provider_usage_does_not_lose_response(self):
        client, trace = self.client(response={"choices": [{"message": {"content": "usable response"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": "unavailable", "completion_tokens": 3}})
        result = client.call("expansion", "system", "claim")
        self.assertEqual(result.text, "usable response")
        self.assertEqual(trace.totals["usage_missing_calls"], 1)
        self.assertIn("usage_warning", read_json(trace.directory / "calls/L00001.json"))

    def test_interrupt_finalizes_pending_call_and_preserves_budget(self):
        client, trace = self.client(error=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            client.call("expansion", "system", "claim")
        logged = read_json(trace.directory / "calls/L00001.json")
        self.assertEqual(logged["status"], "failed")
        self.assertIn("Interrupted by user", logged["error"])
        self.assertEqual(trace.totals["calls_by_stage"]["expansion"], 1)
        self.assertEqual(trace.totals["usage_missing_calls"], 1)

    def test_provider_thinking_switch_is_forwarded_in_request(self):
        self.cfg["api"]["extra_body"] = {"enable_thinking": False}
        client, trace = self.client(response={"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})
        client.call("initialization", "system", "claim")
        body = json.loads(client.opener.open.call_args.args[0].data)
        self.assertIs(body["enable_thinking"], False)
