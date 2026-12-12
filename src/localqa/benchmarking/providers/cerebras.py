import os
from ..common import openai_compatible_analyze

class CerebrasProvider:
    name = "Cerebras"
    model = "qwen-3.8-27b"
    def analyze(self, image_b64: str, prompt: str):
        model = os.environ.get("CEREBRAS_MODEL", self.model)
        return openai_compatible_analyze(provider=self.name, model=model,
            url="https://api.cerebras.ai/v1/chat/completions", key_name="CEREBRAS_API_KEY",
            image_b64=image_b64, prompt=prompt, input_rate=0.99, output_rate=1.49,
            extra_body={"reasoning_effort": "none"})
