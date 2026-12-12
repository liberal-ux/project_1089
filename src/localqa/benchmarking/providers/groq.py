import os
from ..common import openai_compatible_analyze

class GroqProvider:
    name = "Groq"
    model = "qwen/qwen3.8-27b"
    def analyze(self, image_b64: str, prompt: str):
        model = os.environ.get("GROQ_MODEL", self.model)
        return openai_compatible_analyze(provider=self.name, model=model,
            url="https://api.groq.com/openai/v1/chat/completions", key_name="GROQ_API_KEY",
            image_b64=image_b64, prompt=prompt, input_rate=0.80, output_rate=4.00,
            extra_body={"reasoning_effort": "none"})
