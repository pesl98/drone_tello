"""Checks the request each provider builds, with the network call replaced."""
from types import SimpleNamespace as NS

from agent.providers import AnthropicProvider, OpenAICompatProvider
from agent.tools import TOOLS


def test_anthropic_request(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    p = AnthropicProvider("claude-opus-5-5", "low")
    seen = {}

    def create(**kw):
        seen.update(kw)
        return NS(stop_reason="tool_use", content=[
            NS(type="text", text="Turning to look."),
            NS(type="tool_use", name="rotate", input={"degrees": 45})])

    monkeypatch.setattr(p.client.messages, "create", create)
    d = p.decide("sys", "go", image=b"\xff\xd8jpg", reference=b"\xff\xd8ref", tools=TOOLS)
    assert (d.tool, d.args, d.text) == ("rotate", {"degrees": 45}, "Turning to look.")
    assert seen["model"] == "claude-opus-5-5" and seen["output_config"] == {"effort": "low"}
    assert seen["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert all(t["strict"] for t in seen["tools"])
    kinds = [c["type"] for c in seen["messages"][0]["content"]]
    assert kinds.count("image") == 2


def test_openai_compat_request(monkeypatch):
    p = OpenAICompatProvider("qwen2.5vl:7b", base_url="http://localhost:11434/v1", api_key="ollama")
    seen = {}

    def create(**kw):
        seen.update(kw)
        call = NS(function=NS(name="move", arguments='{"direction": "forward", "cm": 30}'))
        return NS(choices=[NS(message=NS(content="", tool_calls=[call]))])

    monkeypatch.setattr(p.client.chat.completions, "create", create)
    d = p.decide("sys", "go", image=b"\xff\xd8jpg", tools=TOOLS)
    assert d.tool == "move" and d.args == {"direction": "forward", "cm": 30}
    assert seen["tools"][0]["type"] == "function"
    assert seen["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_missing_key_is_clear(monkeypatch):
    import pytest
    from agent import config
    from agent.providers import make_provider
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY is empty"):
        make_provider(config.Settings(provider="openrouter"))
    monkeypatch.setenv("OPENROUTER_API_KEY", ' "sk-or-x" ')
    p = make_provider(config.Settings(provider="openrouter"))
    assert p.client.api_key == "sk-or-x"
