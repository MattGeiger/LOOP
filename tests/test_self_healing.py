# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""Self-healing (1.3.1): the playback watchdog, the daily VLC restart, VLC's keys, the TV check, the burn-in
recorder's loop counting and the package's profile check. 1.3.4: the weekly Pi restart's 24-hour rule, the clock at
boot, the planned restart recognised by boot id and the status written on change. Run: python3 tests/test_self_healing.py
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
tmp = tempfile.mkdtemp()
os.environ.update(LOOP_CONFIG_DIR=tmp, XDG_RUNTIME_DIR=tmp, HOME=tmp)
host = __import__("socket").gethostname()
json.dump({"system": {"data_mount": tmp + "/data"},
           "displays": {host: {"self_healing": {"watchdog": False, "restart_at": "22:30", "lock_keys": "yes"}}}},
          open(os.path.join(tmp, "site.json"), "w"))
import burnin_logger  # noqa: E402
import display_player as P  # noqa: E402
import loop_profile  # noqa: E402
import loop_state  # noqa: E402

fails = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


# Settings: saved values win, a wrong type or time falls back to the default.
h = loop_profile.self_healing(host)
check(h == dict(loop_profile.SELF_HEALING, watchdog=False, restart_at="22:30"),
      f"self-healing settings: saved values kept, a wrong value gets its default ({h})")
check(loop_profile.self_healing("another-pi") == loop_profile.SELF_HEALING, "a display without them gets all on")


# Weekly Pi restart: a systemd calendar value, or nothing when it is off.
check(loop_profile.pi_restart_calendar("another-pi") == "Sun *-*-* 03:30:00", "the weekly Pi restart: Sunday 3:30 AM")
json.dump({"system": {"data_mount": tmp + "/data"}, "displays": {"pi2": {"self_healing": {
    "pi_restart_day": "wed", "pi_restart_at": "01:00"}}, "pi3": {"self_healing": {"pi_restart": False}},
    "pi4": {"self_healing": {"pi_restart_day": "someday", "pi_restart_at": "25:00"}}}},
    open(os.path.join(tmp, "site.json"), "w"))
loop_profile.load(refresh=True)
check(loop_profile.pi_restart_calendar("pi2") == "Wed *-*-* 01:00:00", "its day and time come from the settings")
check(loop_profile.pi_restart_calendar("pi3") == "", "off means no timer")
check(loop_profile.pi_restart_calendar("pi4") == "Sun *-*-* 03:30:00", "a wrong day or time falls back to Sunday 3:30")

# The recorder counts a weekly Pi restart as planned: announced in this boot, and in the boot after it, which is
# recognised by its boot id (its clock may be days off: no clock battery), and only once (a later power cut isn't).
state = os.path.join(tmp, "state")
os.makedirs(state, exist_ok=True)
now = datetime(2026, 12, 6, 3, 30, 5).timestamp()
json.dump({"at": "2026-12-06T03:30:00", "boot": "boot-a"}, open(os.path.join(state, "planned-restart.json"), "w"))
check(burnin_logger.planned_restart(now, state, boot="boot-a") and
      not burnin_logger.planned_restart(now + 600, state, boot="boot-a"), "announced in this boot: planned for five minutes")
frozen = datetime(2026, 11, 30, 21, 13, 10).timestamp()  # a Read-only Mode boot: the clock starts days in the past
check(burnin_logger.planned_restart(frozen, state, uptime_s=40, boot="boot-b"),
      "the boot after it: planned while uptime is short, even with the clock days behind")
check(burnin_logger.planned_restart(frozen + 60, state, uptime_s=100, boot="boot-b"), "for the rest of its start-up")
check(not burnin_logger.planned_restart(frozen, state, uptime_s=900, boot="boot-b"), "but not once the Pi has been up a while")
check(not burnin_logger.planned_restart(frozen, state, uptime_s=40, boot="boot-c"),
      "and not for a later restart (a power cut): the announcement was already claimed")
json.dump({"at": "2026-12-13T03:30:00", "boot": "boot-c"}, open(os.path.join(state, "planned-restart.json"), "w"))
check(burnin_logger.planned_restart(frozen, state, uptime_s=40, boot="boot-d"), "next week's restart is planned again")

