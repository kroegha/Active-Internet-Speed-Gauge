# CLAUDE.md — Live Internet Speed Gauge

Guidance for Claude Code working in this repository.

## What this is
A native **Windows desktop** app that measures internet download (and optional
upload/ping) speed and renders it on a configurable Plotly gauge embedded in a
PyQt6 window. Single-file Python app, packaged to a standalone `.exe` with
PyInstaller.

## Layout
- `main.py` — the entire application (UI, speed-test worker thread, gauge HTML, config persistence). No other source modules.
- `requirements.txt` — runtime deps: `speedtest-cli`, `plotly`, `PyQt6`, `PyQt6-WebEngine`.
- `build.bat` — one-shot Windows build: creates `venv\`, installs deps + PyInstaller, outputs `dist\SpeedGauge.exe`.
- `README.md` — user-facing run/build instructions.
- Config at runtime: `%USERPROFILE%\.speedgauge.json` (gauge max, auto-refresh on/off, interval). Not in the repo.

## Architecture notes
- **Threading:** the speed test runs in a `SpeedWorker(QThread)`; results return via `finished_ok` / `failed` signals. Never call `speedtest` on the UI thread — it blocks and freezes the window.
- **Measurement paths:** `SpeedWorker.run` tries `_run_ookla()` first; on any exception it falls back to `_run_fallback()`, which iterates `FALLBACK_MIRRORS` and times an HTTP download via `_measure_url()` (stdlib `urllib` only). Every result dict carries a `"method"` key that the status line surfaces. Fallback results set `upload`/`ping`/`isp` to `None`, so `on_result` must guard those (it does).
- **Gauge:** `gauge_html(value, gmax)` builds a Plotly `Indicator` figure and returns full HTML rendered into a `QWebEngineView`. Color zones (red/amber/green) are computed as fractions of `gmax`, so they rescale with the selected max.
- **Persistence:** `load_config` / `save_config` read/write the JSON file; `persist()` is called on every change and on `closeEvent`. Failures are swallowed by design (app still works without a saved config).
- **Gauge max presets:** `PRESET_RANGES = [100, 300, 500, 1000, 2000, 5000]`, default 500 Mbps. A custom saved value outside the presets is added as a "(custom)" entry.

## Platform constraints (important)
- Target OS is **Windows only** (PyQt6 GUI + WebEngine + Windows `.exe`).
- **PyInstaller cannot cross-compile.** The `.exe` must be built on Windows by running `build.bat`. Do not attempt to produce a Windows binary from Linux/macOS.
- The packaged build needs the Qt WebEngine runtime bundled or the gauge renders blank — `build.bat` uses `--collect-all PyQt6` to ensure this. Keep that flag.

## Known runtime risk
`speedtest-cli` depends on Ookla's servers and intermittently returns
"Cannot retrieve speedtest configuration" / HTTP 403 when rate-limited or behind
a restrictive proxy/VPN. This is not a code bug. **Mitigation is implemented**:
`SpeedWorker` falls back to a direct timed HTTP download (see *Measurement
paths* above) so a download figure is shown even when Ookla is unavailable. The
Ookla path remains primary. Caveat: the fallback is single-connection to one
mirror, so its figure can read lower than Ookla's multi-stream result, and it
reports download only.

## Conventions
- Pure standard-library + the four listed deps. Don't add dependencies without reason.
- Keep everything in `main.py` unless the file grows large enough to warrant a split.
- 4-space indentation, type hints on function signatures, module-level constants in UPPER_CASE.
- UI strings use Unicode escapes for non-ASCII (e.g. `…`, `⚠`) to stay encoding-safe on Windows consoles.

## How to verify changes
- Syntax: `python -m py_compile main.py`.
- Run locally: `python main.py` (needs deps installed in a venv).
- Build: run `build.bat`; confirm `dist\SpeedGauge.exe` launches, the gauge renders (not blank), and a test populates a value.
