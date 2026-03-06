import socket

from app.services.llm_provider import LLMConnectionConfig, _send_chat_completion_request


class _DummyResponse:
    def __init__(self, payload: str) -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self) -> bytes:
        return self.payload.encode("utf-8")


def test_send_chat_completion_request_retries_after_timeout(monkeypatch) -> None:
    calls: list[float] = []

    def fake_urlopen(req, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise socket.timeout("The read operation timed out")
        return _DummyResponse('{"choices":[{"message":{"content":"ok"}}]}')

    monkeypatch.setattr("app.services.llm_provider.request.urlopen", fake_urlopen)
    config = LLMConnectionConfig(
        provider="openai-compatible",
        api_key="sk-demo",
        base_url="https://example.com/v1",
        api_path="/chat/completions",
        model_name="demo-model",
        timeout_seconds=30,
        temperature=0.2,
        extra_headers={},
    )

    data = _send_chat_completion_request(config, {"model": "demo-model", "messages": []})
    assert data["choices"][0]["message"]["content"] == "ok"
    assert calls == [30, 120.0]