# The player writes its status when it changes, otherwise once a minute.
sw = P.StatusWriter()
st = {"updated": "t0", "playing": "a.mp4", "source": "usb"}
check(sw.due(st, 0) and not sw.due(dict(st, updated="t1"), 5) and not sw.due(st, 55),
      "the same status is not written again within a minute (its time stamp alone isn't a change)")
check(sw.due(dict(st, source="idle"), 10), "a change is written at once (Staff Tools waits for it)")
check(not sw.due(dict(st, source="idle"), 15) and sw.due(dict(st, source="idle"), 71), "and again after a minute")

# The clock at boot: the newest time LOOP wrote to the data drive.
data = os.path.join(tmp, "clockdata")
os.makedirs(os.path.join(data, "state"))
os.makedirs(os.path.join(data, "logs"))
check(loop_state.clock_floor(data) is None, "nothing written yet: no time to restore")
for name, t in (("state/status.json", 1796103000), ("logs/player.log", 1796200000),
                ("logs/burnin-2026-12-06.csv", 1796300000)):
    open(os.path.join(data, name), "w").close()
    os.utime(os.path.join(data, name), (t, t))
check(loop_state.clock_floor(data) == 1796103000, "the player's status time, rewritten every minute; not files that "
                                                 "could keep a wrong future date for days")

# The root helper's weekly restart and clock restore, run with stand-ins for root, uptime, date and reboot.
helper = open(os.path.join(SRC, "loop_maintenance_root.sh")).read()
fake = os.path.join(tmp, "fake")
os.makedirs(fake)
for tool, body in (("date", 'case "$1" in -s) echo "SET-CLOCK $2" >&2;; +%s) echo "${FAKE_NOW}";; *) /bin/date "$@";; esac'),
                   ("systemctl", 'echo "SYSTEMCTL $*"'), ("pgrep", "exit 1")):
    open(os.path.join(fake, tool), "w").write("#!/bin/bash\n" + body + "\n")
    os.chmod(os.path.join(fake, tool), 0o755)
uptime_file = os.path.join(tmp, "uptime")
script = os.path.join(tmp, "helper.sh")
open(script, "w").write(helper.replace('[ "$(id -u)" -eq 0 ]', "true")
                        .replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"export PATH={fake}:/usr/sbin:/usr/bin:/sbin:/bin")
                        .replace("/proc/uptime", uptime_file).replace("/usr/lib/loop/", SRC + "/")
                        .replace("/proc/sys/kernel/random/boot_id", "/dev/null"))
json.dump({"system": {"data_mount": data}}, open(os.path.join(tmp, "site.json"), "w"))


def helper_run(action, uptime="120.5 30.0", now="1796000000"):
    open(uptime_file, "w").write(uptime + "\n")
    return subprocess.run(["bash", script, action], capture_output=True, text=True,
                          env=dict(os.environ, FAKE_NOW=now))


r = helper_run("planned-restart", uptime="3600.0 100.0")
check("skipped" in r.stdout and "SYSTEMCTL reboot" not in r.stdout,
      f"the weekly restart is skipped when the Pi has been up under 24 hours (the clock-jump loop) ({r.stdout.strip()})")
r = helper_run("planned-restart", uptime="90000.0 100.0")
check("SYSTEMCTL reboot" in r.stdout and os.path.exists(os.path.join(data, "state", "planned-restart.json")),
      f"after a day of uptime it announces itself and restarts ({r.stdout.strip()[-60:]} {r.stderr.strip()[-200:]})")
floor = str(int(loop_state.clock_floor(data)))
r = helper_run("restore-clock", now="1796000000")
check(f"SET-CLOCK @{floor}" in r.stderr and "clock set forward" in r.stdout,
      f"a clock behind the data drive is set forward ({r.stdout.strip()} {r.stderr.strip()[-200:]})")
r = helper_run("restore-clock", now=str(int(floor) + 30))
check("SET-CLOCK" not in r.stderr, "a clock that is already right (or ahead) is left alone")
r = helper_run("restore-clock", now=str(int(floor) - 4 * 366 * 86400))
check("SET-CLOCK" not in r.stderr, "never years ahead (a file with a wrong date)")

