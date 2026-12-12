# Rules to Follow — Local QA Agent POC

**Audience:** Any developer or AI agent working on this project.  
**Style:** Very easy to understand, exact steps, real examples from the code.

---

## 1. Golden Safety Rules (Never Break)

| Rule | Why | Where it is in code |
|------|-----|---------------------|
| **Observe first, act only if asked** | Default mode must never click or change anything. | `agent.py` line 198 (`if not args.execute`), `desktop_probe.py` line 285 (`if args.execute`) |
| **Confidence floor** | Low-confidence guesses cause wrong clicks. | Android: `plan.confidence < 0.72` (agent.py line 186). Desktop: `valid_normalized_target()` (desktop_probe.py line 220; default confidence is set at line 250) |
| **Blocked targets** | Never buy, pay, delete, install, call, etc. | `is_high_risk()` in agent.py line 112, `BLOCKED_TARGET_WORDS` in desktop_probe.py line 39 |
| **Execution opt-in** | Must pass `--execute` to actually perform actions. | `argparse --execute` in both agent.py and desktop_probe.py |
| **Post-click verification** | After clicking, confirm the screen actually changed. | `desktop_probe.py` lines 297-303 (captures `after.jpg`, asks model to verify) |

---

## 2. Android Flow — `agent.py`

### Old Flow (what happens now)

```
Step 1: Capture screenshot via ADB screencap
Step 2: Dump UI hierarchy via uiautomator
Step 3: Extract elements with regex from XML
Step 4: Ask Qwen model for ONE action (JSON Plan)
Step 5: Print the plan to console
Step 6: Check confidence >= 0.72
Step 7: Check if target is high-risk (blocked words)
Step 8: If --execute is NOT set -> record "planned_only" and continue
Step 9: If --execute IS set -> perform tap/scroll/back/home/wait
Step 10: Write evidence/agent_trace.json
```

**Issue in old flow:**  
If `long_press` is planned, the code records `"blocked_unsupported"` and never actually does it (agent.py lines 208-209). The model can still plan it, but it is dead code.

---

### New Flow (proposed)

```
Step 1: Capture screenshot via ADB screencap
Step 2: Dump UI hierarchy via uiautomator
Step 3: Extract elements with regex from XML
Step 4: Ask Qwen model for ONE action (JSON Plan)
Step 5: Print the plan to console
Step 6: Check confidence >= 0.72
Step 7: Check if target is high-risk (blocked words)
Step 8: If --execute is NOT set -> record "planned_only" and continue
Step 9: If --execute IS set:
        - tap -> device.tap_text(target)
        - scroll -> device.scroll()
        - press_back -> device.press_back()
        - press_home -> device.press_home()
        - wait -> time.sleep(2)
        - long_press -> NOT SUPPORTED, record "blocked_unsupported"
        - complete/ask_user/stop -> break loop
Step 10: Write evidence/agent_trace.json
```

**How it fixes the issue:**  
Makes the supported/unsupported actions explicit. No hidden dead code. Any agent reading the flow knows exactly what `long_press` does (nothing).

---

## 3. Desktop Flow (`src/localqa/desktop_probe.py`)

### Current flow

```text
Step 1: Parse CLI args and create a unique RunSession.
Step 2: If --watch-seconds > 0:
        - Poll small grayscale frames at --poll-ms intervals.
        - Compare each frame with the previous frame.
        - Save a screenshot only when the mean pixel delta reaches the threshold.
        - Optionally ask Qwen about changed frames in the background.
        - Never click in watch mode.
Step 3: Otherwise, capture the screen and ask local Qwen for a strict JSON response.
Step 4: If --execute is set, allow a click only when:
        - target_found is true.
        - confidence is at least --min-confidence (default 0.85).
        - x and y are numeric normalized coordinates in [0, 1].
        - The target does not match the blocked-word list.
Step 5: Click, capture after.jpg, ask Qwen to verify the expected screen state.
Step 6: Save summary.json, events.jsonl, model_responses.jsonl, screenshots, and session.log.
```

