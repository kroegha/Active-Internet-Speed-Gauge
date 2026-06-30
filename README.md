# Live Internet Speed Gauge

A native Windows app that measures your download speed and shows it on a
configurable Plotly gauge. The gauge maximum defaults to **500 Mbps** and can be
changed to 100 / 300 / 500 / 1000 / 2000 / 5000 from the dropdown — your choice
is saved to `%USERPROFILE%\.speedgauge.json` and restored next launch.

## Features
- Download speed measurement (optional upload + ping)
- Adjustable gauge range that persists between runs
- Color zones (red / amber / green) that rescale to the chosen max
- Auto-refresh on a user-set interval
- Background-threaded test so the window never freezes
- Warns if a result exceeds the current gauge max

## Run from source (Windows)
```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

> Requires Python 3.10+. If `speedtest-cli` fails to find a server, ensure you
> are not behind a restrictive proxy/VPN.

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
