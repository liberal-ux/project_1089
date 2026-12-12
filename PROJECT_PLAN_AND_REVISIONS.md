# Project Plan & Revision History — Local QA Agent POC

**Purpose:** A living document so any agent (or human) can pick up work at any point, understand what was decided, why, and what comes next.  
**Location:** `d:\projects\project_1089\PROJECT_PLAN_AND_REVISIONS.md`

---

## Current Overall Plan

| Phase | Goal | Status | Key Files |
|-------|------|--------|-----------|
| Phase 1 | Android ADB agent prototype (`agent.py`) | Complete | `agent.py` |
| Phase 2 | Desktop screen probe with observation + optional click | Complete | `src/localqa/desktop_probe.py`, `desktop_probe.py` |
| Phase 3 | Speed benchmarking of local VLM | Complete | `benchmark.py` |
| Phase 4 | Documentation & handoff readiness | In Progress | `RULES_TO_FOLLOW.md`, this file |
| Phase 5 | Code cleanup & safety hardening | Planned | All source files |
| Phase 6 | Multi-provider vision benchmark | In Progress | `benchmark_compare.py`, `src/localqa/benchmarking/` |

---

## Revision History

### Revision 11 — 2026-12-12 15:20 UTC
**What:** Added a shared-image, shared-prompt vision benchmark for Ollama, Groq, Cerebras, Gemini, and OpenRouter, with JSON/Markdown reporting.
**Why:** Compare provider speed, coordinate accuracy, response shape, token use, and estimated cost on the same deterministic target screen.
**Evidence:** `benchmark_compare.py`; provider adapters in `src/localqa/benchmarking/providers/`; output in `evidence/benchmark_compare/`.
**Next:** Run locally, then set authorized provider keys to compare cloud results.

### Revision 1 — 2026-12-12 07:17 UTC
**What:** Initial project structure created. Android agent (`agent.py`) and desktop probe (`desktop_probe.py`) implemented.  
**Why:** Build a local-first UI testing POC using Qwen2.5-VL via Ollama, with ADB for Android and ImageGrab/ctypes for Windows desktop.  
**Evidence:** Two run directories exist under `runs/` with session logs, events, and summaries.  
**Next:** Add benchmark script and documentation.

### Revision 2 — 2026-12-12 07:25 UTC
**What:** Added `benchmark.py` for measuring VLM response latency and token usage.  
**Why:** Need quantitative data on how fast the local model responds, to decide if real-time automation is feasible.  
**Evidence:** `evidence/speed_benchmark.json` and `evidence/benchmark_ui.png` created.  
**Next:** Write documentation so new agents can understand the flows.

### Revision 3 — 2026-12-12 07:35 UTC
**What:** Added `README.md` with usage instructions for both Android and desktop paths.  
**Why:** Onboarding document needed for anyone running the POC.  
**Evidence:** README contains example PowerShell commands for desktop probe and Android agent.  
**Next:** Create explicit rules doc and revision plan for handoff.

### Revision 4 — 2026-12-12 07:38 UTC
**What:** Created `RULES_TO_FOLLOW.md` and `PROJECT_PLAN_AND_REVISIONS.md`.  
**Why:** Any agent must be able to pick up work without re-reading all source code. Rules must be simple, with old vs new flow examples.  
**Evidence:** This document and `RULES_TO_FOLLOW.md`.  
**Next:** Phase 5 — code cleanup and safety hardening (see below).


### Revision 6 — 2026-12-12 08:45 UTC
**What:** Completed Phase 5 step 5.1: removed dead `long_press` execution path from Android agent.
**Why:** `long_press` was in the allowed actions set but never actually executed — it was dead code. Removing it prevents the model from planning an unsupported action and eliminates the dead branch.
**Evidence:** `agent.py` line 30 (removed from `allowed` set), line 129 (removed from model prompt), removed `elif plan.action == "long_press"` branch. Verified Pydantic validator rejects `long_press` as an unsupported action.
**Next:** Phase 5 step 5.3 — centralize blocked-word list into one shared module.

---

### Revision 6 — 2026-12-12 08:45 UTC
**What:** Completed Phase 5 step 5.1: removed dead `long_press` execution path from Android agent.
**Why:** `long_press` was in the allowed actions set but never actually executed — it was dead code. Removing it prevents the model from planning an unsupported action and eliminates the dead branch.
**Evidence:** `agent.py` line 30 (removed from `allowed` set), line 129 (removed from model prompt), removed `elif plan.action == "long_press"` branch. Verified Pydantic validator rejects `long_press` as an unsupported action.
**Next:** Phase 5 step 5.3 — centralize blocked-word list into one shared module.

---

### Revision 7 — 2026-12-12 08:50 UTC
**What:** Added strict Git and rules-following rules to `RULES_TO_FOLLOW.md`.
**Why:** User requires that (1) code is never pushed to GitHub unless explicitly requested, and (2) all rules in `RULES_TO_FOLLOW.md` are followed 100% of the time with no exceptions.
**Evidence:** New Section 10 "Git Rules (Strict)" added to `RULES_TO_FOLLOW.md`; checklist items added to Section 9.
**Next:** Phase 5 step 5.3 — centralize blocked-word list into one shared module.

---