# Watchdog: frames moving is fine; stopped or frozen gets a nudge at 30 s, a restart after 60 s.
def status(state, shown):
    return {"state": state, "stats": {"displayedpictures": shown}}


w = P.Watchdog()
acts = [w.check(status("playing", 100 + 150 * i), 5 * i, True) for i in range(20)]
check(acts == [None] * 20, "a playing video with new frames is left alone")
w = P.Watchdog()
acts = [w.check(status("playing", 500), 5 * i, True) for i in range(15)]  # first sample: frames seen
check(acts.count("nudge") == 1 and acts[8] == "nudge" and acts[14] == "restart",
      f"a frozen video is played again after 30 s and VLC restarts after 60 s ({acts})")
w = P.Watchdog()
acts = [w.check(status("stopped", 0), 5 * i, True) for i in range(8)]
check(acts[7] == "nudge", "a stopped video is played again after 30 s")
w = P.Watchdog()
acts = [w.check(status("playing", 500), 5 * i, True) for i in range(8)] + \
       [w.check(status("playing", 650 + 150 * i), 40 + 5 * i, True) for i in range(20)]
check("restart" not in acts, "once frames move again the watchdog starts over")
w = P.Watchdog()
acts = [w.check(status("playing", 500), 5 * i, False) for i in range(20)]
check(acts == [None] * 20, "never while Staff Display Tools has the video paused")
w = P.Watchdog()
acts = [w.check(status("paused", 500), 5 * i, True) for i in range(20)]
check(acts == [None] * 20, "a pause is left to the 10-second pause heal")
w = P.Watchdog()
acts = [w.check(None, 5 * i, True) for i in range(14)]
check(acts[13] == "restart" and acts[11] is None, "VLC silent for over 60 s is restarted")
w = P.Watchdog()
acts = [w.check(status("playing", 150), 0, True)] + [w.check(status("playing", 50 + i), 5 + 5 * i, True)
                                                      for i in range(10)]
check(acts == [None] * 11, "the counter starting again at a loop counts as new frames")

# Daily restart: once, within 30 minutes after the time, not in the player's first 10 minutes.
heal = {"daily_restart": True, "restart_at": "03:00"}
check(P.daily_restart_due(heal, datetime(2026, 12, 1, 3, 5), 3600), "the daily restart is due at 3:05")
check(not P.daily_restart_due(heal, datetime(2026, 12, 1, 2, 59), 3600), "not before its time")
check(not P.daily_restart_due(heal, datetime(2026, 12, 1, 3, 31), 3600), "not more than 30 minutes after it")
check(not P.daily_restart_due(heal, datetime(2026, 12, 1, 3, 5), 300), "not in the player's first 10 minutes")
check(not P.daily_restart_due(dict(heal, daily_restart=False), datetime(2026, 12, 1, 3, 5), 3600), "not when off")
open(P.DAILY_DONE, "w").write("2026-12-01")
check(not P.daily_restart_due(heal, datetime(2026, 12, 1, 3, 10), 3600), "only once a day")
check(P.daily_restart_due(heal, datetime(2026, 12, 2, 3, 10), 3600), "and again the next day")

# VLC's keys: pause, stop and quit are unset; fullscreen (double-click, Esc) is not touched.
check("--key-play-pause=" in P.LOCK_ARGS and "--key-quit=" in P.LOCK_ARGS and "--no-qt-fs-controller" in P.LOCK_ARGS
      and not any("fullscreen" in a or "mouse-events" in a for a in P.LOCK_ARGS),
      "VLC's pause, stop and quit keys are turned off, double-click to leave fullscreen is kept")

# TV check: no HDMI ports means "can't tell" (no warning); all disconnected means no TV.
drm = os.path.join(tmp, "drm")
check(loop_state.tv_connected(drm) is None, "no HDMI ports to ask: no warning")
for port, state in (("card1-HDMI-A-1", "disconnected"), ("card1-HDMI-A-2", "disconnected"), ("card1-Writeback-1", "unknown")):
    os.makedirs(os.path.join(drm, port))
    open(os.path.join(drm, port, "status"), "w").write(state + "\n")
