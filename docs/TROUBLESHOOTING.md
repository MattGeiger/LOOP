# Troubleshooting a live display

For administrators, and for AI agents helping them, when a LOOP display in service needs a closer look than Staff
Display Tools gives. Staff should start with the Help guide **If Something Looks Wrong**
([src/help/04-troubleshooting.md](../src/help/04-troubleshooting.md)).

## Before you start

- **Look first.** Run the checks below, work out the cause, then change one thing.
- **The screen is public.** Restarts and updates interrupt the video. Do them outside opening hours if they can
  wait.
- **Read-only Mode undoes most changes at the next restart.** See [Making a change last](#making-a-change-last).
- **Don't share what you find in public.** Logs, `site.json`, hostnames, network addresses and video names don't
  belong in a public issue or in this repository.

## Getting in

Use **Raspberry Pi Connect**, signed in with the account the Pi is linked to:

- **Screen sharing** shows the desktop, for Staff Display Tools. Use the mouse only.
- **Remote shell** opens a terminal in the browser, for the commands on this page.

The remote shell is not SSH, and it works with SSH off. **Go live now** turns SSH off on purpose, so don't turn it
back on to troubleshoot. Pi Connect needs the Pi to be online: if the Pi is offline, someone has to be at the
display. A Pi that is offline keeps playing its video.

**If you are an AI agent:** you can't reach a display by yourself. Give the administrator one command at a time to
paste into the remote shell, say what it does, and read the output they send back. Work in their browser only if
they ask you to. Never ask for a password or type one: the administrator enters it at the prompt. Get a clear yes
before anything that restarts the Pi, stops the video or changes a setting.

## Safe checks

These change nothing on the display, and can run while the video plays. They need no password.

Start here. It shows the mode, Read-only Mode, any unfinished update, the last burn-in test, SSH and the services:

```bash
loop-maintenance status
```

A display in service normally shows `Mode: Production`, `Read-only now / next: ON / ON`, `Software update: none in
progress`, `SSH: off` and `Player / history: active / active`.

What is playing now, what is queued, and whether the data drive is connected:

```bash
cat /mnt/loopdata/state/status.json
```

The player's own log, which survives restarts:

```bash
tail -n 50 /mnt/loopdata/logs/player.log
```

The player's service, with its latest messages:

```bash
systemctl --user status loop-player.service --no-pager
```

How long the Pi has been up, and whether the network has set its clock:

```bash
uptime; timedatectl
```

Temperature and power. `throttled=0x0` is healthy; anything else means low voltage or heat since the last restart:

```bash
vcgencmd measure_temp; vcgencmd get_throttled
```

Space. In Read-only Mode, `/` is a layer in memory that fills slowly and empties at each restart:

```bash
df -h / /mnt/loopdata
```

The next weekly Pi restart (no timer is listed when it is off):

```bash
systemctl list-timers loop-pi-restart.timer --no-pager
```

The last burn-in test's report:

```bash
loop-maintenance burnin
```

## Where things are

| What | Where |
| --- | --- |
| Player (a user service) | `loop-player.service`: use `systemctl --user`, without `sudo` |
| Performance history and burn-in recorder (a user service) | `loop-history.service` |
| Weekly Pi restart, and the clock at boot (system services) | `loop-pi-restart.timer`, `loop-clock.service` |
| Videos | `/mnt/loopdata/videos/` |
| Player log, update logs, performance samples | `/mnt/loopdata/logs/`: `player.log`, `updates-*.log`, `burnin-*.csv` |
| What is playing, mode, burn-in test, update step | `/mnt/loopdata/state/` |
| Settings | `/etc/loop/`: `profile.json`, `site.json` (private) |
| LOOP's program files | `/usr/lib/loop/` |

`/mnt/loopdata` is the USB data drive, unless the profile sets another place (`system.data_mount`). An older
install made with the scripts calls its services `display-player` and `burnin-logger`.

## What you may find

| You see | What it means | What to do |
| --- | --- | --- |
| The idle screen, and `update_hold` is true | An update step is unfinished | Finish it in **Update Software** |
| The idle screen, and `idle_override` is true | Staff chose **Show idle screen** | Click **Resume video** in Staff Display Tools |
| `usb_mounted` is false | The data drive is disconnected; the backup video or idle screen shows | Check the drive at the display, then restart the Pi |
| `paused_for_staff` is true | Staff Display Tools is open | Click **Start fullscreen playback**, or wait 5 minutes |
| The player is not `active`, or its log repeats the same error | The player can't start or keeps stopping | Read the log, then restart the player (below) |
| VLC restarts once a day at the same time | The daily VLC restart (**Settings > Self-healing**) | Nothing |
| `weekly Pi restart skipped` in the log | The Pi restarted less than 24 hours before | Nothing; the next one is a week later |
| A jump in the log's times just after a restart | The Pi has no clock battery (below) | Nothing |

**The clock:** a Pi has no clock battery. At boot LOOP sets the clock from the data drive, up to about a minute
behind, plus however long the Pi was off. The network corrects it shortly after, usually within a minute. Don't
trust exact times from just after a restart, and compare uptime rather than clock times there. Without a network
the clock stays behind by the time the Pi was off.

## What changes a live display

| Command or action | Effect |
| --- | --- |
| `systemctl --user restart loop-player.service` | The screen goes dark for a few seconds, then the video starts again. Same as **Restart video** |
| `sudo reboot` | The display is off for about a minute, and the remote shell disconnects |
| `loop-maintenance off` | Starts an update: turns Read-only Mode off at the next restart and holds the video |
| `loop-maintenance update` or `repair` | Installs software; the video is held. Never cut the power while it runs |
| `loop-maintenance on` | Turns Read-only Mode on at the next restart |
| `loop-maintenance setup-mode` | Takes the display out of Production Mode |

Avoid these on a live display:

- `raspi-config` for Read-only Mode (its overlay file system). It also puts the data drive under the memory layer,
  so videos, logs and history are lost at the next restart. Use Staff Display Tools or `loop-maintenance`.
- Screen rotation in Raspberry Pi OS. See [Screen orientation](../README.md#screen-orientation).
- Editing files in `/usr/lib/loop/` or `/etc/loop/`. Use **Settings**, or install a fixed LOOP package.
- `loop-setup --erase-drive`, which erases the data drive.
- Plugging anything into a USB port while the video plays. It can disconnect the data drive.

## Making a change last

In Read-only Mode, only the data drive keeps what is written to it. Everything else, including Wi-Fi settings,
system files and the user's home folder, seems to change and then **goes back at the next restart**. That makes it
safe to try something, but a fix made this way isn't finished. (Read-only Mode itself, and SSH turned off by **Go
live now**, are saved on the card by LOOP.)

To make a change that stays:

1. In Staff Display Tools, open **Update Software** and switch to Read/write Mode. The Pi restarts.
2. Make the change: **Change settings** for LOOP's own settings, or the remote shell for anything else.
3. Choose **Set Read-only Mode**. The Pi restarts again. Don't skip this: in Read/write Mode a power cut can
   corrupt the SD card.
4. Run `loop-maintenance status` and check `Read-only now / next: ON / ON`.

From the remote shell, `loop-maintenance off` and `loop-maintenance on` do steps 1 and 3. Each asks before it
changes anything and offers the restart.
