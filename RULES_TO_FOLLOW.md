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
        - complete/ask_user/stop -> break loop
Step 10: Write evidence/agent_trace.json
```

**How it fixes the issue:**  
Removed `long_press` from the allowed actions set and the model prompt. The Pydantic validator now rejects it, so the model can never plan it. No dead code remains in the execution path.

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
Step 3: Otherwise, loop up to --max-steps times:
        - Capture the screen (step_NN.jpg).
        - Ask local Qwen for a strict JSON response (plan).
        - Record qwen_accuracy = "pending" for you to verify.
        - If --execute and target found and coordinates valid (0-1):
            * Click via ctypes (Windows only).
            * Capture after_NN.jpg.
            * Ask Qwen to verify the click worked.
            * If verified -> status = "goal_verified", stop.
        - Sleep 1 second, then next step.
Step 4: Save summary.json, events.jsonl, model_responses.jsonl, screenshots, session.log.
        Output includes "steps" array with all step records and qwen_accuracy per step.
```

### Coordinate rule

The model schema requests normalized coordinates. The click validator at `desktop_probe.py` line 220 accepts only values from 0 through 1; pixel coordinates are rejected and never converted.

### Accuracy check

Every step records `"qwen_accuracy": "pending"` in the output JSON. After each run, open `runs/<session_id>/screenshots/step_NN.jpg` and compare with the model's `screen_summary` and `visible_elements`. Mark `"qwen_accuracy"` as `"correct"` or `"incorrect"` in your records. This feedback loop tells you how to improve the prompt or confidence floor.

## 4. Code Change Rules for Any Agent

| Rule | Example |
|------|---------|
| **One action per model call** | Never send a batch of actions. `agent.py` asks for exactly one `Plan`. |
| **JSON only from model** | Use `format: "json"` and validate with Pydantic or `json.loads()`. Never trust raw text. |
| **Screenshots are evidence** | Every run saves screenshots under `runs/<session_id>/screenshots/` or `evidence/`. |
| **Env vars override defaults** | `LOCALQA_MODEL` and `LOCALQA_OLLAMA_URL` in `desktop_probe.py`. Hardcode only in `agent.py`/`benchmark.py` for now — consider unifying. |
| **Windows-only click** | `click_normalized()` raises error if `os.name != "nt"`. Do not add Linux/Mac click without testing. |
| **Click may be blocked** | Windows UIPI can block simulated mouse input. If clicks produce no visible change, run PowerShell as Administrator. Warning is printed when `--execute` is used. Use `run_as_admin.ps1` wrapper for auto-elevation. |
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
| `long_press` | Not in allowed actions; Pydantic validator rejects it | Not in allowed actions; Pydantic validator rejects it |

### Example B — Desktop click verification

| Check | Current behavior |
|---|---|
| Click condition | Block unless target is found and confidence meets the configured floor. |
| Coordinate check | Accept only numeric normalized coordinates from 0 through 1; reject pixel coordinates. |
| Continuous loop | `--max-steps N` runs observe→plan→act up to N times, stops on `goal_verified`. |
| After click | Capture `after_NN.jpg`, then ask the model to verify the expected screen state. |
| Accuracy tracking | Every step records `qwen_accuracy = "pending"`; mark correct/incorrect after reviewing screenshot. |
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
- [ ] **Rules followed 100%**: Did I check and follow every rule in this document without exception?
- [ ] **Git push**: Did the user explicitly ask me to push to GitHub? If no, do NOT push.

---

## 10. Git Rules (Strict)

| Rule | Requirement |
|------|-------------|
| **Never push unless asked** | Do not run `git push`, `git push origin`, or any push command unless the user explicitly says "push to GitHub" or "publish". |
| **Follow rules 100%** | Every rule in this document applies to every change, every time. No exceptions, no shortcuts, no "just this once". |
| **Check before acting** | Before making any code change, read `RULES_TO_FOLLOW.md` and confirm compliance with all safety, documentation, and evidence rules. |

---

## 11. Running as Administrator (Required for Clicks)

Windows blocks simulated mouse input from non-elevated processes (UIPI security). To make clicks actually work:

### Method 1: Auto-elevating wrapper (recommended)
```powershell
.\run_as_admin.ps1 --goal "start play" --target "Play" --execute --max-steps 5
```
The wrapper checks for admin rights and re-launches elevated automatically if needed.

### Method 2: Manual PowerShell as Admin
1. Press `Win + S`, type **PowerShell**
2. Right-click → **Run as Administrator**
3. Navigate to project and run normally

### How to verify admin status
In PowerShell:
```powershell
([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
```
Returns `True` if elevated, `False` if not.

## 12. Multi-Provider Vision Benchmark

- Run `benchmark_compare.py` against the same generated screenshot and exact prompt for every selected provider.
- The benchmark is an offline synthetic screen test; it does not capture or interact with the user's desktop or phone.
- Cloud providers run only when their API key environment variable is set. Missing keys are recorded as `skipped`.
- Save the screenshot and reports under `evidence/benchmark_compare/` (or the explicitly selected output directory).
- Compare latency, JSON validity, required fields, normalized coordinate accuracy, token usage, and estimated cost. Treat missing usage as unknown, not zero.
- Run with `--providers all` for the full comparison, or a comma-separated provider list for a subset.

---

*End of Rules document.*
