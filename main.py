"""
Live Internet Speed Gauge - Windows desktop application.

Measures download (and optional upload/ping) speed and renders the result on a
configurable Plotly gauge embedded in a native PyQt6 window.

The gauge maximum is user-adjustable (default 500 Mbps) and persists between
runs, so it can be raised as your link gets faster.
"""

import json
import os
import sys
import time
import traceback
import urllib.request
from pathlib import Path

import plotly.graph_objects as go
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

# When packaged with PyInstaller --windowed there is no console, so sys.stdout
# and sys.stderr are None. speedtest-cli wraps stdout/stderr at import time
# (_Py3Utf8Output calls f.fileno()), which raises AttributeError on None and is
# not caught by its except OSError. Give it real streams before importing.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

# speedtest-cli exposes the module as "speedtest"
import speedtest

CONFIG_PATH = Path.home() / ".speedgauge.json"
DEFAULT_MAX = 500          # Mbps - matches current link, raise as needed
PRESET_RANGES = [100, 300, 500, 1000, 2000, 5000]

# Fallback download measurement (used when Ookla speedtest is unavailable).
# Each mirror serves a large file; we stream one for a fixed window and count
# throughput. Standard-library only (urllib/http.client). The list is tried in
# order so a host that is blocked/unreachable falls through to the next.
FALLBACK_MIRRORS = [
    ("Cloudflare", "https://speed.cloudflare.com/__down?bytes=314572800"),
    ("Hetzner", "https://ash-speed.hetzner.com/100MB.bin"),
    ("OVH", "https://proof.ovh.net/files/100Mb.dat"),
    ("thinkbroadband", "http://ipv4.download.thinkbroadband.com/100MB.zip"),
]
FALLBACK_DURATION = 8.0    # seconds to sample throughput
FALLBACK_CHUNK = 1 << 16   # 64 KiB read size
FALLBACK_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SpeedGauge/1.0 (fallback)"


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text())
    except Exception:
        return {"gauge_max": DEFAULT_MAX, "auto": False, "interval": 30}


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(cfg))
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Speed test worker (runs off the UI thread)
# --------------------------------------------------------------------------- #
class SpeedWorker(QThread):
    finished_ok = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, measure_upload: bool):
        super().__init__()
        self.measure_upload = measure_upload

    def run(self) -> None:
        # Primary path: Ookla speedtest-cli. Falls back to a direct timed HTTP
        # download if Ookla is unavailable (rate-limited, 403, proxy/VPN, etc.).
        try:
            self.finished_ok.emit(self._run_ookla())
            return
        except Exception:
            ookla_err = traceback.format_exc(limit=1).strip().splitlines()[-1]

        try:
            self.finished_ok.emit(self._run_fallback())
        except Exception:
            fb_err = traceback.format_exc(limit=1).strip().splitlines()[-1]
            self.failed.emit(f"Ookla: {ookla_err}  |  Fallback: {fb_err}")

    def _run_ookla(self) -> dict:
        s = speedtest.Speedtest(secure=True)
        s.get_best_server()
        download = round(s.download() / 1e6, 2)
        upload = round(s.upload() / 1e6, 2) if self.measure_upload else None
        res = s.results.dict()
        return {
            "method": "Ookla speedtest",
            "download": download,
            "upload": upload,
            "ping": round(res.get("ping", 0), 1),
            "isp": res.get("client", {}).get("isp", "Unknown ISP"),
            "server": res.get("server", {}).get("sponsor", "Unknown server"),
        }

    def _run_fallback(self) -> dict:
        # Stream a large file for a fixed window and count bytes. Download only;
        # upload/ping are not measured on this path. Mirrors are tried in order
        # until one responds, so a blocked/unreachable host falls through.
        errors = []
        for label, url in FALLBACK_MIRRORS:
            try:
                return self._measure_url(label, url)
            except Exception as exc:
                errors.append(f"{label}: {type(exc).__name__}")
        raise RuntimeError("all fallback mirrors failed (" + ", ".join(errors) + ")")

    def _measure_url(self, label: str, url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": FALLBACK_UA})
        total = 0
        start = time.monotonic()
        deadline = start + FALLBACK_DURATION
        with urllib.request.urlopen(req, timeout=15) as resp:
            host = resp.geturl().split("/")[2]
            while True:
                chunk = resp.read(FALLBACK_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if time.monotonic() >= deadline:
                    break
        elapsed = time.monotonic() - start
        if total == 0 or elapsed <= 0:
            raise RuntimeError("no data received")
        download = round((total * 8) / elapsed / 1e6, 2)
        return {
            "method": f"HTTP fallback ({label})",
            "download": download,
            "upload": None,
            "ping": None,
            "isp": None,
            "server": host,
        }


# --------------------------------------------------------------------------- #
# Gauge rendering
# --------------------------------------------------------------------------- #
def gauge_html(value: float, gmax: int) -> str:
    # Color zones scale with the configured maximum.
    red = gmax * 0.33
    amber = gmax * 0.66
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value,
            number={"font": {"size": 64, "color": "#e8eef5"}, "suffix": " Mbps"},
            title={
                "text": "Download Speed",
                "font": {"size": 22, "color": "#9bb4d0"},
            },
            gauge={
                "axis": {
                    "range": [0, gmax],
                    "tickcolor": "#5a6b7d",
                    "tickfont": {"color": "#8a9bad"},
                },
                "bar": {"color": "#1f9d55", "thickness": 0.28},
                "bgcolor": "rgba(0,0,0,0)",
                "borderwidth": 0,
                "steps": [
                    {"range": [0, red], "color": "rgba(220,70,60,0.18)"},
                    {"range": [red, amber], "color": "rgba(230,170,50,0.18)"},
                    {"range": [amber, gmax], "color": "rgba(40,160,90,0.18)"},
                ],
                "threshold": {
                    "line": {"color": "#e8eef5", "width": 3},
                    "thickness": 0.85,
                    "value": value,
                },
            },
        )
    )
    fig.update_layout(
        paper_bgcolor="#0f141a",
        font={"color": "#e8eef5"},
        margin=dict(l=30, r=30, t=50, b=10),
    )
    return fig.to_html(include_plotlyjs="cdn", full_html=True, config={"displayModeBar": False})


