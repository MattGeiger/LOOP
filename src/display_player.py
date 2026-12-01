#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""LOOP display player v2: the newest video in the drop folder plays, on a loop.

Run by the user systemd service loop-player.service (starts at boot, restarts on exit).

What plays, in order of preference:
  1. The newest *finished* video in the drop folder (USB drive, <data mount>/videos).
     Half-finished downloads (.crdownload, .part, ...) are ignored, and a file must keep the
     same size for two checks and pass a quick ffprobe before it is used.
  2. The backup video on the SD card (if the USB drive or its videos are missing).
  3. The branded idle image (if nothing else can play).

Switching: a new video is queued behind the current one, so it starts when the current loop
finishes; nothing is cut off mid-ad. Switches away from a missing file or from the idle image
happen at once. VLC is never restarted to switch, so the screen doesn't flash.

Software updates: while Staff Display Tools has the Pi in Read/write Mode for updates
(loop_state.video_held()), the branded idle screen shows instead of video and Staff Display
Tools is opened once on its Update Software view, so updates are not disturbed. Once the updates are
installed and the Pi has restarted, the video plays again and that view opens once to ask for
Read-only Mode.

Self-healing: nothing holds the video for good. If an update is left unfinished (a power cut, or nobody there),
the view closes by itself and the video plays again after HOLD_MAX_S; the warning stays in Staff Display Tools.
If VLC twice stops with an error soon after starting (seen when a graphics update breaks its Wayland output),
the other way of drawing (XWayland) is tried; the one that works is remembered across restarts until VLC or the
graphics packages change.

Clean-up: only the newest KEEP videos in the drop folder are kept.
Status for staff tools: <state_dir>/status.json. Events: <log_dir>/player.log.
Settings: profile.json and site.json (loop_profile); an optional ~/loop/config.json overrides them. Standard library only.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import loop_state
except ImportError:  # older install without the shared state module
    loop_state = None

HOME = os.path.expanduser("~")
CONFIG_PATH = os.path.join(HOME, "loop", "config.json")
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import loop_profile
    _DATA = loop_profile.data_mount()
except ImportError:
    loop_profile = None
    _DATA = "/mnt/loopdata"
DEFAULTS = {
    "videos_dir": os.path.join(_DATA, "videos"),
    "state_dir": os.path.join(_DATA, "state"),
    "log_dir": os.path.join(_DATA, "logs"),
    "backup_video": loop_profile.backup_video() if loop_profile else os.path.join(HOME, "loop", "backup.mp4"),
    "idle_image": loop_profile.idle_media() if loop_profile else os.path.join(HOME, "loop", "idle.png"),
    "keep": 3,  # replaced by the profile's content.keep_videos
}
if loop_profile:
    try:
        DEFAULTS["keep"] = max(1, int(loop_profile.get("content.keep_videos", 3)))
    except (TypeError, ValueError):
        pass
VIDEO_EXT = (".mp4", ".m4v", ".mov", ".mkv")
VLCRC = os.path.join(HOME, ".config", "vlc", "vlcrc")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
POLL = 5          # seconds between checks
VLC_CRASHES = os.path.join(RUNTIME, "loop-vlc-crashes")  # in RAM: starts at zero after each restart
OPENED = []  # Staff Display Tools processes started by this player (collected by reap())
SET_RO_PROMPTED = os.path.join(RUNTIME, "loop-set-ro-prompted")
EARLY_S = 60      # VLC stopping with an error this soon after starting counts as a crash
SWITCH_AFTER = 2  # crashes before trying the other way of drawing (Wayland or XWayland)
PAUSE_MAX_S = 10  # a pause with Staff Display Tools closed lasts at most this long
HOLD_MAX_S = 5 * 60  # longest an unfinished update keeps the video off with nobody there
DRAWING_PACKAGES = ("vlc-plugin-base", "libgl1-mesa-dri", "labwc")
WATCH_S = 30      # watchdog: a video stopped, or showing no new frames, this long is played again ...
RESTART_AFTER_S = 60  # ... and if it still isn't playing this long, or VLC stops answering, VLC is restarted
STATUS_EVERY_S = 60  # status.json: written when something changes, otherwise once a minute (1.3.4: was every 5 s)
DAILY_WINDOW_S = 30 * 60  # the daily restart happens within this long after its time (if nobody is working)
PLANNED_RESTART = os.path.join(RUNTIME, "loop-planned-restart")  # the burn-in recorder reads this
DAILY_DONE = os.path.join(RUNTIME, "loop-daily-restart")  # the date of today's daily restart
# Turn off VLC's own ways to pause, stop or quit the video: its keys (empty = no key), the mouse wheel and the
# fullscreen control bar. Double-click still leaves fullscreen (VLC's mouse handling stays on).
LOCK_ARGS = [f"--key-{k}=" for k in ("play-pause", "pause", "play", "stop", "quit", "next", "prev", "faster",
                                     "slower", "frame-next")] + [
    "--hotkeys-y-wheel-mode=-1", "--hotkeys-x-wheel-mode=-1", "--no-qt-fs-controller"]