### Coordinate rule

The model schema requests normalized coordinates. The click validator at `desktop_probe.py` line 220 accepts only values from 0 through 1; pixel coordinates are rejected and never converted.

## 4. Code Change Rules for Any Agent

| Rule | Example |
|------|---------|
| **One action per model call** | Never send a batch of actions. `agent.py` asks for exactly one `Plan`. |
| **JSON only from model** | Use `format: "json"` and validate with Pydantic or `json.loads()`. Never trust raw text. |
| **Screenshots are evidence** | Every run saves screenshots under `runs/<session_id>/screenshots/` or `evidence/`. |
| **Env vars override defaults** | `LOCALQA_MODEL` and `LOCALQA_OLLAMA_URL` in `desktop_probe.py`. Hardcode only in `agent.py`/`benchmark.py` for now — consider unifying. |
| **Windows-only click** | `click_normalized()` raises error if `os.name != "nt"`. Do not add Linux/Mac click without testing. |
| **Blocked words are shared logic** | Same list in `agent.py` and `desktop_probe.py`. If you add a word, add it to both. |

---

## 5. Example: Old vs New Flow Side-by-Side

### Example A — Android tap action

| | Old Flow | New Flow (proposed) |
|---|----------|---------------------|
| Model returns | `{"action": "tap", "target": "Settings", ...}` | Same |
| Confidence check | `if plan.confidence < 0.72: break` | Same |
| Risk check | `if is_high_risk(plan) and not args.allow_risky: break` | Same |
| Execute | `if not args.execute: continue` then `device.tap_text(target)` | Same |
| `long_press` | Records `"blocked_unsupported"`, silent dead path | Explicitly documented as unsupported |

### Example B -- Desktop click verification

| Check | Current behavior |
|---|---|
| Click condition | Block unless target is found and confidence meets the configured floor. |
| Coordinate check | Accept only numeric normalized coordinates from 0 through 1; reject pixel coordinates. |
| After click | Capture `after.jpg`, then ask the model to verify the expected screen state. |
| Verification result | `verified = bool(target_found) and confidence >= min_confidence`. |

---

## 6. How to Add a New Action (Android Example)

1. Add the action string to the `allowed` set in `Plan.validate_action` (agent.py line 30).
2. Add handling in `main()` under `if args.execute:` (around line 203).
3. Add the action to the prompt in `ask_model()` if the model should know about it (agent.py line 129).
4. Update `RULES_TO_FOLLOW.md` with the new flow example.

---

## 7. How to Add a New Blocked Word

1. Edit `risky_words` tuple in `is_high_risk()` (agent.py line 114).
2. Edit `BLOCKED_TARGET_WORDS` set in `desktop_probe.py` (line 39).
3. Keep both lists identical.

---

## 8. Folder Structure Rules

```
runs/<timestamp>_<uuid>/        # One folder per desktop probe run
  screenshots/
    before.jpg
    after.jpg
    change_001.jpg (if watch mode)
  events.jsonl
  model_responses.jsonl
  session.log
  summary.json

evidence/                        # Android agent + benchmark artifacts
  step_01.png ... step_12.png
  agent_trace.json
  benchmark_ui.png
  speed_benchmark.json
```

**Never commit** `runs/`, `evidence/`, `venv/`, or `*.pyc` (see `.gitignore`).

---

## 9. Quick Checklist Before Merging Any Change

- [ ] Safety: Did I keep the confidence floor?
- [ ] Safety: Did I keep `--execute` opt-in?
- [ ] Safety: Did I update both blocked-word lists?
- [ ] Evidence: Does the run still save screenshots + JSON trace?
- [ ] Docs: Did I update `RULES_TO_FOLLOW.md` if flow changed?
- [ ] Docs: Did I add a revision entry in `PROJECT_PLAN_AND_REVISIONS.md`?

---

*End of Rules document.*