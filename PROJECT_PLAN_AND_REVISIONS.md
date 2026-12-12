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

---

## Revision History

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


### Revision 5 -- 2026-12-12 08:33 UTC
**What:** Completed Phase 5 step 5.2: desktop clicks now accept only normalized coordinates from 0 to 1.
**Why:** The model schema already requires normalized coordinates; silently converting pixel coordinates made validation harder to audit.
**Evidence:** `valid_normalized_target()` in `src/localqa/desktop_probe.py`; valid, low-confidence, out-of-range, and malformed cases passed. `--help`, 1-second watch session `runs/20261212T083123Z_c89dd9c0`, and one-shot observation session `runs/20261212T083149Z_9683c289` completed successfully (model: 67.666 seconds).
**Next:** Phase 5 step 5.1 -- remove the unsupported Android `long_press` execution path.

---

## Phase 5 Plan — Code Cleanup & Safety Hardening (Next Steps)

| Step | Description | File(s) | Priority | Status |
|------|-------------|---------|----------|--------|
| 5.1 | Remove dead `long_press` execution path or implement it | `agent.py` | Medium | Planned |
| 5.2 | Remove confusing `x > 1` coordinate conversion branch in desktop click validation | `src/localqa/desktop_probe.py` | Medium | Complete |
| 5.3 | Centralize blocked-word list into one shared module | `src/localqa/`, `agent.py` | Low | Planned |
| 5.4 | Make `agent.py` read MODEL/OLLAMA_URL from env vars like `desktop_probe.py` | `agent.py`, `benchmark.py` | Low | Planned |
| 5.5 | Add Pydantic model for desktop vision response (currently raw dict) | `src/localqa/desktop_probe.py` | Low | Planned |
| 5.6 | Add unit tests for `extract_elements()` and `is_high_risk()` | New test files | Medium | Planned |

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