# Local Mobile QA Agent POC

Local-first Android UI testing using ADB, UIAutomator2, and Qwen2.5-VL through Ollama.

## Desktop screen probe

The initial PC milestone reads the current Windows desktop through a compressed screenshot and asks the local Qwen model for a compact description and visible controls. A click is possible only when an exact `--target` is supplied, `--execute` is present, and the model returns a valid high-confidence location. Each invocation writes an isolated run directory under `runs/` with a session log, JSONL event trace, summary, and before/after screenshots. Console logs are mirrored into the session log.

```powershell
& .\venv\Scripts\python.exe .\desktop_probe.py --goal "Describe the current desktop and list visible controls"
```

Observation is the default and never clicks. For an explicitly selected harmless control, such as the Windows Start menu:

```powershell
& .\venv\Scripts\python.exe .\desktop_probe.py --target "Start menu" --goal "Open the Start menu" --execute
```

The probe sends screenshots only to the configured local Ollama endpoint. Set `LOCALQA_MODEL` or `LOCALQA_OLLAMA_URL` to override defaults. Click support is Windows-only and rejects common sensitive action targets. Vision coordinates are approximate; use only controlled test screens.

## Android POC

`agent.py` remains the existing Android ADB prototype. It captures screenshots and UI hierarchy, asks local Qwen for one action at a time, and is plan-only unless `--execute` is supplied. Use only approved test apps, accounts, builds, and devices.

```powershell
& .\venv\Scripts\python.exe .\agent.py --goal "Open Settings" --max-steps 12
```

## Fast screen watch

Use watch mode to poll the desktop, compare small grayscale frames, and save screenshots only when the visual difference crosses the threshold. It does not click or call Qwen by default:

```powershell
& .\venv\Scripts\python.exe .\desktop_probe.py --watch-seconds 30 --poll-ms 100 --change-threshold 0.05
```

To ask Qwen about changed frames, add `--model-on-change`. Capture continues while that request runs; Qwen is called only after a detected change and is rate limited. A slow model response can extend shutdown while the last result is saved. Every run gets its own `runs/<session-id>/` folder with terminal/file logs, JSONL events, metrics, and selected screenshots.
