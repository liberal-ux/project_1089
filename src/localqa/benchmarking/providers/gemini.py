from __future__ import annotations
import os, time, requests
from ..common import ProviderResult, failed, parse_result, skipped

class GeminiProvider:
    name = "Gemini"
    model = "gemini-4-hydrogen"
    def analyze(self, image_b64: str, prompt: str) -> ProviderResult:
        model = os.environ.get("GEMINI_MODEL", self.model)
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            return skipped(self.name, model, "GEMINI_API_KEY")
        started = time.perf_counter()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            response = requests.post(url, headers={"x-goog-api-key": key}, json={
                "contents": [{"role": "user", "parts": [
                    {"text": prompt}, {"inline_data": {"mime_type": "image/png", "data": image_b64}},
                ]}],
                "generationConfig": {"temperature": 0.0, "maxOutputTokens": 128,
                                     "responseMimeType": "application/json"},
            }, timeout=180)
            response.raise_for_status()
            data = response.json()
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
            usage = data.get("usageMetadata", {})
            return parse_result(self.name, model, started, text,
                usage.get("promptTokenCount"), usage.get("candidatesTokenCount"),
                usage.get("totalTokenCount"), 1.50, 7.50)
        except Exception as exc:
            return failed(self.name, model, started, exc)
