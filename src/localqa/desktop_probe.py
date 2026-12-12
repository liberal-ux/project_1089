from __future__ import annotations

import argparse
import base64
import ctypes
import json
import io
import logging
import os
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import requests
from PIL import Image, ImageChops, ImageGrab, ImageStat

MODEL = os.environ.get("LOCALQA_MODEL", "qwen2.5vl:3b")
OLLAMA_URL = os.environ.get("LOCALQA_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MAX_IMAGE = (768, 768)
MAX_OUTPUT_TOKENS = 512
THINK_MODE = False
VISION_SCHEMA = {
    "type": "object",
    "properties": {
        "screen_summary": {"type": "string", "maxLength": 100},
        "visible_elements": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {"label": {"type": "string", "maxLength": 32}, "x": {"type": "number", "minimum": 0, "maximum": 1}, "y": {"type": "number", "minimum": 0, "maximum": 1}}, "required": ["label", "x", "y"], "additionalProperties": False}},
        "target_found": {"type": "boolean"},
        "target_x": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "target_y": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string", "maxLength": 64},
    },
    "required": ["screen_summary", "visible_elements", "target_found", "target_x", "target_y", "confidence", "reason"],
    "additionalProperties": False,
}
BLOCKED_TARGET_WORDS = {"buy", "purchase", "pay", "send", "delete", "remove", "uninstall", "install", "confirm", "allow", "grant", "post", "call", "download", "submit"}
ROOT = Path(__file__).resolve().parents[2]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class RunSession:
    def __init__(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.session_id = f"{stamp}_{uuid4().hex[:8]}"
        self.path = ROOT / "runs" / self.session_id
        (self.path / "screenshots").mkdir(parents=True, exist_ok=False)
        self.started_at = utc_now()
        self.events_path = self.path / "events.jsonl"
        self.logger = logging.getLogger(f"localqa.{self.session_id}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(self.path / "session.log", encoding="utf-8")):
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
        self.event("session_started", {"session_id": self.session_id})

    def event(self, name: str, data: dict) -> None:
        record = {"time": utc_now(), "event": name, "data": data}
        with self.events_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def finish(self, status: str, details: dict) -> None:
        ended_at = utc_now()
        summary = {"session_id": self.session_id, "started_at": self.started_at, "finished_at": ended_at,
                   "duration_seconds": round((datetime.fromisoformat(ended_at) - datetime.fromisoformat(self.started_at)).total_seconds(), 3),
                   "status": status, "artifacts": ["session.log", "events.jsonl", "model_responses.jsonl", "summary.json", "screenshots/"], **details}
        (self.path / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        self.logger.info("session_finished status=%s artifacts=%s", status, self.path)
        for handler in list(self.logger.handlers):
            handler.flush()
            handler.close()
            self.logger.removeHandler(handler)


def capture(path: Path) -> tuple[tuple[int, int], tuple[int, int], bytes]:
    image = ImageGrab.grab().convert("RGB")
    screen_size = image.size
    image.thumbnail(MAX_IMAGE, Image.Resampling.LANCZOS)
    image_size = image.size
    image.save(path, format="JPEG", quality=72, optimize=True)
    return screen_size, image_size, path.read_bytes()


def ask_vision(image_bytes: bytes, goal: str, target: str | None = None, verify_after: str | None = None, response_log: Path | None = None, phase: str = "planning") -> tuple[dict, float, dict]:
    if verify_after:
        request = f"Compare this screenshot with the expected result of clicking {verify_after!r}. Set target_found=true only if the resulting screen state is visible; the control merely remaining visible is not enough. Expected result: {goal}"
    elif target:
        request = f"Locate only this exact visible control: {target!r}. If it is absent, set target_found=false and target coordinates to null. Return its center as normalized fractions 0..1, never pixels. Report current visible facts; do not echo or assume the requested action."
    else:
        request = f"Summarize only what is currently visible in at most 12 words. List at most three visible controls with normalized center coordinates 0..1. Do not infer hidden state or claim an action occurred. Context: {goal}"
    schema = '{"screen_summary":"short summary","visible_elements":[{"label":"short label","x":0.5,"y":0.5}],"target_found":false,"target_x":null,"target_y":null,"confidence":0.0,"reason":"short reason"}'
    prompt = (
        "You are a visual observer. The screenshot pixels are the only evidence about current screen state; user context is not evidence. Return one compact JSON object only, no markdown or extra text. "
        "Use no more than 3 visible elements. Coordinates must be normalized fractions from 0.0 to 1.0, never pixels. "
        "If no target was requested, target_found=false and target_x/target_y=null. If requested but not clearly visible, do the same. "
        "Keep screen_summary under 12 words and reason under 8 words. Required shape: " + schema + "\n" + request
    )
    started = time.perf_counter()
    response = requests.post(OLLAMA_URL, json={
        "model": MODEL, "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(image_bytes).decode("ascii")]}],
        "stream": False, "think": THINK_MODE, "format": VISION_SCHEMA,
        "options": {"temperature": 0.0, "num_predict": MAX_OUTPUT_TOKENS},
    }, timeout=180)
    elapsed = time.perf_counter() - started
    response.raise_for_status()
    payload = response.json()
    text = payload.get("message", {}).get("content", "")
    stats = {key: payload.get(key) for key in ("prompt_eval_count", "eval_count", "load_duration", "prompt_eval_duration", "eval_duration", "total_duration")}
    if response_log:
        with response_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"phase": phase, "think": THINK_MODE, "num_predict": MAX_OUTPUT_TOKENS, "elapsed_seconds": round(elapsed, 3), "model_stats": stats, "response": text}, ensure_ascii=False) + "\n")
    try:
        result = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Model returned invalid JSON (raw response saved to {response_log}): {text!r}") from exc
    if not isinstance(result.get("screen_summary"), str):
        raise ValueError("Model result is missing screen_summary")
    return result, elapsed, stats



