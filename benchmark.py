import argparse
import base64
import io
import json
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw


OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen2.5vl:3b"


def make_test_image(path: Path) -> None:
    image = Image.new("RGB", (800, 600), "white")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((20, 20, 780, 580), radius=24, fill="#F4F7FB", outline="#CBD5E1", width=2)
    draw.text((55, 55), "Test Game Home", fill="#0F172A")
    draw.rounded_rectangle((55, 140, 745, 240), radius=18, fill="#2563EB")
    draw.text((255, 180), "START", fill="white")
    draw.rounded_rectangle((55, 270, 745, 370), radius=18, fill="#E2E8F0")
    draw.text((255, 310), "SETTINGS", fill="#0F172A")
    draw.rounded_rectangle((55, 400, 745, 500), radius=18, fill="#E2E8F0")
    draw.text((255, 440), "EXIT", fill="#0F172A")
    image.save(path)


def image_base64(path: Path) -> str:
    image = Image.open(path)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def run_once(prompt: str, image: str, think: bool) -> dict:
    started = time.perf_counter()
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt, "images": [image]}],
            "stream": False,
            "think": think,
            "format": "json",
            "options": {"temperature": 0.0, "num_predict": 180},
        },
        timeout=180,
    )
    elapsed = time.perf_counter() - started
    response.raise_for_status()
    data = response.json()
    return {
        "elapsed_seconds": round(elapsed, 3),
        "response": data.get("message", {}).get("content", ""),
        "prompt_eval_count": data.get("prompt_eval_count"),
        "eval_count": data.get("eval_count"),
        "eval_duration_ns": data.get("eval_duration_ns"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()

    evidence_dir = Path("evidence")
    evidence_dir.mkdir(parents=True, exist_ok=True)
    test_image = evidence_dir / "benchmark_ui.png"
    make_test_image(test_image)
    image = image_base64(test_image)

    prompt = (
        "Analyze the screenshot. The user goal is to open START. "
        "Return only JSON with keys: action, target, confidence, reason. "
        "Allowed action: tap or wait or stop. Never return 'click'. "
        "For tap, target must be visible text."
    )

    results = []
    for think in (False,):
        mode = "no_thinking" if not think else "thinking"
        for run in range(1, args.runs + 1):
            try:
                result = run_once(prompt, image, think)
                result.update({"mode": mode, "run": run})
                results.append(result)
                print(json.dumps(result, ensure_ascii=False))
            except Exception as exc:
                print(json.dumps({"mode": mode, "run": run, "error": str(exc)}))

    output = evidence_dir / "speed_benchmark.json"
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Results saved to {output}")


if __name__ == "__main__":
    main()
