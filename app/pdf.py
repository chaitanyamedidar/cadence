"""Make the doctor report as a PDF by asking an installed browser (Edge or Chrome) to print the
same report page the family sees. No PDF library: the page and the file can never disagree.
Returns None when no browser is found or printing fails, and the caller falls back to text."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.config import BASE_URL

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
NAMES = ["msedge", "chrome", "google-chrome", "chromium", "chromium-browser"]
TIMEOUT_S = 40


def find_browser() -> str | None:
    override = os.getenv("PDF_BROWSER")
    if override:
        return override if Path(override).exists() else None
    for path in CANDIDATES:
        if Path(path).exists():
            return path
    for name in NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def report_pdf(days: int = 7) -> tuple[bytes | None, str]:
    """(pdf bytes, 'ok') or (None, reason). Only the demo patient has a report page today."""
    browser = find_browser()
    if not browser:
        return None, "no_browser"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        out = Path(tmp) / "report.pdf"
        cmd = [browser, "--headless", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
               f"--user-data-dir={Path(tmp) / 'profile'}", "--virtual-time-budget=8000",
               f"--print-to-pdf={out}", f"{BASE_URL}/family.html?days={int(days)}&theme=a"]
        try:
            subprocess.run(cmd, capture_output=True, timeout=TIMEOUT_S, check=False)
        except subprocess.TimeoutExpired:
            return None, "timeout"
        except OSError:
            return None, "browser_failed"
        if not out.exists() or out.stat().st_size < 1000:
            return None, "no_output"
        data = out.read_bytes()
    return (data, "ok") if data.startswith(b"%PDF") else (None, "not_a_pdf")