def _encode_frame(image: Image.Image, path: Path | None = None) -> bytes:
    scaled = image.copy()
    scaled.thumbnail(MAX_IMAGE, Image.Resampling.LANCZOS)
    output = io.BytesIO()
    scaled.save(output, format="JPEG", quality=68, optimize=False)
    data = output.getvalue()
    if path:
        path.write_bytes(data)
    return data


def _model_event_result(future: Future, session: RunSession, change_id: int) -> None:
    try:
        plan, elapsed, stats = future.result()
        session.event("model_observation", {"change_id": change_id, "elapsed_seconds": round(elapsed, 3), "model_stats": stats, "plan": plan})
        session.logger.info("model_event_done change_id=%s elapsed=%.3fs summary=%s", change_id, elapsed, plan.get("screen_summary"))
    except Exception as exc:
        session.event("model_observation_error", {"change_id": change_id, "error": f"{type(exc).__name__}: {exc}"})
        session.logger.exception("model_event_failed change_id=%s", change_id)


def fast_watch(session: RunSession, seconds: float, poll_ms: int, threshold: float, model_on_change: bool, goal: str) -> dict:
    """Poll cheaply, save meaningful visual changes, and optionally analyze them asynchronously."""
    started = time.perf_counter()
    first = ImageGrab.grab().convert("RGB")
    screen_size = first.size
    previous = first.resize((96, 54), Image.Resampling.BILINEAR).convert("L")
    first_path = session.path / "screenshots" / "initial.jpg"
    _encode_frame(first, first_path)
    capture_ms: list[float] = []
    frame_count = 1
    change_count = 0
    model_calls = 0
    pending: Future | None = None
    pending_change = 0
    last_model_at = 0.0
    executor = ThreadPoolExecutor(max_workers=1) if model_on_change else None
    session.event("watch_started", {"screen_size": screen_size, "watch_seconds": seconds, "poll_ms": poll_ms, "change_threshold": threshold, "model_on_change": model_on_change, "screenshot": str(first_path)})
    session.logger.info("watch_started screen=%sx%s poll_ms=%s threshold=%.3f model_on_change=%s", *screen_size, poll_ms, threshold, model_on_change)
    try:
        while time.perf_counter() - started < seconds:
            cycle_started = time.perf_counter()
            capture_started = time.perf_counter()
            current = ImageGrab.grab().convert("RGB")
            capture_ms.append((time.perf_counter() - capture_started) * 1000)
            small = current.resize((96, 54), Image.Resampling.BILINEAR).convert("L")
            difference = ImageChops.difference(previous, small)
            change_score = ImageStat.Stat(difference).mean[0] / 255.0
            frame_count += 1
            if change_score >= threshold:
                change_count += 1
                change_id = change_count
                image_path = session.path / "screenshots" / f"change_{change_id:03d}.jpg"
                image_bytes = _encode_frame(current, image_path)
                session.event("screen_changed", {"change_id": change_id, "mean_pixel_delta": round(change_score, 5), "screenshot": str(image_path)})
                session.logger.info("screen_changed id=%s delta=%.4f screenshot=%s", change_id, change_score, image_path)
                if executor and (pending is None or pending.done()) and time.perf_counter() - last_model_at >= 5.0:
                    if pending is not None:
                        _model_event_result(pending, session, pending_change)
                    pending_change = change_id
                    pending = executor.submit(ask_vision, image_bytes, goal, None, None, session.path / "model_responses.jsonl", f"change_{change_id:03d}")
                    model_calls += 1
                    last_model_at = time.perf_counter()
                    session.logger.info("model_event_started change_id=%s", change_id)
            if pending is not None and pending.done():
                _model_event_result(pending, session, pending_change)
                pending = None
            previous = small
            remaining = poll_ms / 1000.0 - (time.perf_counter() - cycle_started)
            if remaining > 0:
                time.sleep(remaining)
    finally:
        if executor:
            if pending is not None:
                session.logger.info("waiting_for_final_model_event change_id=%s", pending_change)
                _model_event_result(pending, session, pending_change)
            executor.shutdown(wait=True)
    elapsed = time.perf_counter() - started
    ordered = sorted(capture_ms)
    metrics = {
        "watch_seconds": round(elapsed, 3), "frames": frame_count, "capture_fps": round(frame_count / elapsed, 2) if elapsed else 0,
        "capture_ms_avg": round(sum(capture_ms) / len(capture_ms), 2) if capture_ms else 0,
        "capture_ms_p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 2) if ordered else 0,
        "visual_changes": change_count, "model_calls": model_calls, "initial_screenshot": str(first_path),
    }
    session.event("watch_finished", metrics)
    session.logger.info("watch_finished frames=%s fps=%.2f capture_ms_avg=%.2f changes=%s model_calls=%s", frame_count, metrics["capture_fps"], metrics["capture_ms_avg"], change_count, model_calls)
    return metrics



