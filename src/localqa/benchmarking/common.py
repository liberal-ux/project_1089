from __future__ import annotations
import json, math, time
from dataclasses import asdict, dataclass
from typing import Any
import requests

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "target_found": {"type": "boolean"},
        "target_x": {"type": ["number", "null"]},
        "target_y": {"type": ["number", "null"]},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["target_found", "target_x", "target_y", "confidence", "reason"],
    "additionalProperties": False,
}

@dataclass
class ProviderResult:
    provider: str
    model: str
    status: str
    elapsed_seconds: float | None = None
    json_valid: bool | None = None
    fields_complete: bool | None = None
    target_found: bool | None = None
    target_x: float | None = None
    target_y: float | None = None
    confidence: float | None = None
    coordinate_error: float | None = None
    accurate: bool | None = None
    prompt_tokens: int | None = None
    eval_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost_usd: float | None = None
    raw_response: str | None = None
    error: str | None = None
    def to_dict(self) -> dict:
        return asdict(self)

def _int_or_none(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None

def skipped(provider: str, model: str, key_name: str) -> ProviderResult:
    return ProviderResult(provider, model, "skipped", error=f"{key_name} is not set")

def failed(provider: str, model: str, started: float, exc: Exception) -> ProviderResult:
    return ProviderResult(provider, model, "error", round(time.perf_counter() - started, 3),
                          error=f"{type(exc).__name__}: {str(exc)[:500]}")

def parse_result(provider: str, model: str, started: float, text: str, prompt_tokens: Any,
                 eval_tokens: Any, total_tokens: Any, input_rate: float, output_rate: float,
                 actual_cost: Any = None, tolerance_x: float = 0.12,
                 tolerance_y: float = 0.08) -> ProviderResult:
    elapsed = round(time.perf_counter() - started, 3)
    prompt_count, eval_count = _int_or_none(prompt_tokens), _int_or_none(eval_tokens)
    total_count = _int_or_none(total_tokens)
    if total_count is None and prompt_count is not None and eval_count is not None:
        total_count = prompt_count + eval_count
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return ProviderResult(provider, model, "invalid_json", elapsed, json_valid=False,
                              prompt_tokens=prompt_count, eval_tokens=eval_count, total_tokens=total_count,
                              raw_response=(text or "")[:4000], error="Response was not valid JSON")
    found = data.get("target_found")
    x, y, confidence, reason = data.get("target_x"), data.get("target_y"), data.get("confidence"), data.get("reason")
    numeric = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    coords_ok = (x is None and y is None and found is False) or (
        numeric(x) and numeric(y) and 0 <= x <= 1 and 0 <= y <= 1
    )
    complete = isinstance(found, bool) and coords_ok and numeric(confidence) and 0 <= confidence <= 1 and isinstance(reason, str)
    found = found if isinstance(found, bool) else None
    x = float(x) if numeric(x) else None
    y = float(y) if numeric(y) else None
    confidence = float(confidence) if numeric(confidence) else None
    coord_error, accurate = None, False
    if found is True and x is not None and y is not None:
        coord_error = round(math.hypot(x - 0.5, y - (190 / 600)), 5)
        accurate = abs(x - 0.5) <= tolerance_x and abs(y - (190 / 600)) <= tolerance_y
    cost = None
    if isinstance(actual_cost, (int, float)) and math.isfinite(actual_cost):
        cost = float(actual_cost)
    elif prompt_count is not None and eval_count is not None:
        cost = (prompt_count * input_rate + eval_count * output_rate) / 1_000_000
    return ProviderResult(provider, model, "ok", elapsed, True, complete, found, x, y, confidence,
                          coord_error, accurate if found is True else False, prompt_count, eval_count,
                          total_count, round(cost, 9) if cost is not None else None, (text or "")[:4000])

def openai_compatible_analyze(*, provider: str, model: str, url: str, key_name: str,
                              image_b64: str, prompt: str, input_rate: float, output_rate: float,
                              extra_body: dict | None = None) -> ProviderResult:
    import os
    api_key = os.environ.get(key_name)
    if not api_key:
        return skipped(provider, model, key_name)
    started = time.perf_counter()
    body = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
        ]}],
        "temperature": 0.0, "max_completion_tokens": 128,
        "response_format": {"type": "json_object"},
    }
    if extra_body:
        body.update(extra_body)
    try:
        response = requests.post(url, headers={"Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"}, json=body, timeout=180)
        response.raise_for_status()
        payload = response.json()
        text = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage = payload.get("usage", {})
        return parse_result(provider, payload.get("model", model), started, text,
            usage.get("prompt_tokens"), usage.get("completion_tokens"), usage.get("total_tokens"),
            input_rate, output_rate, usage.get("cost"))
    except Exception as exc:
        return failed(provider, model, started, exc)