check(loop_state.tv_connected(drm) is False, "every HDMI port disconnected: no TV")
open(os.path.join(drm, "card1-HDMI-A-2", "status"), "w").write("connected\n")
check(loop_state.tv_connected(drm) is True, "a TV on either port is found")

# Recorder: the frames between the last sample and the end of the video are counted at each loop.
check(burnin_logger.loop_tail(130, "132", "30.0", 5.0) == 60, "the last 2 s of a 30 fps video are 60 frames")
check(burnin_logger.loop_tail(100, "132", "30.0", 5.0) == 150, "at most one sample's worth")
check(burnin_logger.loop_tail("", "", "", 5.0) == 0, "nothing when VLC didn't say where it was")
# A loop that dropped one frame: at its end the dropped counter goes back to 0, and must not get the estimate.
prev = {"displayedpictures": None, "lostpictures": None, "decodedvideo": None}
burnin_logger.count_frames(prev, {"displayedpictures": 3800, "lostpictures": 1, "decodedvideo": 7600}, 125, "132", "30", 5)
d, reset = burnin_logger.count_frames(prev, {"displayedpictures": 3950, "lostpictures": 1, "decodedvideo": 7900},
                                      None, "132", "30", 5)
check(d == {"displayedpictures": 150, "lostpictures": 0, "decodedvideo": 300} and not reset, "a normal sample")
d, reset = burnin_logger.count_frames(prev, {"displayedpictures": 90, "lostpictures": 0, "decodedvideo": 180},
                                      130, "132", "30", 5)
check(reset and d["displayedpictures"] == 90 + 60 and d["decodedvideo"] == 180 + 60 and d["lostpictures"] == 0,
      f"at the loop: shown frames get the last 2 s (60), a dropped frame counted before isn't counted again ({d})")
d, reset = burnin_logger.count_frames(prev, {"displayedpictures": 240, "lostpictures": 2, "decodedvideo": 480},
                                      3, "132", "30", 5)
check(d["lostpictures"] == 2 and d["displayedpictures"] == 150, "a real dropped frame after the loop counts as itself")
old = os.path.join(tmp, "burnin-old.csv")
with open(old, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(burnin_logger.FIELDS[:-5])  # a 1.3.0 file
    w.writerow(["2026-12-01T00:00:00", "5"] + [""] * (len(burnin_logger.FIELDS) - 7))
burnin_logger.upgrade_header(old)
with open(old, newline="") as f:
    rows = list(csv.reader(f))
check(rows[0] == burnin_logger.FIELDS and len(rows[1]) == len(burnin_logger.FIELDS) and rows[1][0].startswith("2026"),
      "a day's file from an older version gets the new columns once")

# Read-only layer: measured only when the root is an overlay.
mounts = os.path.join(tmp, "mounts")
open(mounts, "w").write("/dev/mmcblk0p2 / ext4 rw 0 0\n")
check(burnin_logger.ro_layer(mounts) == ("", ""), "Read/write Mode: no Read-only layer to measure")
open(mounts, "w").write("overlayroot / overlay rw,lowerdir=/media/root-ro 0 0\n")
used, size = burnin_logger.ro_layer(mounts, tmp)
check(isinstance(used, float) and size > 0 and used <= size, f"Read-only Mode: its layer's use is recorded ({used} of {size} MB)")

# Package: preinst refuses to drop the profile a display is built on.
pre = open(os.path.join(ROOT, "packaging", "DEBIAN", "preinst.in")).read()
etc = os.path.join(tmp, "etc-loop")
os.makedirs(etc)
script = os.path.join(tmp, "preinst")


def preinst(profiles, based_on):
    json.dump({"basedOn": based_on}, open(os.path.join(etc, "profile.json"), "w"))
    open(script, "w").write(pre.replace("@PROFILES@", profiles).replace("/etc/loop/", etc + "/"))
    return subprocess.run(["sh", script, "upgrade", "1.3.0"], capture_output=True, text=True)


r = preinst("default", "wth")
check(r.returncode == 1 and "wth" in r.stderr and "Nothing was changed" in r.stderr,
      "the plain package is refused on a display built on the wth profile")
check(preinst("default wth", "wth").returncode == 0, "the wth build installs on it")
check(preinst("default", "default").returncode == 0, "the plain package installs on a default display")

print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
