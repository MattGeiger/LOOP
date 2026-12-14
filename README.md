<p align="center">
  <a href="https://templepdx.com">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/temple/temple-logo-dark.svg">
      <img alt="Temple Consulting, LLC." src="assets/temple/temple-logo-light.svg" width="96" height="96">
    </picture>
  </a>
</p>

<p align="center"><em>A creation of <a href="https://templepdx.com">Temple Consulting, LLC.</a></em></p>

# LOOP — Local Outreach on Pi

LOOP turns a Raspberry Pi and a TV into a dependable outreach display. The Pi plays your organization's video on a
loop by itself, through restarts, power cuts and internet outages. Staff change the video and check the display
from anywhere through Raspberry Pi Connect, using a simple, mouse-only control window.

LOOP is part of the same family as LOTTO and FEED, by Matt Geiger, Temple Consulting, LLC.

> **Version 1.3.** Nothing organization-specific is written into the code; it comes from a profile and a site file
> (below). [CHANGELOG.md](CHANGELOG.md) lists what's in each release and [docs/ROADMAP.md](docs/ROADMAP.md) what's
> next.

## What it does

- **Zero-touch playback.** VLC starts at boot and loops the newest video from a USB drop folder. A new video starts
  when the current loop ends; a backup video and a branded idle screen cover a missing drive or file.
- **Manual content control.** Staff download each video from the organization's video library (any web link:
  SharePoint, Google Drive, a website) in a locked-down private browser. Nothing is pushed to the screen
  automatically.
- **Staff Display Tools.** Get a new video, open the videos folder, show the idle screen, restart the video,
  display status, Performance history, Help and About, with instant click feedback.
- **Performance history.** Every 5 seconds: temperatures, throttling, memory and VLC frame statistics, kept 7+ days
  in Setup Mode and 24 hours in Production Mode.
- **Setup Mode and burn-in.** A configurable test (12–96 h; temperature, memory, dropped-frames, playback and
  uptime limits) judged automatically when its time is up, then **Go live now**. The playback rule checks that the
  chosen video was really showing new frames, not just that none were dropped.
- **Self-healing.** A paused video plays again after 10 seconds; a playback watchdog plays a stopped or frozen
  video again and restarts VLC if needed; VLC's own keys can't pause it; VLC restarts once a day and the whole Pi
  restarts once a week, on a user-selected schedule. All four switches are found on the **Self-healing** step of
  LOOP Setup and Settings.
- **Read-only operation.** The OS runs read-only so power cuts cannot corrupt the microSD or operating system
  files; videos, state and history live on a USB drive. **Update Software** handles the read/write window with the
  administrator password.

## Screens

What viewers see when there is no video to play, or when staff choose **Show idle screen**: the idle screen, made
from the profile's picture or a selected video clip (LOOP's default look shown).

![LOOP's default idle screen on a TV](docs/screenshots/idle-screen.jpg)

Staff run the display from **Staff Display Tools**, over Raspberry Pi Connect, with the mouse only:

![Staff Display Tools: now showing, up next, and six large controls](docs/screenshots/staff-display-tools.png)

| LOOP Setup, with contrast-checked colors | Burn-in test before going live |
|---|---|
| ![The Colors step of LOOP Setup, suggesting readable shades beside a live preview](docs/screenshots/setup-wizard-colors.png) | ![Setup and Burn-in: test length and limits for temperature, memory and dropped frames](docs/screenshots/burn-in.png) |

| Update Software around Read-only Mode | Help with screenshots |
|---|---|
| ![Update Software: four steps, with updates grouped by system, VLC, Pi Connect and Chromium](docs/screenshots/update-software.png) | ![A Help guide for changing the video, with steps and a contents list](docs/screenshots/help.png) |

The pictures come from the Docker screenshot bench (`sim/docker`) with LOOP's default profile.

## Screen orientation

LOOP supports TVs mounted in different orientations (regular landscape, portrait, upside-down).

⚠️ CAUTION ⚠️ Setting screen rotation in Pi OS is not recommended. On Pi Connect screen sharing, the pointer
position in the viewer's window doesn't match a rotated screen, which makes remote mouse control difficult to use.
Leave the Pi's screen orientation at normal and adjust with LOOP's **How the TV is mounted** instead.

The `rotate` setting, its choices in LOOP Setup and Settings, `--idle-portrait` and `loop-idle-video --rotate` turn
the idle screen and the desktop picture only (never your videos, the Pi's screen or LOOP's windows).

LOOP doesn't rotate your videos automatically. Export them to match the orientation of your TV.

## Troubleshooting

Staff start with **Help** in Staff Display Tools. Administrators can check a display in service from the Raspberry
Pi Connect remote shell: see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for safe checks, what each command
does to a live display, and how to make a change last in Read-only Mode.

## Configuration

Two JSON files, read by [src/loop_profile.py](src/loop_profile.py), which lists every setting and its default:

| File | Holds | Where it lives |
| --- | --- | --- |
| `profile.json` | The organization's identity: name, website, how staff refer to the displays, desktop icon name, colors, video library name, branding notice | `profiles/<org>/` in this repo (LOOP's default, TemplePDX look: [profiles/default](profiles/default/profile.json)) |
| `site.json` | One deployment's private settings: the **video library link**, staff contact, each display's hostname, orientation and `rotate` (0, 90, 180 or 270), the data drive | The organization's private repository, never here ([example](profiles/default/site.example.json)) |

