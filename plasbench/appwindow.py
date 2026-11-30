"""Open the PlasBench window as an app-style window (no tabs or address bar), after GenoSuv's appwindow.py.

A Chromium-based browser (Edge or Chrome) in --app mode, with its own profile so it never touches the user's normal
browser windows, sized to 2/3 of the screen width and 3/4 of its height, centred (the normal maximise button works).
Inside WSL2 it starts the WINDOWS browser (localhost is forwarded from WSL2 to Windows). With no Chromium browser, the
default browser opens the page in a tab.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

WIDTH_FRAC, HEIGHT_FRAC = 0.66, 0.78


def screen_size() -> tuple:
    try:
        if os.name == "nt":
            import ctypes
            u = ctypes.windll.user32
            return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
        if sys.platform == "darwin":
            out = subprocess.run(["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'],
                                 capture_output=True, text=True, timeout=5).stdout.replace(",", " ").split()
            return int(out[2]), int(out[3])
        out = subprocess.run(["xdpyinfo"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"dimensions:\s+(\d+)x(\d+)", out)
        if m:
            return int(m.group(1)), int(m.group(2))
    except Exception:  # noqa: BLE001
        pass
    return 1920, 1080


def window_geometry(sw: int, sh: int) -> tuple:
    w, h = max(1100, int(sw * WIDTH_FRAC)), max(720, int(sh * HEIGHT_FRAC))
    w, h = min(w, sw), min(h, sh)
    return w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 2)


def _in_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def find_browser():
    """(executable, is_windows_exe_from_wsl) or (None, False)."""
    cands = []
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe", Path(base) / "Google/Chrome/Application/chrome.exe"]
    elif sys.platform == "darwin":
        cands = [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                 Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                 Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    elif _in_wsl():
        for base in ("/mnt/c/Program Files (x86)", "/mnt/c/Program Files"):
            cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe", Path(base) / "Google/Chrome/Application/chrome.exe"]
        for c in cands:
            if c.exists():
                return str(c), True
        return None, False
    for c in cands:
        if c.exists():
            return str(c), False
    for name in ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "chromium",
                 "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found, False
    return None, False


def _windows_profile_dir() -> str:
    """From WSL, the app profile must be a Windows path (the browser is a Windows program)."""
    for command in (["cmd.exe", "/c", "echo", "%LOCALAPPDATA%"], ["wslvar", "LOCALAPPDATA"]):
        try:
            out = subprocess.run(command, capture_output=True, text=True, timeout=10, cwd="/mnt/c").stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out and "%" not in out and ":" in out:
            return out + "\\PlasBench\\app-window"
    return ""


def app_args(exe: str, url: str, geometry, profile: str) -> list:
    """The browser command line for the PlasBench window.

    The window must never share the user's everyday browser profile (its extensions, sync, start pages and saved
    session are not PlasBench's to run), so it gets its own profile folder with extensions, sync and notifications
    off. When no separate profile can be made, a private window is used instead, which also runs without extensions.
    """
    w, h, x, y = geometry
    args = [exe, f"--app={url}", f"--window-size={w},{h}", f"--window-position={x},{y}",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
            "--disable-notifications"]
    if profile:
        args.append(f"--user-data-dir={profile}")
    else:
        args.append("--inprivate" if "edge" in Path(exe).name.lower() else "--incognito")
    return args


def _pid_alive(pid: int) -> bool:
    """One liveness check for the whole program (plasbench/jobrunner.py): os.kill(pid, 0) is not a probe on Windows, it terminates the process."""
    from . import jobrunner
    return jobrunner.pid_alive(pid)


def _pid_is_browser(pid: int, profile: str) -> bool:
    """Is process `pid` a Chromium browser using this profile? (Linux /proc; elsewhere: assume yes when it is alive.)"""
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "replace").replace("\0", " ").lower()
    except OSError:
        return _pid_alive(pid) and not Path("/proc").is_dir()
    return any(n in cmd for n in ("chrome", "chromium", "edge")) and Path(profile).name.lower() in cmd


def _read_lock(lock: Path) -> str:
    """The "host-pid" a browser recorded in SingletonLock (a symlink), or "" when there is no such lock."""
    try:
        return os.readlink(lock) if lock.is_symlink() else ""
    except OSError:
        return ""


def clear_stale_profile_locks(profile: str) -> list:
    """Remove the lock files a crashed or killed Chromium browser left in the window's profile, and return what was removed.

    On Linux and macOS a browser records its host and process id in <profile>/SingletonLock. If that process is gone, or the id now belongs to some other program (ids are reused),
    the next start believes the profile is in use, hands the URL to a browser that does not exist and exits without opening anything: the icon seems to do nothing, however often it
    is clicked. A lock whose process really is this browser is left alone."""
    removed = []
    base = Path(profile)
    target = _read_lock(base / "SingletonLock")
    if target:
        pid = int(target.rsplit("-", 1)[-1]) if target.rsplit("-", 1)[-1].isdigit() else 0
        if not pid or not _pid_alive(pid) or not _pid_is_browser(pid, str(base)):
            for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
                try:
                    (base / name).unlink()
                    removed.append(name)
                except OSError:
                    pass
    return removed


def _launch(exe: str, url: str, profile: str, from_wsl: bool) -> subprocess.Popen:
    if not from_wsl:
        Path(profile).mkdir(parents=True, exist_ok=True)
    args = app_args(exe, url, window_geometry(*screen_size()), profile)
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=os.name != "nt")


def _wait_for_page(seen, since: float, seconds: float) -> bool:
    import time
    end = time.time() + seconds
    while time.time() < end:
        try:
            if seen(since):
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    return False


def open_app_window(url, profile_dir: Path, tab: bool = False, seen=None, wait: float = 10.0, manual_url: str = "") -> str:
    """Open the window; returns a short description of what was opened.

    `url` may be a function that returns a fresh address each time it is called. The window server passes one that makes a single-use, short-lived link (webui.mint_nonce), so the
    session key never appears on the browser's command line (any program of this user can read it there); `manual_url` is what the last line tells the user to open by hand.

    With `seen` (a function: has the page loaded since this time?) the window is VERIFIED, and a launch that did not produce a window is retried a different way instead of being
    repeated: 1. the app window, after clearing stale profile locks; 2. an app window with a fresh profile (a corrupt or locked profile cannot affect it); 3. the default browser in a
    tab. The last line of the answer says which one worked, or that none did, with the address to open by hand. Without `seen` (a test) it launches once, as before."""
    import time
    make_url = url if callable(url) else (lambda: url)
    manual_url = manual_url or (url if isinstance(url, str) else "")
    if not tab:
        exe, from_wsl = find_browser()
        if exe:
            profile = _windows_profile_dir() if from_wsl else str(profile_dir)
            cleared = [] if from_wsl else clear_stale_profile_locks(profile)
            note = f" (cleared stale profile locks: {', '.join(cleared)})" if cleared else ""
            since = time.time()
            try:
                _launch(exe, make_url(), profile, from_wsl)
            except OSError:
                note += " (the browser could not be started)"
            else:
                if seen is None or _wait_for_page(seen, since, wait):
                    return f"app window via {Path(exe).name}" + (" (Windows, from WSL)" if from_wsl else "") + note
                note += " (no window appeared; trying a fresh profile)"
            if not from_wsl:   # attempt 2: a profile that has never been used
                fresh = str(Path(profile_dir).parent / f"{Path(profile_dir).name}-{int(time.time())}")
                since = time.time()
                try:
                    _launch(exe, make_url(), fresh, False)
                    if seen is None or _wait_for_page(seen, since, wait):
                        return f"app window via {Path(exe).name} with a fresh profile" + note
                except OSError:
                    pass
                note += " (still no window; opening the default browser)"
            since = time.time()
            webbrowser.open(make_url())
            if seen is None or _wait_for_page(seen, since, 6.0):
                return "default browser" + note
            return f"NO WINDOW APPEARED{note}. Open this address in a browser: {manual_url}"
    if _in_wsl() and shutil.which("wslview"):
        subprocess.Popen(["wslview", make_url()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Windows default browser (wslview)"
    webbrowser.open(make_url())
    return "default browser"
