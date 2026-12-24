#!/usr/bin/env python3
"""TimeAI tracker agent - automatic time tracking from the active window (standard library only, free / open source).

Every few seconds it notes which application and window title are in the foreground, merges identical consecutive samples
and uploads finished segments to the TimeAI API. The server's ML model decides the category (Development, Meetings,
Social Media ...), whether it was productive, and which of your tasks it belongs to.

    python agent.py --api http://localhost:8080/api --email arjun@timeai.dev --password Demo@1234

Privacy: use --no-titles to send only the application name and --ignore REGEX to drop windows (e.g. banking, private browsing).
Nothing is sent anywhere except your own TimeAI server. Stop it with Ctrl+C (pending segments are uploaded first).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class Segment:
    app: str
    title: str
    start: float
    end: float


class Tracker:
    """Pure logic (unit-tested): merge samples into segments."""

    def __init__(self, gap: float = 30.0) -> None:
        self.gap, self.current, self.done = gap, None, []

    def add(self, ts: float, app: str, title: str) -> None:
        c = self.current
        if c and c.app == app and c.title == title and ts - c.end <= self.gap:
            c.end = ts
            return
        if c:
            self.done.append(c)
        self.current = Segment(app, title, ts, ts)

    def pop_done(self, now: float | None = None, include_current: bool = False) -> list[Segment]:
        if include_current and self.current:
            self.done.append(self.current)
            self.current = None
        out, self.done = [s for s in self.done if s.end - s.start >= 20], []
        return out


# ---------------------------------------------------------------- platform specific
def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        return ""


def active_window() -> tuple[str, str]:
    system = platform.system()
    if system == "Windows":
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        app = ""
        h = kernel32.OpenProcessW(0x1000, False, pid.value) if hasattr(kernel32, "OpenProcessW") else kernel32.OpenProcess(0x1000, False, pid.value)
        if h:
            size = wintypes.DWORD(512)
            path = ctypes.create_unicode_buffer(512)
            if kernel32.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(size)):
                app = os.path.splitext(os.path.basename(path.value))[0]
            kernel32.CloseHandle(h)
        return app, buf.value
    if system == "Darwin":
        app = _run(["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'])
        title = _run(["osascript", "-e", f'tell application "System Events" to tell process "{app}" to get name of front window'])
        return app, title
    wid = _run(["xdotool", "getactivewindow"])
    if not wid:
        return "", ""
    title = _run(["xdotool", "getwindowname", wid])
    m = re.search(r'"([^"]+)"\s*$', _run(["xprop", "-id", wid, "WM_CLASS"]))
    return (m.group(1) if m else ""), title


def idle_seconds() -> float:
    system = platform.system()
    try:
        if system == "Windows":
            import ctypes

            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            li = LASTINPUTINFO(); li.cbSize = ctypes.sizeof(li)
            ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
            return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0
        if system == "Darwin":
            m = re.search(r'"HIDIdleTime" = (\d+)', _run(["ioreg", "-c", "IOHIDSystem"]))
            return int(m.group(1)) / 1e9 if m else 0.0
        out = _run(["xprintidle"])
        return int(out) / 1000.0 if out else 0.0
    except Exception:
        return 0.0


# ---------------------------------------------------------------- API
class Api:
    def __init__(self, base: str, email: str, password: str) -> None:
        self.base, self.email, self.password, self.token = base.rstrip("/"), email, password, None

    def _call(self, path: str, body: dict, auth: bool = True):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {self.token}"} if auth else {})})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read() or b"null")

    def login(self) -> None:
        self.token = self._call("/auth/login", {"email": self.email, "password": self.password}, auth=False)["access_token"]

    def ingest(self, activities: list[dict]):
        try:
            return self._call("/time/auto/ingest", {"activities": activities})
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.login()
                return self._call("/time/auto/ingest", {"activities": activities})
            raise


def to_payload(segs: list[Segment], no_titles: bool, ignore: re.Pattern | None) -> list[dict]:
    out = []
    for s in segs:
        text = f"{s.app} {s.title}"
        if ignore and ignore.search(text):
            continue
        out.append({"app_name": s.app, "window_title": "" if no_titles else s.title, "start": iso(s.start), "end": iso(s.end)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default=os.environ.get("TIMEAI_API", "http://localhost:8080/api"))
    ap.add_argument("--email", default=os.environ.get("TIMEAI_EMAIL"))
    ap.add_argument("--password", default=os.environ.get("TIMEAI_PASSWORD"))
    ap.add_argument("--interval", type=float, default=5.0, help="seconds between samples")
    ap.add_argument("--upload-every", type=float, default=60.0, help="seconds between uploads")
    ap.add_argument("--idle-after", type=float, default=180.0, help="treat no input for this long as a break")
    ap.add_argument("--no-titles", action="store_true", help="send only application names")
    ap.add_argument("--ignore", help="regex; matching windows are never sent")
    ap.add_argument("--dry-run", action="store_true", help="print instead of uploading")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    if not a.dry_run and not (a.email and a.password):
        ap.error("--email and --password (or TIMEAI_EMAIL / TIMEAI_PASSWORD) are required")
    ignore = re.compile(a.ignore, re.I) if a.ignore else None
    api = None if a.dry_run else Api(a.api, a.email, a.password)
    if api:
        api.login()
    tr, last_upload = Tracker(gap=a.interval * 3), time.time()
    print(f"TimeAI tracker running on {platform.system()} - sampling every {a.interval:g}s. Ctrl+C to stop.")

    def flush(final: bool = False) -> None:
        payload = to_payload(tr.pop_done(include_current=final), a.no_titles, ignore)
        if not payload:
            return
        if a.verbose or a.dry_run:
            for p in payload:
                print("  ->", p["app_name"], "|", p["window_title"][:60], "|", p["start"], "to", p["end"])
        if api:
            try:
                r = api.ingest(payload)
                print(f"uploaded {len(payload)} segment(s): {r.get('minutes_by_category')}")
            except Exception as exc:
                print("upload failed, will retry:", exc)
                tr.done = [Segment(p["app_name"], p["window_title"], datetime.fromisoformat(p["start"].rstrip("Z")).replace(tzinfo=timezone.utc).timestamp(),
                                   datetime.fromisoformat(p["end"].rstrip("Z")).replace(tzinfo=timezone.utc).timestamp()) for p in payload] + tr.done

    try:
        while True:
            now = time.time()
            app, title = ("Idle", "away from keyboard") if idle_seconds() > a.idle_after else active_window()
            if app or title:
                tr.add(now, app, title)
            if now - last_upload >= a.upload_every:
                flush()
                last_upload = now
            time.sleep(a.interval)
    except KeyboardInterrupt:
        flush(final=True)
        print("bye")
        return 0


if __name__ == "__main__":
    sys.exit(main())