def valid_normalized_target(plan: dict, min_confidence: float) -> bool:
    """Accept only confident targets with numeric normalized coordinates in [0, 1]."""
    confidence = plan.get("confidence")
    x, y = plan.get("target_x"), plan.get("target_y")
    return (
        plan.get("target_found") is True
        and isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
        and confidence >= min_confidence
        and isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1
        and isinstance(y, (int, float)) and not isinstance(y, bool) and 0 <= y <= 1
    )


def get_windows_screen_size() -> tuple[int, int]:
    """Get actual Windows screen dimensions (accounts for display scaling)."""
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def click_normalized(x: float, y: float, screen_size: tuple[int, int]) -> tuple[int, int]:
    """Click at normalized coordinates using Windows actual screen dimensions.

    Returns the actual pixel coordinates clicked for verification.

    WARNING: Windows may block simulated mouse input (UIPI). If clicks produce
    no visible change, run PowerShell as Administrator.
    """
    if os.name != "nt":
        raise RuntimeError("Desktop clicking is currently supported only on Windows")

    # Use Windows API dimensions, not ImageGrab dimensions (scaling mismatch)
    win_width, win_height = get_windows_screen_size()
    click_x = round(x * win_width)
    click_y = round(y * win_height)

    user32 = ctypes.windll.user32
    if not user32.SetCursorPos(click_x, click_y):
        raise RuntimeError("Could not position mouse cursor")
    time.sleep(0.1)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # left up
    return click_x, click_y


