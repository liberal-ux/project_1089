from __future__ import annotations
import argparse, base64, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from localqa.benchmarking.providers import all_providers

PROMPT = (
    "Look at the provided test screen. Find the blue button labeled START. "
    "Return the center of the whole blue button, not the text. "
    "Coordinates must be normalized fractions from 0 to 1 with origin at the top-left. "
    "If the button is absent, set target_found to false and both coordinates to null. "
    "Return only JSON with target_found (boolean), target_x (number or null), "
    "target_y (number or null), confidence (0 to 1), and reason (short string)."
)
GROUND_TRUTH = {
    "target_label": "START button", "target_x": 0.5, "target_y": 190 / 600,
    "target_bbox_pixels": [55, 140, 745, 240], "tolerance_x": 0.12, "tolerance_y": 0.08,
}

def make_test_image() -> bytes:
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
    output = __import__("io").BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()

def generate_report(results: list[dict], image_sha: str, prompt_sha: str, output_dir: Path):
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "created_at": created, "task": "Locate the START button and estimate its normalized center.",
        "prompt": PROMPT, "prompt_sha256": prompt_sha, "screenshot_sha256": image_sha,
        "ground_truth": GROUND_TRUTH, "pricing_snapshot_date": "2026-12-12", "results": results,
    }
    json_path, md_path = output_dir / "benchmark_compare.json", output_dir / "benchmark_compare.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Multi-provider vision benchmark", "",
        f"- Date: {created}", f"- Screenshot SHA-256: `{image_sha}`",
        f"- Prompt SHA-256: `{prompt_sha}`",
        "- Task: find the blue START button and return its normalized center.",
        "- Accuracy tolerance: x +/-0.12, y +/-0.08 around the button center.",
        "- Cost is estimated from token counts and recorded per-million-token rates; Ollama API cost is zero.",
        "",
        "| Provider | Model | Status | Time (s) | Found | Coordinates | Error | Accurate | Tokens in/out | Est. cost (USD) | JSON / fields |",
        "|---|---|---:|---:|---:|---|---:|---:|---:|---:|---|",
    ]
    for row in results:
        coords = "NA" if row.get("target_x") is None else f"{row['target_x']:.4f}, {row['target_y']:.4f}"
        timing = "NA" if row.get("elapsed_seconds") is None else f"{row['elapsed_seconds']:.3f}"
        error = "NA" if row.get("coordinate_error") is None else f"{row['coordinate_error']:.5f}"
        tokens = f"{row.get('prompt_tokens') or 'NA'}/{row.get('eval_tokens') or 'NA'}"
        cost = "NA" if row.get("estimated_cost_usd") is None else f"USD {row['estimated_cost_usd']:.8f}"
        lines.append(f"| {row['provider']} | {row['model']} | {row['status']} | {timing} | "
                     f"{row.get('target_found') if row.get('target_found') is not None else 'NA'} | {coords} | "
                     f"{error} | {row.get('accurate') if row.get('accurate') is not None else 'NA'} | "
                     f"{tokens} | {cost} | {row.get('json_valid')}/{row.get('fields_complete')} |")
    lines += ["", "Cloud providers with missing API keys are recorded as skipped and are not called.", ""]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path

def main() -> int:
    parser = argparse.ArgumentParser(description="Compare vision providers on one fixed screenshot and prompt.")
    parser.add_argument("--output-dir", default=str(ROOT / "evidence"))
    parser.add_argument("--providers", default="all", help="Comma-separated provider names or all")
    args = parser.parse_args()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    image_bytes = make_test_image()
    screenshot = output_dir / "benchmark_compare_screenshot.png"
    screenshot.write_bytes(image_bytes)
    image_b64 = base64.b64encode(image_bytes).decode("ascii")
    image_sha = hashlib.sha256(image_bytes).hexdigest()
    prompt_sha = hashlib.sha256(PROMPT.encode("utf-8")).hexdigest()
    providers = all_providers()
    if args.providers.lower() != "all":
        wanted = {name.strip().lower() for name in args.providers.split(",")}
        available = {p.name.lower(): p for p in providers}
        unknown = wanted - available.keys()
        if unknown:
            parser.error(f"Unknown providers: {', '.join(sorted(unknown))}")
        providers = [available[name] for name in available if name in wanted]
    print(f"Screenshot: {screenshot}")
    print(f"Image SHA-256: {image_sha}")
    print(f"Prompt SHA-256: {prompt_sha}")
    results = []
    for provider in providers:
        print(f"Running {provider.name}...")
        row = provider.analyze(image_b64, PROMPT).to_dict()
        results.append(row)
        print(json.dumps(row, ensure_ascii=False))
    json_path, md_path = generate_report(results, image_sha, prompt_sha, output_dir)
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")
    return 0 if any(row["status"] == "ok" for row in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
