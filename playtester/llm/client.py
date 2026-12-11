"""Provider-agnostic vision LLM client.

Every supported provider exposes an OpenAI-compatible chat endpoint, so one
client covers local Ollama models and the optional cloud free tiers. Swapping
models for the evaluation is a config change, not a code change.
"""
from __future__ import annotations

import base64
import io
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

PROVIDERS: dict[str, str | None] = {
    "ollama": "http://localhost:11434/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "anthropic": "https://api.anthropic.com/v1/",
    "openai": None,
}


def image_to_data_url(img: Image.Image, max_side: int = 768) -> str:
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def extract_json(text: str) -> dict[str, Any]:
    """Pull the first JSON object out of a model reply (handles code fences and chatter)."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start = text.find("{")
        depth = 0
        for i in range(start, len(text)) if start >= 0 else []:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : i + 1]
                    break
    if candidate is None:
        raise ValueError(f"No JSON object in model reply: {text[:200]!r}")
    return json.loads(candidate)


@dataclass
class LLMUsage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0


@dataclass
class LLMClient:
    provider: str
    model: str
    api_key: str = ""
    temperature: float = 0.2
    usage: LLMUsage = field(default_factory=LLMUsage)

    def __post_init__(self) -> None:
        from openai import OpenAI

        if self.provider not in PROVIDERS:
            raise ValueError(f"Unknown provider {self.provider!r}; choose from {list(PROVIDERS)}")
        self._client = OpenAI(
            base_url=PROVIDERS[self.provider],
            api_key=self.api_key or "ollama",  # Ollama ignores the key
            timeout=45,      # a stalled local model call must not freeze the playtest
            max_retries=0,
        )

    def json_chat(self, system: str, user: str, images: list[Image.Image] | None = None) -> dict[str, Any]:
        """Send a prompt (optionally with screenshots) and parse a JSON object from the reply."""
        content: list[dict[str, Any]] = [{"type": "text", "text": user}]
        for img in images or []:
            content.append({"type": "image_url", "image_url": {"url": image_to_data_url(img)}})
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        last_err: Exception | None = None
        for attempt in range(2):
            t0 = time.time()
            extra: dict[str, Any] = {}
            if self.provider == "ollama":
                # Turn off long "thinking" traces: a playtest makes hundreds of calls.
                extra["extra_body"] = {"reasoning_effort": "none"}
            resp = self._client.chat.completions.create(
                model=self.model, messages=messages, temperature=self.temperature,
                max_tokens=600, **extra,
            )
            self.usage.calls += 1
            self.usage.seconds += time.time() - t0
            if resp.usage:
                self.usage.prompt_tokens += resp.usage.prompt_tokens or 0
                self.usage.completion_tokens += resp.usage.completion_tokens or 0
            text = resp.choices[0].message.content or ""
            try:
                return extract_json(text)
            except (ValueError, json.JSONDecodeError) as err:
                last_err = err
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content": "Reply with only the JSON object."})
        raise RuntimeError(f"Model did not return valid JSON: {last_err}")


def make_client(provider: str, model: str, api_key: str = "") -> LLMClient:
    return LLMClient(provider=provider, model=model, api_key=api_key)
