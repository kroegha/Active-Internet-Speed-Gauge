# Live Internet Speed Gauge

A native Windows app that measures your download speed and shows it on a
configurable Plotly gauge. The gauge maximum defaults to **500 Mbps** and can be
changed to 100 / 300 / 500 / 1000 / 2000 / 5000 from the dropdown — your choice
is saved to `%USERPROFILE%\.speedgauge.json` and restored next launch.

## Download
Grab the latest prebuilt Windows executable from the
**[Releases page](https://github.com/kroegha/Active-Internet-Speed-Gauge/releases/latest)**
— download `SpeedGauge.exe` and run it. No Python install required.

Prefer to build it yourself, or want the latest source? See
[Build a standalone .exe](#build-a-standalone-exe) below.

## Features
- Download speed measurement (optional upload + ping)
- Resilient measurement: Ookla speedtest is the primary path, with an automatic
  HTTP fallback when Ookla is unavailable (see below)
- Adjustable gauge range that persists between runs
- Color zones (red / amber / green) that rescale to the chosen max
- Auto-refresh on a user-set interval
- Background-threaded test so the window never freezes
- Warns if a result exceeds the current gauge max

## How the speed test works
The test first tries **Ookla's speedtest** (via `speedtest-cli`), which measures
download, upload, and ping and reports your ISP/server. Ookla intermittently
returns *"Cannot retrieve speedtest configuration"* / HTTP 403 when rate-limited
or behind a restrictive proxy/VPN.

When that happens the app automatically falls back to a **direct HTTP download
measurement**: it streams a large file from a public mirror for a fixed window
(~8 s), counts the bytes transferred, and computes Mbps. The fallback uses only
the Python standard library (`urllib`) — no extra dependencies. It tries several
mirrors in order (Cloudflare → Hetzner → OVH → thinkbroadband) and uses the
first that responds.

The status line always reports which method produced the result, e.g.
`… [Ookla speedtest]` or `… [HTTP fallback (Hetzner)]`. The fallback measures
**download only** (upload/ping are omitted) and, because it uses a single
connection to one mirror, may read lower than Ookla's multi-stream figure — it
is a best-effort number so you always see *a* result rather than an error.

## Run from source (Windows)
```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

> Requires Python 3.10+. If `speedtest-cli` fails to find a server (proxy/VPN or
> rate-limiting), the app automatically switches to the HTTP fallback described
> above, so you still get a download figure.

## Build a standalone .exe
```bat
venv\Scripts\activate
pip install pyinstaller
pyinstaller --onefile --windowed --name SpeedGauge main.py
```
The executable is written to `dist\SpeedGauge.exe`. No Python needed on the
target machine.

### Notes for PyInstaller + PyQt6-WebEngine
PyInstaller usually bundles the WebEngine resources automatically. If the gauge
shows blank in the packaged build, add the Qt WebEngine data explicitly:
```bat
pyinstaller --onefile --windowed --name SpeedGauge ^
  --collect-all PyQt6 main.py
```

## Raising the ceiling later
When your link gets faster, just pick a higher value in the **Gauge max**
dropdown (e.g. 1000 or 2000). No reinstall or code change needed.
