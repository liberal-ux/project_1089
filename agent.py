import argparse
import base64
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

import requests
from pydantic import BaseModel, Field, field_validator


MODEL = "qwen2.5vl:3b"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"


class Plan(BaseModel):
    action: str
    target: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    success_condition: Optional[str] = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, value: str) -> str:
        aliases = {"click": "tap"}
        value = aliases.get(value, value)
        allowed = {"tap", "long_press", "scroll", "press_back", "press_home", "wait", "complete", "ask_user", "stop"}
        if value not in allowed:
            raise ValueError(f"Unsupported action: {value}")
        return value


class Device:
    def __init__(self, adb_path: Optional[str] = None) -> None:
        self.adb_path = adb_path or shutil.which("adb")
        if not self.adb_path:
            raise RuntimeError("ADB was not found. Install Android Platform Tools or pass --adb-path.")
        self._device = None

    def run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([self.adb_path, *args], capture_output=True, timeout=30)

    def devices(self) -> list[str]:
        result = self.run("devices", "-l")
        lines = result.stdout.decode("utf-8", "replace").splitlines()
        return [line.split()[0] for line in lines[1:] if line.strip() and "\tdevice" in line]

    def capture(self, png_path: Path) -> dict:
        result = self.run("exec-out", "screencap", "-p")
        if result.returncode != 0:
            raise RuntimeError(result.stderr.decode("utf-8", "replace") or "Screenshot failed")
        png_path.write_bytes(result.stdout)

        hierarchy = self.run("shell", "uiautomator", "dump", "/sdcard/ui.xml")
        if hierarchy.returncode != 0:
            return {"elements": [], "hierarchy": ""}
        xml_result = self.run("shell", "cat", "/sdcard/ui.xml")
        xml = xml_result.stdout.decode("utf-8", "replace")
        elements = extract_elements(xml)
        return {"elements": elements, "hierarchy": xml[:12000]}

    def tap_text(self, text: str) -> bool:
        import uiautomator2 as u2
        if not self._device:
            serials = self.devices()
            if not serials:
                raise RuntimeError("No authorized ADB device detected")
            self._device = u2.connect(serials[0])
        if self._device(text=text).exists(timeout=1):
            self._device(text=text).click()
            return True
        if self._device(description=text).exists(timeout=1):
            self._device(description=text).click()
            return True
        return False

    def press_back(self) -> None:
        self.run("shell", "input", "keyevent", "4")

    def press_home(self) -> None:
        self.run("shell", "input", "keyevent", "3")

    def scroll(self) -> None:
        import uiautomator2 as u2
        if not self._device:
            serials = self.devices()
            self._device = u2.connect(serials[0])
        self._device.swipe_ext("up", 0.6)


def extract_elements(xml: str) -> list[dict]:
    import re
    elements = []
    pattern = re.compile(r'<node[^>]*>', re.I)
    for tag in pattern.findall(xml):
        def attr(name: str) -> str:
            match = re.search(rf'{name}="([^"]*)"', tag)
            return match.group(1) if match else ""
        text = attr("text")
        description = attr("content-desc")
        clickable = attr("clickable") == "true"
        enabled = attr("enabled") != "false"
        bounds = attr("bounds")
        if (text or description) and enabled:
            elements.append({"text": text, "description": description, "clickable": clickable, "bounds": bounds})
    return elements[:120]


def is_high_risk(plan: Plan) -> bool:
    target = (plan.target or "").lower()
    risky_words = ("buy", "purchase", "pay", "send", "delete", "remove", "uninstall", "install", "confirm", "allow", "grant", "post", "call", "download")
    return any(word in target for word in risky_words)


def encode_image(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def ask_model(goal: str, screen: dict, image_path: Path, history: list[dict]) -> Plan:
    elements = screen["elements"][:50]
    prompt = (
        "You are a safe mobile UI testing agent. Do not think at length. "
        "Goal: " + goal + "\n"
        "Visible clickable elements: " + json.dumps(elements, ensure_ascii=False)[:9000] + "\n"
        "Recent actions: " + json.dumps(history[-5:], ensure_ascii=False) + "\n"
        "Choose exactly one action. Allowed actions: tap, long_press, scroll, press_back, press_home, wait, complete, ask_user, stop. "
        "Never type text, enter passwords, approve purchases, or make calls. "
        "Only tap text or description that is present in the visible elements. "
        "Return only valid JSON with keys action, target, confidence, reason, success_condition."
    )
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt, "images": [encode_image(image_path)]}],
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0.0, "num_predict": 180, "top_p": 0.9},
        },
        timeout=180,
    )
    response.raise_for_status()
    content = response.json()["message"]["content"]
    try:
        return Plan.model_validate_json(content)
    except Exception as exc:
        raise RuntimeError(f"Model returned invalid JSON: {content!r}") from exc


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal", required=True)
    parser.add_argument("--max-steps", type=int, default=12)
    parser.add_argument("--adb-path")
    parser.add_argument("--execute", action="store_true", help="Execute low-risk planned actions")
    parser.add_argument("--allow-risky", action="store_true", help="Allow approval-required action targets")
    args = parser.parse_args()

    evidence = Path("evidence")
    evidence.mkdir(parents=True, exist_ok=True)
    device = Device(args.adb_path)
    serials = device.devices()
    if not serials:
        raise RuntimeError("No authorized ADB device found")

    history: list[dict] = []
    for step in range(1, args.max_steps + 1):
        started = time.perf_counter()
        screenshot = evidence / f"step_{step:02d}.png"
        screen = device.capture(screenshot)
        plan = ask_model(args.goal, screen, screenshot, history)
        elapsed = time.perf_counter() - started

        record = {"step": step, "action": plan.action, "target": plan.target, "confidence": plan.confidence,
                  "reason": plan.reason, "elapsed_seconds": round(elapsed, 3), "screenshot": str(screenshot)}
        print(json.dumps(record, ensure_ascii=False))

        if plan.action in {"complete", "ask_user", "stop"}:
            history.append(record)
            break

        if plan.confidence < 0.72:
            record["result"] = "blocked_low_confidence"
            history.append(record)
            print(json.dumps({"status": "stopped", "reason": "Confidence is below 0.72"}))
            break

        if is_high_risk(plan) and not args.allow_risky:
            record["result"] = "blocked_requires_confirmation"
            history.append(record)
            print(json.dumps({"status": "paused", "reason": "Approval-required target", "target": plan.target}))
            break

        if not args.execute:
            record["result"] = "planned_only"
            history.append(record)
            continue

        if plan.action == "tap":
            if not plan.target or not device.tap_text(plan.target):
                record["result"] = "target_not_found"
            else:
                record["result"] = "executed"
        elif plan.action == "long_press":
            record["result"] = "blocked_unsupported"
        elif plan.action == "scroll":
            device.scroll()
            record["result"] = "executed"
        elif plan.action == "press_back":
            device.press_back()
            record["result"] = "executed"
        elif plan.action == "press_home":
            device.press_home()
            record["result"] = "executed"
        elif plan.action == "wait":
            time.sleep(2)
            record["result"] = "executed"
        history.append(record)

    (evidence / "agent_trace.json").write_text(json.dumps(history, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
