# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""The player, Performance history, burn-in restart and the SSH switch. Pi commands are stood in for.
Run: python3 tests/test_display.py
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
tmp = tempfile.mkdtemp()
os.environ.update(LOOP_CONFIG_DIR=tmp, XDG_RUNTIME_DIR=tmp, HOME=tmp)
os.environ.pop("BURNIN_LOG_DIR", None)
json.dump({"system": {"data_mount": tmp + "/data"}, "content": {"keep_videos": 9}},
          open(os.path.join(tmp, "site.json"), "w"))
import display_player  # noqa: E402
import loop_state  # noqa: E402

fails = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


check(display_player.CFG["keep"] == 9, "the player keeps as many videos as the setting says")


# Restart video: with Staff Display Tools open, a restarted player starts VLC (in a window) instead of waiting.
class Waited(Exception):
    pass


class Started(Exception):
    pass


started = []


def popen(cmd, **_kw):
    started.append(cmd)
    raise Started


def sleep(_s):
    sleeps[0] += 1
    if sleeps[0] > 50:
        raise Waited


def run_player():
    sleeps[0] = 0
    try:
        display_player.main()
    except (Waited, Started) as e:
        return type(e).__name__


sleeps = [0]
display_player.wait_for_desktop = lambda: None
display_player.wait_for_drive = lambda: True
real_popen, real_sleep = subprocess.Popen, display_player.time.sleep
display_player.time.sleep = sleep
display_player.subprocess.Popen = popen
tools = real_popen([sys.executable, "-c", "import time; time.sleep(120)", "staff_tools"])  # stands in for the window
real_sleep(0.3)
open(os.path.join(tmp, "loop-staff-tools.pid"), "w").write(str(tools.pid))
check(run_player() == "Waited", "a player starting at login waits while Staff Display Tools is open")
open(os.path.join(tmp, "loop-restart-requested"), "w").close()
check(run_player() == "Started" and "--fullscreen" not in started[-1],
      "after Restart video it starts at once, in a window behind Staff Display Tools")
check(not os.path.exists(os.path.join(tmp, "loop-restart-requested")), "the restart request is used once")
display_player.subprocess.Popen, display_player.time.sleep = real_popen, real_sleep
tools.kill()
tools.wait()

# Performance history runs, and skips a row cut short by a power cut.
logs = os.path.join(tmp, "data", "logs")
os.makedirs(logs, exist_ok=True)
import burnin_logger  # noqa: E402
from datetime import datetime  # noqa: E402
row = dict.fromkeys(burnin_logger.FIELDS, "1")
row.update(timestamp=datetime.now().isoformat(timespec="seconds"), vlc_state="playing", throttled="0x0")
with open(os.path.join(logs, f"burnin-{datetime.now():%Y-%m-%d}.csv"), "w") as f:
    f.write(",".join(burnin_logger.FIELDS) + "\n" + ",".join(row[k] for k in burnin_logger.FIELDS) + "\n2026-11-")
r = subprocess.run([sys.executable, os.path.join(SRC, "burnin_summary.py"), "--hours", "24"], capture_output=True,
                   text=True)
check(r.returncode == 0 and "Frames shown 1" in r.stdout, f"Performance history reads the log {r.stderr[-200:]}")

# A burn-in test waiting for a restart is left alone until the restart has happened.
boot = ["first"]
loop_state.boot_id = lambda: boot[0]
loop_state.ro_now = lambda: False
loop_state.mark_test_pending(dict(loop_state.DEFAULT_SETTINGS, read_only=True))
check(loop_state.promote_pending_test() is None and loop_state.burnin()["test"]["state"] == "pending_restart",
      "a pending test is not judged before the restart")
boot[0], loop_state.ro_now = "second", lambda: True
check(loop_state.promote_pending_test()["state"] == "running", "it starts after the restart")

# The player knows a burn-in test is running (it then keeps playing while Staff Display Tools is open).
check(display_player.burnin_running(), "the player sees the running burn-in test")
loop_state.stop_test()
check(not display_player.burnin_running(), "and sees when it stops")

# SSH off: in Read-only Mode it must reach the SD card, and fail loudly if it cannot.
helper = open(os.path.join(SRC, "loop_maintenance_root.sh")).read()
helper = helper.replace('[ "$(id -u)" -eq 0 ]', "true").replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin",
                                                                f"export PATH={tmp}/bin:/usr/bin:/bin")
open(os.path.join(tmp, "helper"), "w").write(helper)
os.makedirs(os.path.join(tmp, "bin"))
STUBS = {
    "raspi-config": "exit 0",
    "findmnt": 'echo "$ROOTFS"',
    "overlayroot-chroot": '[ "$CHROOT_WORKS" = yes ] && touch "$CARD"; exit 0',
    "systemctl": 'case "$1" in --root=*) [ -e "$CARD" ] && echo disabled || echo enabled ;; *) exit 1 ;; esac',
}
for name, body in STUBS.items():
    path = os.path.join(tmp, "bin", name)
    open(path, "w").write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, 0o755)


def ssh_off(rootfs, works):
    card = os.path.join(tmp, f"card-{rootfs}-{works}")
    r = subprocess.run(["bash", os.path.join(tmp, "helper"), "ssh-off"], capture_output=True, text=True,
                       env=dict(os.environ, ROOTFS=rootfs, CHROOT_WORKS=works, CARD=card))
    return r.returncode, os.path.exists(card)


check(ssh_off("overlay", "yes") == (0, True), "SSH off in Read-only Mode is written to the SD card")
check(ssh_off("overlay", "no") == (1, False), "if the card can't be changed, SSH off says it failed")
check(ssh_off("ext4", "yes") == (0, False), "in Read/write Mode the card is changed directly")

print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