# --------------------------------------------------------------------------- #
# Main window
# --------------------------------------------------------------------------- #
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.gauge_max = int(self.cfg.get("gauge_max", DEFAULT_MAX))
        self.worker = None

        self.setWindowTitle("Live Internet Speed Gauge")
        self.resize(640, 720)
        self.setStyleSheet(
            "QMainWindow{background:#0f141a;}"
            "QLabel{color:#9bb4d0;font-size:13px;}"
            "QPushButton{background:#1f9d55;color:#fff;border:none;"
            "padding:10px 22px;border-radius:6px;font-size:14px;font-weight:600;}"
            "QPushButton:disabled{background:#36454f;color:#7a8a99;}"
            "QPushButton:hover:!disabled{background:#25b863;}"
            "QComboBox,QSpinBox{background:#1a222b;color:#e8eef5;border:1px solid #2a3540;"
            "padding:5px;border-radius:4px;}"
            "QCheckBox{color:#9bb4d0;}"
        )

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Gauge view
        self.view = QWebEngineView()
        self.view.setMinimumHeight(420)
        layout.addWidget(self.view)

        # Controls row 1: range
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Gauge max:"))
        self.range_box = QComboBox()
        for r in PRESET_RANGES:
            self.range_box.addItem(f"{r} Mbps", r)
        if self.gauge_max in PRESET_RANGES:
            self.range_box.setCurrentIndex(PRESET_RANGES.index(self.gauge_max))
        else:
            self.range_box.addItem(f"{self.gauge_max} Mbps (custom)", self.gauge_max)
            self.range_box.setCurrentIndex(self.range_box.count() - 1)
        self.range_box.currentIndexChanged.connect(self.on_range_changed)
        row1.addWidget(self.range_box)
        row1.addStretch()
        self.upload_chk = QCheckBox("Test upload too")
        row1.addWidget(self.upload_chk)
        layout.addLayout(row1)

        # Controls row 2: run + auto
        row2 = QHBoxLayout()
        self.run_btn = QPushButton("Run Test")
        self.run_btn.clicked.connect(self.run_test)
        row2.addWidget(self.run_btn)
        self.auto_chk = QCheckBox("Auto-refresh every")
        self.auto_chk.setChecked(self.cfg.get("auto", False))
        self.auto_chk.stateChanged.connect(self.toggle_auto)
        row2.addWidget(self.auto_chk)
        self.interval = QSpinBox()
        self.interval.setRange(10, 3600)
        self.interval.setValue(self.cfg.get("interval", 30))
        self.interval.setSuffix(" s")
        row2.addWidget(self.interval)
        row2.addStretch()
        layout.addLayout(row2)

        # Status line
        self.status = QLabel("Idle - press Run Test to measure your connection.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.setCentralWidget(central)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.run_test)

        self.render_gauge(0)
        if self.auto_chk.isChecked():
            self.toggle_auto()

    # ---------------- gauge / range ---------------- #
    def render_gauge(self, value: float) -> None:
        self.view.setHtml(gauge_html(value, self.gauge_max))

    def on_range_changed(self) -> None:
        self.gauge_max = int(self.range_box.currentData())
        self.persist()
        self.render_gauge(0)

    # ---------------- run test ---------------- #
    def run_test(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.run_btn.setEnabled(False)
        self.status.setText("Testing\u2026 finding best server and measuring speed.")
        self.worker = SpeedWorker(self.upload_chk.isChecked())
        self.worker.finished_ok.connect(self.on_result)
        self.worker.failed.connect(self.on_error)
        self.worker.start()

    def on_result(self, r: dict) -> None:
        self.render_gauge(r["download"])
        parts = [f"Download {r['download']} Mbps"]
        if r.get("upload") is not None:
            parts.append(f"Upload {r['upload']} Mbps")
        if r.get("ping") is not None:
            parts.append(f"Ping {r['ping']} ms")
        if r.get("isp"):
            parts.append(f"{r['isp']} via {r['server']}")
        elif r.get("server"):
            parts.append(f"via {r['server']}")
        parts.append(f"[{r.get('method', 'unknown')}]")
        self.status.setText("   |   ".join(parts))
        self.run_btn.setEnabled(True)
        if r["download"] > self.gauge_max:
            self.status.setText(
                self.status.text()
                + f"   \u26a0 Result exceeds gauge max ({self.gauge_max}); raise it above."
            )

    def on_error(self, msg: str) -> None:
        self.status.setText(f"Test failed: {msg}  \u2014  check your connection and retry.")
        self.run_btn.setEnabled(True)

    # ---------------- auto-refresh ---------------- #
    def toggle_auto(self) -> None:
        if self.auto_chk.isChecked():
            self.timer.start(self.interval.value() * 1000)
            self.run_test()
        else:
            self.timer.stop()
        self.persist()

    # ---------------- persistence ---------------- #
    def persist(self) -> None:
        save_config(
            {
                "gauge_max": self.gauge_max,
                "auto": self.auto_chk.isChecked(),
                "interval": self.interval.value(),
            }
        )

    def closeEvent(self, event) -> None:
        self.persist()
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
