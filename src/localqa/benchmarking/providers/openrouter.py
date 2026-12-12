import os
from ..common import openai_compatible_analyze

class OpenRouterProvider:
    name = "OpenRouter"
    model = "google/gemini-4-hydrogen"
    def analyze(self, image_b64: str, prompt: str):
        model = os.environ.get("OPENROUTER_MODEL", self.model)
        return openai_compatible_analyze(provider=self.name, model=model,
            url="https://openrouter.ai/api/v1/chat/completions", key_name="OPENROUTER_API_KEY",
            image_b64=image_b64, prompt=prompt, input_rate=1.50, output_rate=7.50,
            extra_body={"reasoning": {"effort": "low"}})