On a Pi both go in `~/loop/` (or `/etc/loop/`). Help guides use `{{dotted.key}}` placeholders filled from these
files. A missing file or setting falls back to a neutral default, and `tests/test_no_org_strings.py` fails if an
organization name, link or hostname is written into `src/`.

## Repository layout

| Path | Contents |
| --- | --- |
| `src/` | Player, Performance history, Staff Display Tools, admin windows, Help guides, privileged helper, setup scripts |
| `profiles/wth/` | William Temple House profile and branding assets (not open source; see TRADEMARKS.md) |
| `profiles/default/` | LOOP's default profile: TemplePDX.com branding (Twilight Ember), used when no organization profile is installed, plus an example site file |
| `assets/temple/` | Temple Consulting logos for the About window and this README |
| `packaging/` | Debian package and Pi Imager image builds |
| `sim/` | Test benches: Docker window screenshots and Raspberry Pi OS virtual machines |
| `tests/` | Unit tests and a Staff Tools window smoke test (no Pi or GTK needed); run on every push |
| `docs/` | Troubleshooting, roadmap, the hardware validation checklist, and the README screenshots |

## Requirements

Raspberry Pi 4 (2 GB is enough) or newer, Raspberry Pi OS (trixie) with the desktop, a USB drive for data, and
Raspberry Pi Connect for remote access.

⚠️ CAUTION ⚠️ Don't plug devices into the USB ports while a video loop is playing. Adding a new device may
temporarily disconnect the USB drive, interrupting playback. Only the idle screen is shown until a restart is
performed.

## Themes and accessibility

Staff Display Tools takes every color from the profile's `theme`. LOOP's default 'TemplePDX' theme can also be
used; organizations supply their own logos and color profile, or start from a packaged one with
`{"basedOn": "<name>"}`. Every theme must pass `tests/test_contrast.py` (WCAG 2.2 text and component contrast,
minimum text and target sizes).

Every window is designed for a 1280×720 screen and scaled for larger 16:9 screens (1.5× at 1080p, 3× at 4K), so it
looks the same on any HD television. Below 720p only the middle of a window scrolls; its buttons stay in view.

## Setup wizard and Settings

After `apt install`, **LOOP Setup** opens at the next login (or from the menu, or `loop-setup-wizard`). It asks for
the organization's details, the video library link, how the TV is mounted, the data drive, media, colors and
self-healing, checks everything (including WCAG contrast) and saves with the administrator password. The same pages
are in Staff Display Tools > **Settings** for later changes. Both write the same two files through `loop-setup`.

## Idle screen

The idle screen shows when there is no video to play, and when staff click **Show idle screen**. It can be a
picture or a video of your own (MP4, MOV, M4V or MKV, up to 500 MB). It always plays as an H.264 video, because VLC
showing a still picture is more compute-heavy than encoded video clips. `loop-setup` makes it from the profile's
idle art (or your own: `--idle-image`). A video keeps its length and sound; converting a long one on a Pi takes
several minutes. To convert a file by hand:

```bash
loop-idle-video picture-or-video.mp4
```

## Pi Imager image

```bash
packaging/build-pi-image.sh 2026-10-06-raspios-trixie-arm64.img.xz [profile ...]
```

Builds `dist/loop-pios_<version>_arm64.img.xz` from the official Raspberry Pi OS (64-bit) image with LOOP
installed. Write it with Raspberry Pi Imager (**Use custom**), with OS customisation as usual; LOOP Setup opens at
the first login. See [docs/HARDWARE_VALIDATION.md](docs/HARDWARE_VALIDATION.md).

## Package

```bash
packaging/build-deb.sh [profile ...]
```

On the Pi, one admin command installs and sets up a display:

```bash
sudo sh -c 'apt install ./loop-display_*_all.deb && loop-setup --profile <profile> --site site.json --drive /dev/sda --erase-drive'
```

`sudo apt remove loop-display` puts the display user's own settings back as they were before setup (VLC, Chromium
bookmarks and downloads, taskbar, desktop look), except anything changed since. `purge` also deletes LOOP's
settings and backup video. Videos on the USB drive are never touched.

## Tests

```bash
for t in tests/test_*.py tests/smoke_ui.py; do python3 "$t" || break; done
```

The same suite runs on GitHub Actions for every push. Window screenshots and Help pictures come from the Docker
bench in `sim/docker`; whole-system tests use the Raspberry Pi OS virtual machines in `sim/pios` (see
[sim/README.md](sim/README.md)).

## License

Code: [AGPL-3.0-or-later](LICENSE). William Temple House and Temple Consulting names and assets are excluded; see
[TRADEMARKS.md](TRADEMARKS.md).
