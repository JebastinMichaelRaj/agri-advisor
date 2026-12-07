"""The Claude script is tested with a fake client: no key, no network."""
from types import SimpleNamespace

import pytest

from scripts.claude_explain import DEFAULT_MODEL, ask_claude, build_prompt


class FakeClient:
    def __init__(self, stop_reason="end_turn", blocks=None):
        self.request = None
        self.response = SimpleNamespace(stop_reason=stop_reason, content=blocks if blocks is not None else [
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text="Grow soybean."),
        ])
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.request = kwargs
        return self.response


def test_prompt_contains_report_without_excluded_list():
    prompt = build_prompt({"input": {"location": "Pune"}, "excluded": ["zzz"], "id": 7}, "Why?")
    assert "Pune" in prompt and "zzz" not in prompt and prompt.endswith("Why?")


def test_returns_only_text_blocks(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    client = FakeClient()
    assert ask_claude("hi", client=client) == "Grow soybean."
    assert client.request["model"] == DEFAULT_MODEL
    assert client.request["messages"] == [{"role": "user", "content": "hi"}]


@pytest.mark.parametrize("stop_reason, blocks", [("refusal", []), ("max_tokens", [])])
def test_unusable_responses_raise(stop_reason, blocks):
    with pytest.raises(RuntimeError):
        ask_claude("hi", client=FakeClient(stop_reason, blocks))