### Revision 8 — 2026-12-12 09:00 UTC
**What:** Added continuous interaction loop + accuracy tracking to desktop probe.
**Why:** User wants Qwen to make decisions and interact with screens continuously, and wants to check Qwen's accuracy every time to improve the system.
**Evidence:**
- `desktop_probe.py`: Added `--max-steps` argument (line 251), validation (line 265-266), `history` list, while loop (lines 278-353), `qwen_accuracy` field per step, per-step screenshots (`step_NN.jpg`), per-step after screenshots (`after_NN.jpg`), and `steps` array in output.
- `RULES_TO_FOLLOW.md`: Updated Section 3 desktop flow, added Section "Accuracy check", updated Example B table.
**Next:** Test the continuous loop with `--max-steps 3 --execute` (requires a visible target on screen). Mark 5.2 complete, move to 5.3.

---

### Revision 9 — 2026-12-12 09:15 UTC
**What:** Fixed desktop click coordinate mapping and added click failure warnings.
**Why:** Clicks were not working because ImageGrab reports 1920×1080 while Windows API uses 1280×720 (display scaling mismatch). Normalized coordinates were being mapped to wrong physical pixels. Also, Windows UIPI blocks simulated mouse input from non-elevated processes.
**Evidence:**
- `desktop_probe.py`: Added `get_windows_screen_size()` using `GetSystemMetrics` (lines 233-236), fixed `click_normalized()` to use Windows dimensions (lines 239-258), added UIPI warning when `--execute` is used (lines 287-289), added pixel-delta verification after clicks (lines 350-356).
- `RULES_TO_FOLLOW.md`: Added click limitation rule.
**Next:** Test click by running PowerShell as Administrator, then continue with Phase 5 step 5.3 (centralize blocked-word list).

---

### Revision 10 — 2026-12-12 09:25 UTC
**What:** Added auto-elevating `run_as_admin.ps1` wrapper and documented admin requirement for clicks.
**Why:** Windows UIPI blocks simulated mouse input from non-elevated processes. Users need an easy way to run with admin rights so clicks actually work.
**Evidence:**
- Created `run_as_admin.ps1` — auto-elevates PowerShell if not running as Administrator
- `RULES_TO_FOLLOW.md`: Added Section 11 "Running as Administrator (Required for Clicks)" with wrapper usage, manual method, and admin verification command
- `desktop_probe.py`: Already prints UIPI warning when `--execute` is used (from Revision 9)
**Next:** Test click by running `.\run_as_admin.ps1 --goal "start play" --target "Play" --execute --max-steps 5` from an elevated session.

---

## Phase 5 Plan — Code Cleanup & Safety Hardening (Next Steps)

| Step | Description | File(s) | Priority | Status |
|------|-------------|---------|----------|--------|
| 5.1 | Remove dead `long_press` execution path or implement it | `agent.py` | Medium | Complete |
| 5.2 | Remove confusing `x > 1` coordinate conversion branch in desktop click validation | `src/localqa/desktop_probe.py` | Medium | Complete |
| 5.3 | Centralize blocked-word list into one shared module | `src/localqa/`, `agent.py` | Low | Planned |
| 5.4 | Make `agent.py` read MODEL/OLLAMA_URL from env vars like `desktop_probe.py` | `agent.py`, `benchmark.py` | Low | Planned |
| 5.5 | Add Pydantic model for desktop vision response (currently raw dict) | `src/localqa/desktop_probe.py` | Low | Planned |
| 5.6 | Add unit tests for `extract_elements()` and `is_high_risk()` | New test files | Medium | Planned |
| 5.7 | Add continuous interaction loop + Qwen accuracy tracking to desktop probe | `src/localqa/desktop_probe.py` | High | Complete |
| 5.8 | Fix desktop click coordinate mapping (Windows scaling) + add UIPI warning | `src/localqa/desktop_probe.py` | High | Complete |
| 5.7 | Add continuous interaction loop + Qwen accuracy tracking to desktop probe | `src/localqa/desktop_probe.py` | High | Complete |

---

## How to Pick Up Work From This Point

1. **Read `RULES_TO_FOLLOW.md`** first — it contains all safety rules and exact flows.
2. **Read this file** — to understand what revision we are on and what is planned next.
3. **Pick any Step from Phase 5** — each step is independent and lists the file(s) to touch.
4. **After making changes:**
   - Update this file with a new revision entry (date, time, what, why, evidence, next).
   - Update `RULES_TO_FOLLOW.md` if any flow changed.
   - Run the relevant script to verify it still works:
     - Android: `.\venv\Scripts\python.exe .\agent.py --goal "Open Settings" --max-steps 3`
     - Desktop: `.\venv\Scripts\python.exe .\desktop_probe.py --goal "Describe the screen"`
     - Benchmark: `.\venv\Scripts\python.exe .\benchmark.py --runs 2`
5. **Never commit** `runs/`, `evidence/`, `venv/`, or `*.pyc`.

---

## Template for Adding a New Revision Entry

Copy this block and fill it in at the top of the Revision History section:

```
### Revision N — YYYY-MM-DD HH:MM UTC
**What:** <one sentence summary of change>
**Why:** <reason the decision was taken>
**Evidence:** <files created/modified, test outputs, screenshots>
**Next:** <what should be done after this>
```

---

*End of Project Plan document.*
