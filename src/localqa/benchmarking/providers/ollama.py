from __future__ import annotations
import os, time, requests
from ..common import OUTPUT_SCHEMA, ProviderResult, failed, parse_result

class OllamaProvider:
    name = "Ollama"
    def __init__(self):
        self.model = os.environ.get("LOCALQA_MODEL", "qwen2.5vl:3b")
        self.url = os.environ.get("LOCALQA_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
    def analyze(self, image_b64: str, prompt: str) -> ProviderResult:
        started = time.perf_counter()
        try:
            response = requests.post(self.url, json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
                "stream": False, "think": False, "format": OUTPUT_SCHEMA,
                "options": {"temperature": 0.0, "num_predict": 256},
            }, timeout=180)
            response.raise_for_status()
            data = response.json()
            text = data.get("message", {}).get("content", "")
            return parse_result(self.name, data.get("model", self.model), started, text,
                data.get("prompt_eval_count"), data.get("eval_count"),
                (data.get("prompt_eval_count") or 0) + (data.get("eval_count") or 0), 0.0, 0.0)
        except Exception as exc:
            return failed(self.name, self.model, started, exc)
