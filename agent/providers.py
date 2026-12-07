"""Swappable model providers. Each one turns (prompt, image, tools) into one tool call.

- anthropic : Claude via the Anthropic SDK (ANTHROPIC_API_KEY)
- openrouter: any OpenRouter model via its OpenAI-compatible API (OPENROUTER_API_KEY)
- ollama    : a local model via Ollama's OpenAI-compatible API (needs a vision + tools model)
- mock      : scripted answers, for tests and trying the GUI without spending money

Every step is a fresh, stateless request: the harness sends the goal, a short text
history of earlier steps and the newest camera frame. That keeps requests small and
works the same on every provider.
"""
import base64
import json
import os
import re
import time
from dataclasses import dataclass, field


@dataclass
class Decision:
    tool: str
    args: dict = field(default_factory=dict)
    text: str = ""          # the model's short reasoning, if any
    latency_s: float = 0.0
    raw: str = ""


def _b64(jpeg_bytes):
    return base64.standard_b64encode(jpeg_bytes).decode()


class Provider:
    name = "base"

    def __init__(self, model, effort="low"):
        self.model = model
        self.effort = effort

    def decide(self, system, text, image=None, reference=None, tools=()):
        t0 = time.time()
        d = self._decide(system, text, image, reference, list(tools))
        d.latency_s = round(time.time() - t0, 2)
        return d

    def _decide(self, system, text, image, reference, tools):
        raise NotImplementedError


# ---------------------------------------------------------------- Anthropic
class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model, effort="low"):
        super().__init__(model, effort)
        import anthropic
        from .config import get_key
        self.client = anthropic.Anthropic(api_key=get_key("anthropic"))

    def _decide(self, system, text, image, reference, tools):
        content = []
        if reference:
            content.append({"type": "text", "text": "Reference photo of the target:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _b64(reference)}})
        if image:
            content.append({"type": "text", "text": "Current drone camera frame:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _b64(image)}})
        content.append({"type": "text", "text": text})

        resp = self.client.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            output_config={"effort": self.effort},
            tools=[{"name": t["name"], "description": t["description"],
                    "input_schema": t["schema"], "strict": True} for t in tools],
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            messages=[{"role": "user", "content": content}],
        )
        if resp.stop_reason == "refusal":
            return Decision("land", {}, "model refused; landing", raw="refusal")
        said = " ".join(b.text for b in resp.content if b.type == "text").strip()
        for b in resp.content:
            if b.type == "tool_use":
                return Decision(b.name, dict(b.input), said)
        return Decision("none", {}, said, raw=said)


# ---------------------------------------------------- OpenAI-compatible
class OpenAICompatProvider(Provider):
    """OpenRouter and Ollama both speak the OpenAI chat-completions format."""

    def __init__(self, model, effort="low", base_url=None, api_key=None, name="openai"):
        super().__init__(model, effort)
        from openai import OpenAI
        self.name = name
        self.client = OpenAI(base_url=base_url, api_key=api_key or "none")

    def _decide(self, system, text, image, reference, tools):
        content = []
        if reference:
            content += [{"type": "text", "text": "Reference photo of the target:"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + _b64(reference)}}]
        if image:
            content += [{"type": "text", "text": "Current drone camera frame:"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + _b64(image)}}]
        content.append({"type": "text", "text": text})

        resp = self.client.chat.completions.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": content}],
            tools=[{"type": "function", "function": {
                "name": t["name"], "description": t["description"], "parameters": t["schema"]}}
                for t in tools],
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        said = (msg.content or "").strip()
        if msg.tool_calls:
            call = msg.tool_calls[0]
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            return Decision(call.function.name, args, said)
        # Some local models answer with JSON in text instead of a tool call.
        return parse_text_decision(said, [t["name"] for t in tools])


def parse_text_decision(text, tool_names):
    m = re.search(r"\{.*\}", text or "", re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            name = obj.get("tool") or obj.get("name")
            if name in tool_names:
                args = obj.get("args") or obj.get("arguments") or {}
                return Decision(name, args, text, raw=text)
        except json.JSONDecodeError:
            pass
    return Decision("none", {}, text, raw=text)


# ---------------------------------------------------------------- Mock
class MockProvider(Provider):
    """Plays a fixed script: rotate until the step limit, or a given list of calls."""
    name = "mock"

    def __init__(self, model="mock", effort="low", script=None, verdict=False):
        super().__init__(model, effort)
        self.verdict = verdict  # answer to the harness's second-opinion check
        self.script = list(script or [("takeoff", {}), ("rotate", {"degrees": 45}),
                                      ("rotate", {"degrees": 45}), ("land", {})])

    def _decide(self, system, text, image, reference, tools):
        time.sleep(0.2)
        if [t["name"] for t in tools] == ["verdict"]:
            v = self.verdict
            return Decision("verdict", {"target_visible": v, "centred": v, "reason": "mock verdict"})
        if not self.script:
            return Decision("land", {}, "script finished")
        tool, args = self.script.pop(0)
        return Decision(tool, args, f"mock: {tool}")


def make_provider(settings):
    p = settings.provider
    model = settings.model_name()
    if p == "anthropic":
        return AnthropicProvider(model, settings.effort)
    if p == "openrouter":
        from .config import get_key
        return OpenAICompatProvider(model, settings.effort, settings.openrouter_base,
                                    get_key("openrouter"), name="openrouter")
    if p == "ollama":
        return OpenAICompatProvider(model, settings.effort, settings.ollama_base,
                                    "ollama", name="ollama")
    if p == "mock":
        return MockProvider()
    raise ValueError(f"unknown provider '{p}' (use anthropic, openrouter, ollama or mock)")