MIN_AGE = 10      # a file must be unmodified this long before it is considered finished


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    for k in ("backup_video", "idle_image", "videos_dir", "state_dir", "log_dir"):
        cfg[k] = os.path.expanduser(cfg[k])
    # Prefer the idle screen as an H.264 MP4 (hardware decoded, ~8% CPU) over the PNG
    # (VLC software path). The PNG stays as the fallback if the MP4 is missing.
    idle_video = os.path.splitext(cfg["idle_image"])[0] + ".mp4"
    if cfg["idle_image"].endswith(".png") and os.path.isfile(idle_video):
        cfg["idle_image"] = idle_video
    return cfg


CFG = load_config()


def log(msg):
    line = f"{datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    try:
        os.makedirs(CFG["log_dir"], exist_ok=True)
        path = os.path.join(CFG["log_dir"], "player.log")
        # Keep the event log bounded: past 512 KB, keep only the newest half.
        if os.path.exists(path) and os.path.getsize(path) > 512 * 1024:
            with open(path) as f:
                lines = f.readlines()
            with open(path, "w") as f:
                f.writelines(lines[len(lines) // 2:])
        with open(path, "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- choosing media
class DropFolder:
    """Tracks files in the drop folder and decides which are finished and playable."""

    def __init__(self, path):
        self.path = path
        self.seen = {}      # path -> (size, mtime) at last check
        self.ready = {}     # path -> mtime, files confirmed finished + playable
        self.bad = {}       # path -> (size, mtime) that failed ffprobe

    def scan(self):
        now = time.time()
        try:
            names = os.listdir(self.path)
        except OSError:
            self.seen, self.ready = {}, {}
            return []
        current = {}
        for n in names:
            p = os.path.join(self.path, n)
            if n.startswith(".") or not n.lower().endswith(VIDEO_EXT):
                continue  # includes .crdownload / .part partial downloads
            try:
                st = os.stat(p)
            except OSError:
                continue
            if st.st_size <= 0:
                continue
            sig = (st.st_size, st.st_mtime)
            current[p] = sig
            if p in self.ready and self.ready[p] == st.st_mtime:
                continue
            self.ready.pop(p, None)
            stable = self.seen.get(p) == sig and now - st.st_mtime >= MIN_AGE
            if stable and self.bad.get(p) != sig:
                if probe_ok(p):
                    self.ready[p] = st.st_mtime
                    log(f"ready: {n}")
                else:
                    self.bad[p] = sig
                    log(f"skipped (not a playable video): {n}")
        self.seen = current
        for p in list(self.ready):
            if p not in current:
                self.ready.pop(p)
        return sorted(self.ready, key=lambda p: self.ready[p], reverse=True)

    def newest(self):
        files = self.scan()
        return files[0] if files else None

    def cleanup(self, protect):
        files = sorted(self.ready, key=lambda p: self.ready[p], reverse=True)
        for p in files[CFG["keep"]:]:
            if p in protect:
                continue
            try:
                os.remove(p)
                self.ready.pop(p, None)
                log(f"cleaned up old video: {os.path.basename(p)}")
            except OSError as e:
                log(f"clean-up failed for {os.path.basename(p)}: {e}")


def probe_ok(path):
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=30)
        return r.returncode == 0 and "video" in r.stdout
    except Exception:
        return True  # if ffprobe itself is unavailable, don't block playback


def fallback_media():
    if os.path.isfile(CFG["backup_video"]):
        return CFG["backup_video"], "backup"
    return CFG["idle_image"], "idle"


# ---------------------------------------------------------------- VLC control
def http_password():
    try:
        with open(VLCRC) as f:
            for line in f:
                if line.startswith("http-password="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


PW = http_password()


def vlc(path, **params):
    url = f"http://127.0.0.1:8080/requests/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url)
    req.add_header("Authorization", "Basic " + base64.b64encode(f":{PW}".encode()).decode())
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.load(r)


def uri(path):
    return "file://" + urllib.parse.quote(path)


def uri_path(u):
    return urllib.parse.unquote(urllib.parse.urlparse(u).path) if u.startswith("file://") else u


def playlist():
    """[(id, path, is_current)] for the items in VLC's playlist."""
    items = []

    def walk(node):
        if node.get("type") == "leaf" and node.get("uri"):
            items.append((node["id"], uri_path(node["uri"]), node.get("current") == "current"))
        for c in node.get("children", []) or []:
            walk(c)

    tree = vlc("playlist.json")
    for top in tree.get("children", []):
        if top.get("name") in ("Playlist", "Liste de lecture") or top.get("id") == "1":
            walk(top)
    return items


def play_now(path):
    """Replace the playlist with path and start it immediately."""
    vlc("status.json", command="in_play", input=uri(path))
    time.sleep(1)
    for item_id, p, _ in playlist():
        if p != path:
            vlc("status.json", command="pl_delete", id=item_id)


def queue_next(path):
    vlc("status.json", command="in_enqueue", input=uri(path))


def wait_for_desktop(timeout=600):
    sock = os.path.join(RUNTIME, "wayland-0")
    start = time.monotonic()
    while not os.path.exists(sock):
        if time.monotonic() - start > timeout:
            log("desktop not found; exiting so systemd retries")
            sys.exit(1)
        time.sleep(2)
    time.sleep(5)


def wait_for_drive(timeout=30):
    mnt = os.path.dirname(CFG["videos_dir"].rstrip("/"))
    start = time.monotonic()
    while not os.path.ismount(mnt) and time.monotonic() - start < timeout:
        time.sleep(1)
    return os.path.ismount(mnt)


def staff_tools_open():
    """True while Staff Display Tools (or its Help, About or admin windows) is open. It closes itself after
    5 minutes without use, so a pause for it can never leave the screen stopped for long."""
    reap()
    return lock_alive(os.path.join(RUNTIME, "loop-staff-tools.pid"), "staff_tools")


def staff_busy():
    """True while Staff Tools or Chromium is open, so fullscreen isn't forced back on them."""
    return staff_tools_open() or subprocess.run(["pgrep", "-x", "chromium"], capture_output=True).returncode == 0


def restart_requested():
    """True once after Restart video was clicked in Staff Display Tools."""
    try:
        os.remove(os.path.join(RUNTIME, "loop-restart-requested"))
        return True
    except OSError:
        return False


def burnin_running():
    try:
        return bool(loop_state) and loop_state.burnin()["test"].get("state") == "running"
    except Exception:
        return False


def video_held():
    try:
        return bool(loop_state and loop_state.video_held())
    except Exception:
        return False


def set_ro_pending():
    """True after an update restart, until Read-only Mode is set (the video plays meanwhile)."""
    try:
        d = loop_state.maint() if loop_state else {}
        return d.get("stage") == "post_update" and not d.get("resume_without_ro")
    except Exception:
        return False


def vlc_crashes():
    try:
        with open(VLC_CRASHES) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


def note_vlc_exit(code, ran_s):
    """Count a VLC that stopped with an error soon after starting (not one that was killed on purpose)."""
    if code in (0, -9, -15) or ran_s > EARLY_S:
        return
    count = vlc_crashes() + 1  # read before opening for writing, which empties the file
    try:
        with open(VLC_CRASHES, "w") as f:
            f.write(str(count))
    except OSError:
        pass


def drawing_versions():
    """The versions that decide how VLC can draw; a remembered choice is dropped when one of them changes."""
    try:
        return subprocess.run(["dpkg-query", "-W", "-f=${Package} ${Version};", *DRAWING_PACKAGES],
                              capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def drawing_file():
    return os.path.join(CFG["state_dir"], "video-output.json")  # on the data drive: kept in Read-only Mode


def remembered_x11():
    try:
        with open(drawing_file()) as f:
            d = json.load(f)
        return bool(d["xwayland"]) and d["versions"] == drawing_versions()
    except (OSError, ValueError, KeyError, TypeError):
        return False


def remember_drawing(x11):
    """Once VLC has stayed up, keep the way that worked, so the next start doesn't crash its way to it again."""
    if x11 == remembered_x11():
        return
    try:
        os.makedirs(CFG["state_dir"], exist_ok=True)
        tmp = drawing_file() + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"xwayland": x11, "versions": drawing_versions()}, f)
        os.replace(tmp, drawing_file())
    except OSError:
        pass


def use_x11():
    """The remembered way, or the other one after every SWITCH_AFTER crashes since the Pi started."""
    return remembered_x11() != (vlc_crashes() // SWITCH_AFTER % 2 == 1)


def vlc_env(x11):
    """(the desktop's environment, VLC's own): VLC draws on Wayland, or through XWayland."""
    env = dict(os.environ, WAYLAND_DISPLAY="wayland-0", DISPLAY=":0", XDG_RUNTIME_DIR=RUNTIME)
    vlc_only = dict(env)
    if x11:
        vlc_only.pop("WAYLAND_DISPLAY", None)
        vlc_only["QT_QPA_PLATFORM"] = "xcb"
        why = "it worked last time" if vlc_crashes() < SWITCH_AFTER else "VLC stopped soon after starting on Wayland"
        log(f"drawing the video through XWayland ({why})")
    return env, vlc_only


def healing():
    """This display's self-healing settings (Settings, Self-healing)."""
    if loop_profile:
        try:
            return loop_profile.self_healing()
        except Exception:
            pass
    return {"watchdog": True, "lock_keys": True, "daily_restart": True, "restart_at": "03:00"}


def daily_restart_due(heal, now, ran_s):
    """True once a day, within DAILY_WINDOW_S after the chosen time, and not in the player's first 10 minutes."""
    if not heal.get("daily_restart") or ran_s < 600:
        return False
    try:
        h, m = (int(x) for x in heal["restart_at"].split(":"))
    except (KeyError, ValueError):
        return False
    at = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if not 0 <= (now - at).total_seconds() < DAILY_WINDOW_S:
        return False
    try:
        with open(DAILY_DONE) as f:
            return f.read().strip() != now.date().isoformat()
    except OSError:
        return True


RESTARTING = []  # set when this player stops VLC itself, so VLC's clean exit isn't taken for someone closing it


def stop_vlc(proc, why, planned=False):
    """Restart the video player: stop VLC; this player exits and starts it again (systemd, in a few seconds)."""
    log(why)
    RESTARTING.append(why)
    if planned:
        try:
            with open(PLANNED_RESTART, "w") as f:
                f.write(datetime.now().isoformat(timespec="seconds"))
        except OSError:
            pass
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


class Watchdog:
    """Playback watchdog: a video that is stopped, or shows no new frames, for WATCH_S is played again; if that
    doesn't help within RESTART_AFTER_S, or VLC stops answering for that long, VLC is restarted."""

    def __init__(self):
        self.stuck_since = self.silent_since = self.shown = None
        self.nudged = False

    def check(self, st, now, allowed):
        """st: VLC's status (None if it didn't answer). Returns "nudge", "restart" or None."""
        if st is None:
            if self.silent_since is None:
                self.silent_since = now
            return "restart" if allowed and now - self.silent_since > RESTART_AFTER_S else None
        self.silent_since = None
        state = st.get("state")
        shown = (st.get("stats") or {}).get("displayedpictures")
        moving = state == "playing" and shown is not None and shown != self.shown
        self.shown = shown
        if not allowed or moving or state not in ("playing", "stopped"):
            self.stuck_since, self.nudged = None, False
            return None
        if self.stuck_since is None:
            self.stuck_since = now
        stuck = now - self.stuck_since
        if stuck > RESTART_AFTER_S:
            return "restart"
        if stuck > WATCH_S and not self.nudged:
            self.nudged = True
            return "nudge"
        return None


def clear_old_idle_switch(flag):
    """Show idle screen lasts until Resume video or a restart: after a restart the chosen video plays again, and the
    idle screen is only the fallback. The switch records the boot it was set in."""
    try:
        with open(flag) as f:
            set_in = f.read().strip()
        with open("/proc/sys/kernel/random/boot_id") as f:
            now = f.read().strip()
    except OSError:
        return
    if set_in != now:
        try:
            os.remove(flag)
            log("restarted: Show idle screen is off again, so the video plays")
        except OSError:
            pass


def hold_over(held_s, tools_open):
    """An unfinished update holds the video only so long (counted from when the hold began) once nobody is working
    on it."""
    return held_s > HOLD_MAX_S and not tools_open


def open_update_view(env):
    """Bring up Staff Display Tools on its Update Software view (it ignores a second copy)."""
    tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "staff_tools.py")
    try:
        own_scope = ["systemd-run", "--user", "--scope", "--quiet", "--collect"] if shutil.which("systemd-run") else []
        OPENED.append(subprocess.Popen([*own_scope, "/usr/bin/python3", tool, "--update"], env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       start_new_session=True))
        log("software update in progress: opened Staff Display Tools")
    except OSError as e:
        log(f"could not open Staff Display Tools: {e}")


def pause_once_playing(timeout=20):
    """Pause a newly started VLC as soon as it answers. (VLC's --start-paused would pause every loop.)"""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if vlc("status.json").get("state") == "playing":
                vlc("status.json", command="pl_forcepause")
                return
        except Exception:
            pass  # VLC still starting
        time.sleep(0.2)


class StatusWriter:
    """Writes status.json when what it says changes (Staff Tools waits for those), otherwise once a minute, which
    keeps its time on the data drive recent for setting the clock at boot (loop_state.clock_floor) and spares the
    USB drive about 16,000 writes a day."""

    def __init__(self, every_s=STATUS_EVERY_S):
        self.every_s, self.last, self.at = every_s, None, None

    def due(self, status, now):
        same = {k: v for k, v in status.items() if k != "updated"}
        if same == self.last and self.at is not None and now - self.at < self.every_s:
            return False
        self.last, self.at = same, now
        return True


def write_status(status):
    try:
        os.makedirs(CFG["state_dir"], exist_ok=True)
        tmp = os.path.join(CFG["state_dir"], "status.json.tmp")
        with open(tmp, "w") as f:
            json.dump(status, f, indent=2)
        os.replace(tmp, os.path.join(CFG["state_dir"], "status.json"))
    except OSError:
        pass


# ---------------------------------------------------------------- main loop
WIZARD_LOCK = os.path.join(RUNTIME, "loop-setup-wizard.pid")
CLOSED_WAIT_S = 60  # after someone closes VLC on purpose, give them a minute on the desktop before it returns


def wizard_open():
    return lock_alive(WIZARD_LOCK, "settings_ui")


def lock_alive(path, script):
    if loop_state:
        return loop_state.lock_alive(path, script)
    try:  # without loop_state: the plain check
        with open(path) as f:
            os.kill(int(f.read().strip()), 0)
        return True
    except (OSError, ValueError):
        return False


def reap():
    """Collect Staff Display Tools windows this player opened once they close, so they don't linger as zombies."""
    for child in list(OPENED):
        if child.poll() is not None:
            OPENED.remove(child)


def main():
    wait_for_desktop()
    restarted = restart_requested()  # from Staff Display Tools, which stays open: start now, in a window

    def wait_for_windows():
        return wizard_open() or (staff_tools_open() and not restarted)

    if wait_for_windows():
        log("waiting: LOOP Setup or Staff Display Tools is open (the video starts when it closes)")
        while wait_for_windows():
            time.sleep(2)
    drive_ok = wait_for_drive()
    log(f"starting; USB drive {'mounted' if drive_ok else 'NOT mounted'}")
    folder = DropFolder(CFG["videos_dir"])

    # First pass: a file already sitting in the folder counts as finished (it was there
    # before this boot), so the display doesn't wait out two checks at startup.
    folder.scan()
    for p, sig in folder.seen.items():
        if probe_ok(p):
            folder.ready[p] = sig[1]
    start = folder.newest() if folder.ready else None
    media, source = (start, "usb") if start else fallback_media()
    if video_held():
        media, source = CFG["idle_image"], "idle (software update)"
    log(f"playing {os.path.basename(media)} ({source})")

    heal = healing()
    x11 = use_x11()
    env, player_env = vlc_env(x11)
    proc = subprocess.Popen([
        "/usr/bin/vlc", *([] if staff_tools_open() else ["--fullscreen"]), *(LOCK_ARGS if heal["lock_keys"] else []),
        "--loop", "--no-video-title-show",
        "--qt-continue=0", "--no-qt-privacy-ask", "--image-duration=-1",
        "--image-fps=1",  # the still idle image is redrawn once a second, not 10x (cuts CPU/heat)
        "--extraintf=http", "--http-host=127.0.0.1", "--http-port=8080",
        media,
    ], env=player_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    since = datetime.now().isoformat(timespec="seconds")
    started_at = time.monotonic()
    status_writer = StatusWriter()
    if staff_tools_open() and not burnin_running():
        pause_once_playing()  # restarted from Staff Display Tools: don't play behind it until the first check
    idle_flag = os.path.join(CFG["state_dir"], "idle-override")
    clear_old_idle_switch(idle_flag)
    not_fullscreen_since = None
    update_shown = remembered = released = False
    held_since = paused_since = None
    paused_for_staff = False
    watchdog = Watchdog()

    while proc.poll() is None:
        time.sleep(POLL)
        newest = folder.newest()
        staff_idle = os.path.exists(idle_flag)
        ran = time.monotonic() - started_at
        if not remembered and ran > EARLY_S:
            remember_drawing(x11)
            remembered = True
        held = video_held()
        held_since = (held_since or time.monotonic()) if held else None
        if held and hold_over(time.monotonic() - held_since, staff_tools_open()):
            if not released:
                log("update left unfinished: playing the video again (Staff Display Tools shows the warning)")
                released = True
            held = False
        if held:
            desired, dsource = CFG["idle_image"], "idle (software update)"
            # Put the update steps on screen once, ~20 s after the desktop is up.
            if not update_shown and not staff_busy() and ran > 20:
                open_update_view(env)
                update_shown = True
        # After an update restart the video plays again; ask once for Read-only Mode.
        if (set_ro_pending() and not os.path.exists(SET_RO_PROMPTED) and not staff_busy()
                and time.monotonic() - started_at > 20):
            open_update_view(env)
            try:
                open(SET_RO_PROMPTED, "w").close()
            except OSError:
                pass
        if held:
            pass  # the idle screen, chosen above
        elif staff_idle:
            desired, dsource = CFG["idle_image"], "idle (staff switch)"
        else:
            desired, dsource = (newest, "usb") if newest else fallback_media()
        try:
            items = playlist()
        except Exception:
            # VLC still starting or briefly busy; the watchdog restarts it if it stays silent
            if heal["watchdog"] and ran > EARLY_S and \
                    watchdog.check(None, time.monotonic(), not staff_busy()) == "restart":
                stop_vlc(proc, f"the video player stopped answering for {RESTART_AFTER_S} seconds: restarting it")
            continue
        current = next((p for _, p, cur in items if cur), None)
        paths = [p for _, p, _ in items]

        # While Staff Display Tools is open the video pauses and leaves fullscreen, so it never covers the
        # window or Help; it resumes, fullscreen, when the window closes. During a burn-in test it keeps playing
        # (in a window), since the test checks the video never stops.
        try:
            if staff_tools_open() and not burnin_running() and not paused_for_staff:
                st = vlc("status.json")
                if st.get("state") == "playing":
                    vlc("status.json", command="pl_forcepause")
                if st.get("fullscreen") not in (False, 0, "false"):
                    vlc("status.json", command="fullscreen")
                paused_for_staff = True
                log("paused while Staff Display Tools is open")
            elif paused_for_staff and (not staff_tools_open() or burnin_running()):
                vlc("status.json", command="pl_forceresume")
                if vlc("status.json").get("fullscreen") in (False, 0, "false"):
                    vlc("status.json", command="fullscreen")
                paused_for_staff = False
                log("resumed")
            # Heal any other pause (Staff Display Tools closed before this check saw it, or a pause in VLC's own
            # window): with nobody working on the display, a paused video plays again after PAUSE_MAX_S.
            if not paused_for_staff and not staff_tools_open() and vlc("status.json").get("state") == "paused":
                paused_since = paused_since or time.monotonic()
                if time.monotonic() - paused_since > PAUSE_MAX_S:
                    vlc("status.json", command="pl_forceresume")
                    log("the video was paused with nobody working on the display: playing again")
                    paused_since = None
            else:
                paused_since = None
        except Exception:
            pass

        # Playback watchdog (Self-healing): a stopped or frozen video plays again; if it won't, VLC restarts.
        # Never while Staff Display Tools has the video paused, and only for a video (a still picture has no frames).
        if heal["watchdog"] and current and current.lower().endswith(VIDEO_EXT):
            try:
                st = vlc("status.json")
            except Exception:
                st = None
            act = watchdog.check(st, time.monotonic(), not paused_for_staff and ran > EARLY_S)
            if act == "nudge":
                try:
                    what = "stopped" if (st or {}).get("state") == "stopped" else "froze"
                    vlc("status.json", command="pl_play" if what == "stopped" else "pl_forceresume")
                    if what == "froze":
                        vlc("status.json", command="seek", val=str(int((st or {}).get("time") or 0)))
                    log(f"the video {what} for {WATCH_S} seconds: playing it again")
                except Exception:
                    pass
            elif act == "restart":
                stop_vlc(proc, f"the video still wasn't playing after {RESTART_AFTER_S} seconds: restarting VLC")
                continue
        # Daily VLC restart (Self-healing), at the chosen time, when nobody is working on the display.
        if daily_restart_due(heal, datetime.now(), ran) and not staff_busy() and not held:
            try:
                with open(DAILY_DONE, "w") as f:
                    f.write(datetime.now().date().isoformat())
            except OSError:
                pass
            stop_vlc(proc, "daily restart of the video player (Settings, Self-healing)", planned=True)
            continue

        # If someone leaves fullscreen (double-click, Esc), go back after 2 minutes, but not
        # while staff are working (Staff Tools or the browser open).
        try:
            fs = vlc("status.json").get("fullscreen")
            if fs in (False, 0, "false") and (staff_busy() or held):
                not_fullscreen_since = None
            elif fs in (False, 0, "false"):
                not_fullscreen_since = not_fullscreen_since or time.monotonic()
                if time.monotonic() - not_fullscreen_since > 120:
                    vlc("status.json", command="fullscreen")
                    log("returned VLC to fullscreen")
                    not_fullscreen_since = None
            else:
                not_fullscreen_since = None
        except Exception:
            pass

        try:
            if current != desired:
                current_gone = current is None or not os.path.exists(current)
                if current_gone or current == CFG["idle_image"] or desired == CFG["idle_image"]:
                    play_now(desired)
                    if paused_for_staff:  # a new item starts by itself: Staff Display Tools is still open
                        vlc("status.json", command="pl_forcepause")
                    log(f"switched now to {os.path.basename(desired)} ({dsource})")
                    since = datetime.now().isoformat(timespec="seconds")
                elif desired not in paths:
                    for item_id, p, cur in items:
                        if not cur:
                            vlc("status.json", command="pl_delete", id=item_id)  # drop a stale queued item
                    queue_next(desired)
                    log(f"queued {os.path.basename(desired)} ({dsource}); starts after the current loop")
            elif len(items) > 1:
                for item_id, p, cur in items:
                    if not cur:
                        vlc("status.json", command="pl_delete", id=item_id)
                log(f"now playing {os.path.basename(desired)} ({dsource}); previous video removed from playlist")
                since = datetime.now().isoformat(timespec="seconds")
        except Exception as e:
            log(f"VLC command failed: {e}")

        folder.cleanup(protect={current, desired})
        status = {
            "updated": datetime.now().isoformat(timespec="seconds"),
            "playing": os.path.basename(current) if current else None,
            "source": "usb" if current and current.startswith(CFG["videos_dir"]) else
                      ("idle" if current == CFG["idle_image"] else "backup" if current else None),
            "playing_since": since,
            "queued": os.path.basename(desired) if current != desired else None,
            "usb_mounted": os.path.ismount(os.path.dirname(CFG["videos_dir"].rstrip("/"))),
            "idle_override": staff_idle,
            "update_hold": held,
            "paused_for_staff": paused_for_staff,
            "videos_in_folder": [os.path.basename(p) for p in
                                 sorted(folder.ready, key=lambda p: folder.ready[p], reverse=True)],
        }
        if status_writer.due(status, time.monotonic()):
            write_status(status)

    log(f"VLC exited with code {proc.returncode}")
    note_vlc_exit(proc.returncode, time.monotonic() - started_at)
    if proc.returncode == 0 and not RESTARTING:  # closed on purpose (its window or Quit), not a crash
        log(f"VLC was closed; the video comes back in {CLOSED_WAIT_S} seconds")
        time.sleep(CLOSED_WAIT_S)
    sys.exit(0)


if __name__ == "__main__":
    main()