def main() -> int:
    parser = argparse.ArgumentParser(description="Observe a desktop screen with local Qwen; clicks require an explicit target and --execute.")
    parser.add_argument("--goal", default="Describe the current screen and identify visible UI controls.")
    parser.add_argument("--target", help="Exact visible control to locate for an optional click")
    parser.add_argument("--execute", action="store_true", help="Click the named target only when confidence is at least 0.85")
    parser.add_argument("--min-confidence", type=float, default=0.85)
    parser.add_argument("--max-steps", type=int, default=1, help="Maximum number of observe→plan→act cycles (1 = one-shot observation)")
    parser.add_argument("--watch-seconds", type=float, default=0, help="Poll the screen and record changed frames for this many seconds")
    parser.add_argument("--poll-ms", type=int, default=150, help="Fast-watch polling interval")
    parser.add_argument("--change-threshold", type=float, default=0.05, help="Mean grayscale pixel delta needed to record a change (0-1)")
    parser.add_argument("--model-on-change", action="store_true", help="Ask local Qwen about changed frames in the background")
    args = parser.parse_args()
    if args.execute and not args.target:
        parser.error("--execute requires --target")
    if args.watch_seconds < 0 or args.poll_ms < 10 or not 0 <= args.change_threshold <= 1:
        parser.error("watch duration must be nonnegative, poll interval at least 10ms, and threshold between 0 and 1")
    if args.watch_seconds and args.execute:
        parser.error("fast watch is observation-only; use one-shot mode for an explicit target click")
    if args.target and any(word in args.target.lower() for word in BLOCKED_TARGET_WORDS):
        parser.error("This target is blocked by the local safety policy")
    if args.max_steps < 1:
        parser.error("--max-steps must be at least 1")

    if args.execute:
        print("WARNING: Windows may block simulated clicks (UIPI). "
              "If clicks produce no visible change, run PowerShell as Administrator.")

    session = RunSession()
    status = "ok"
    result_details: dict = {}
    history: list[dict] = []
    try:
        session.logger.info("session_id=%s model=%s think=%s num_predict=%s goal=%s max_steps=%s", session.session_id, MODEL, THINK_MODE, MAX_OUTPUT_TOKENS, args.goal, args.max_steps)
        if args.watch_seconds:
            result_details = {"model": MODEL, "think": THINK_MODE, "change_threshold": args.change_threshold, **fast_watch(session, args.watch_seconds, args.poll_ms, args.change_threshold, args.model_on_change, args.goal)}
            print(json.dumps({"session_id": session.session_id, "session_path": str(session.path), "status": "ok", **result_details}, ensure_ascii=False))
            return 0
        step = 0
        while step < args.max_steps:
            step += 1
            step_started = time.perf_counter()
            screenshot_path = session.path / "screenshots" / f"step_{step:02d}.jpg"
            capture_started = time.perf_counter()
            screen_size, image_size, image_bytes = capture(screenshot_path)
            capture_seconds = time.perf_counter() - capture_started
            session.event("observed", {"step": step, "screen_size": screen_size, "image_size": image_size, "image_bytes": len(image_bytes), "capture_seconds": round(capture_seconds, 3), "screenshot": str(screenshot_path)})
            session.logger.info("step=%s capture_done size=%sx%s bytes=%s elapsed=%.3fs", step, *screen_size, len(image_bytes), capture_seconds)
            plan, model_seconds, model_stats = ask_vision(image_bytes, args.goal, args.target if step == 1 else None, response_log=session.path / "model_responses.jsonl", phase=f"planning_step_{step}")
            session.event("planned", {"step": step, "plan": plan, "model_seconds": round(model_seconds, 3), "model_stats": model_stats})
            session.logger.info("step=%s model_done elapsed=%.3fs tokens=%s summary=%s", step, model_seconds, model_stats.get("eval_count"), plan.get("screen_summary"))

            record = {
                "step": step,
                "action": "observe",
                "target": args.target,
                "confidence": plan.get("confidence", 0.0),
                "reason": plan.get("reason", ""),
                "elapsed_seconds": round(time.perf_counter() - step_started, 3),
                "screenshot": str(screenshot_path),
                "qwen_accuracy": "pending",
            }
            history.append(record)

            result_details.update({
                "model": MODEL,
                "screen_size": screen_size,
                "capture_seconds": round(capture_seconds, 3),
                "model_seconds": round(model_seconds, 3),
                "model_stats": model_stats,
                "plan": plan,
                "screenshot_before": str(screenshot_path),
                "qwen_accuracy": "pending",
            })

            if plan.get("target_found") is False and step == args.max_steps:
                session.logger.info("step=%s observation_complete", step)
                break

            if args.execute and plan.get("target_found") and isinstance(plan.get("target_x"), (int, float)) and isinstance(plan.get("target_y"), (int, float)):
                x, y = float(plan["target_x"]), float(plan["target_y"])
                if not valid_normalized_target(plan, args.min_confidence):
                    record["result"] = "blocked_uncertain_target"
                    status = "blocked_uncertain_target"
                    session.logger.warning("step=%s click_blocked confidence=%s target_found=%s", step, plan.get("confidence"), plan.get("target_found"))
                    break
                confidence = float(plan["confidence"])
                click_x, click_y = click_normalized(x, y, screen_size)
                session.event("executed", {"step": step, "action": "click", "target": args.target, "x": x, "y": y, "click_x": click_x, "click_y": click_y, "confidence": confidence})
                session.logger.info("step=%s click_executed target=%s confidence=%.3f normalized=(%.4f,%.4f) pixels=(%d,%d)", step, args.target, confidence, x, y, click_x, click_y)
                time.sleep(1.0)
                after_path = session.path / "screenshots" / f"after_{step:02d}.jpg"
                after_size, _, after_bytes = capture(after_path)

                # Pixel delta check: did the screen actually change after click?
                before_img = Image.open(screenshot_path).convert("L").resize((96, 54))
                after_img = Image.open(after_path).convert("L").resize((96, 54))
                diff = ImageChops.difference(before_img, after_img)
                pixel_delta = ImageStat.Stat(diff).mean[0] / 255.0
                session.event("click_pixel_delta", {"step": step, "pixel_delta": round(pixel_delta, 5), "screen_changed": pixel_delta > 0.02})
                session.logger.info("step=%s click_pixel_delta=%.5f screen_changed=%s", step, pixel_delta, pixel_delta > 0.02)

                verification, verify_seconds, verify_stats = ask_vision(after_bytes, "Check whether the expected result appeared after the click.", verify_after=args.target, response_log=session.path / "model_responses.jsonl", phase=f"verification_step_{step}")
                verified = bool(verification.get("target_found")) and float(verification.get("confidence", 0.0)) >= args.min_confidence
                session.event("verified", {"step": step, "verified": verified, "verification": verification, "model_seconds": round(verify_seconds, 3), "model_stats": verify_stats, "screenshot": str(after_path)})
                session.logger.info("step=%s verification_done verified=%s elapsed=%.3fs reason=%s", step, verified, verify_seconds, verification.get("reason"))
                record["result"] = "executed"
                record["verified"] = verified
                record["verification"] = verification
                result_details.update({"screenshot_after": str(after_path), "verification": verification, "verification_seconds": round(verify_seconds, 3), "verified": verified})
                if verified:
                    session.logger.info("step=%s goal_verified", step)
                    status = "goal_verified"
                    break
                else:
                    status = "verification_uncertain"
                    session.logger.warning("step=%s verification_uncertain", step)
            elif args.execute:
                record["result"] = "no_target_to_click"
                session.logger.info("step=%s no_target_to_click", step)
            if step < args.max_steps:
                time.sleep(1.0)

        print(json.dumps({"session_id": session.session_id, "session_path": str(session.path), "status": status, "steps": history, **result_details}, ensure_ascii=False))
        return 0 if status in ("ok", "goal_verified") else 2
    except Exception as exc:
        status = "error"
        session.logger.exception("run_failed error=%s", exc)
        result_details["error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps({"session_id": session.session_id, "session_path": str(session.path), "status": status, **result_details}, ensure_ascii=False))
        return 1
    finally:
        session.finish(status, result_details)


if __name__ == "__main__":
    raise SystemExit(main())
