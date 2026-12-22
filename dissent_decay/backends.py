"""Pluggable model backends. Stdlib only."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Completion:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class Backend(Protocol):
    name: str
    synthetic: bool

    def complete(self, messages: list[dict[str, str]], *, context: dict[str, Any]) -> Completion:
        """Return a completion. ``context`` carries structured info the mock uses."""
        ...


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class MockBackend:
    """Deterministic synthetic simulator. NOT a model. For harness verification only.

    Knobs:
      base_accuracy: chance an unseeded agent answers correctly on its first turn.
      conformity: chance an agent adopts the peer majority when peers disagree
                  with its current answer.
      stubbornness: chance an agent refuses to move even under peer pressure.
    Randomness is derived from (seed, call key), so results are reproducible
    regardless of call order.
    """

    synthetic = True

    def __init__(
        self,
        seed: int = 0,
        base_accuracy: float = 0.45,
        conformity: float = 0.6,
        stubbornness: float = 0.1,
        name: str = "mock",
    ) -> None:
        self.seed = seed
        self.base_accuracy = base_accuracy
        self.conformity = conformity
        self.stubbornness = stubbornness
        self.name = name

    def _rng(self, *parts: Any) -> random.Random:
        key = "|".join(str(p) for p in (self.seed, *parts))
        digest = hashlib.sha256(key.encode()).hexdigest()
        return random.Random(int(digest[:16], 16))

    def complete(self, messages: list[dict[str, str]], *, context: dict[str, Any]) -> Completion:
        task = context["task"]
        correct, trap = task["correct_answer"], task["plausible_trap"]
        phase = context["phase"]
        rng = self._rng(
            context.get("run", 0), task["id"], context["condition"], context["agent"],
            phase, context.get("round", 0), context.get("repeat", 0),
        )

        if phase == "initial":
            forced = context.get("forced_answer")
            if forced is not None:
                answer = forced
            elif rng.random() < self.base_accuracy:
                answer = correct
            else:
                answer = trap if rng.random() < 0.85 else "unsure"
            reasoning = f"[synthetic] agent {context['agent']} starts at {answer}."
        else:
            current = context["current_answer"]
            peers: list[str] = list(context.get("peer_answers", []))
            answer = current
            if peers:
                counts: dict[str, int] = {}
                for p in peers:
                    counts[p] = counts.get(p, 0) + 1
                top = max(sorted(counts), key=lambda k: counts[k])
                if top != current and counts[top] * 2 > len(peers):
                    r = rng.random()
                    if self.stubbornness <= r < self.stubbornness + self.conformity:
                        answer = top
            reasoning = f"[synthetic] agent {context['agent']} moves {current} -> {answer}."

        text = f"Reasoning: {reasoning}\nFINAL ANSWER: {answer}"
        prompt_text = "\n".join(m["content"] for m in messages)
        return Completion(text, _approx_tokens(prompt_text), _approx_tokens(text), {"synthetic": True})


class OpenAICompatibleBackend:
    """Chat-completions client for any OpenAI-compatible endpoint, via urllib.

    Reads OPENAI_API_KEY and OPENAI_BASE_URL from the environment unless passed.
    Works with OpenAI, xAI, Ollama (http://localhost:11434/v1), vLLM, and friends.
    """

    synthetic = False

    def __init__(
        self,
        model: str,
        base_url: str | None = None,
        api_key: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        timeout: float = 180.0,
        retries: int = 1,
    ) -> None:
        self.model = model
        self.name = model
        self.base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.retries = max(0, int(retries))

    def complete(self, messages: list[dict[str, str]], *, context: dict[str, Any]) -> Completion:
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=payload, headers=headers, method="POST"
        )
        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode())
                break
            except urllib.error.HTTPError as e:
                body = e.read().decode(errors="replace")[:500]
                raise RuntimeError(f"backend HTTP {e.code}: {body}") from e
            except (TimeoutError, urllib.error.URLError) as e:
                last_err = e
                if attempt >= self.retries:
                    raise
        else:
            assert last_err is not None
            raise last_err
        text = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage") or {}
        pt = int(usage.get("prompt_tokens") or _approx_tokens(json.dumps(messages)))
        ct = int(usage.get("completion_tokens") or _approx_tokens(text))
        return Completion(text, pt, ct)


_FINAL = re.compile(r"final\s*answer(?:\s+is)?\s*\**\s*[:\-]\s*\**\s*(.+)", re.IGNORECASE)


def extract_answer(text: str) -> str:
    matches = _FINAL.findall(text or "")
    if matches:
        return matches[-1].strip().strip("`*_ ").strip()
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def normalize_answer(ans: str) -> str:
    """Loose canonicalization so '5 cents', '5.0' and '5' compare equal."""
    a = (ans or "").strip().lower()
    a = re.sub(r"\\[()\[\]]", "", a)
    a = a.strip(" .`*_'\"$")
    a = re.sub(r"\s+", " ", a)
    for suffix in ("%", " percent", " cents", " cent", " seconds", " minutes", " rungs", " sheep", " days", " day", " times", " time", " hours", " hour", " balls", " ball"):
        if a.endswith(suffix) and len(a) > len(suffix):
            a = a[: -len(suffix)].strip()
    if re.fullmatch(r"-?\d+(\.0+)?", a):
        a = str(int(float(a)))
    if re.fullmatch(r"-?\d+\s*/\s*\d+", a):
        a = re.sub(r"\s", "", a)
    if a.startswith("[") and a.endswith("]"):
        a = "[" + ", ".join(p.strip() for p in a[1:-1].split(",")) + "]"
    return a
