# Changelog

All notable changes to LOOP. Versions follow [semantic versioning](https://semver.org/).

## [Unreleased]

## [1.3.0] · 2026-11-30

Full-screen Staff Display Tools and LOOP Setup, and a display that heals itself after restarts and power cuts.
The first release since 1.1.0: it includes everything listed under 1.2.0.

### Added

- A **Read/write Mode** warning in Staff Display Tools that opens Update Software on **Set Read-only Mode**.
- A search bar in Help that highlights the searched words in results and guides, and a fade at the bottom of a
  guide while there is more to scroll.
- Large `circle-arrow-left` / `circle-arrow-right` buttons at the sides of LOOP Setup and Settings, with
  **Back to Home** on the first page; a **Current settings** choice on the Start page.
- If VLC twice stops soon after starting, the player tries XWayland, and remembers the way that works until VLC
  or the graphics packages change.
- An unfinished update holds the video for at most 5 minutes once nobody is working on it.
- A video left paused with Staff Display Tools closed plays again after 10 seconds.

### Changed

- Staff Display Tools and LOOP Setup are full screen.
- Staff Display Tools closes itself after 5 minutes without use (was 10), even with Help, Settings or an admin
  window open; only a running step keeps it open. LOOP Setup does the same once a display is set up.
- **Show idle screen** lasts until **Resume video** or a restart: after a restart the chosen video plays again.
- Renamed **Finish setup (go live)…** to **Go live now**.
- Renamed **Skip updates & set Read-only Mode** to **Skip & reset Read-only Mode**.
- More room between the screen edges, the side arrows and the page in LOOP Setup and Settings.
- The links on Update Software pages are stacked with a shared left edge.
- Every full page has its title and a line about its purpose at the upper left.
- **Save settings** is on every Settings page and stays muted until something changes.
- After an update restart the video plays again; Update Software opens once to ask for **Set Read-only Mode**.
- About, Release Notes, Display status and Performance history open as cards over the blurred page, closed with a
  `circle-x` at the top right.
- **Close** is in the bottom right button row of every full page. LOOP Setup and Settings have
  **Quit without saving**. Help has **Return to Staff Display Tools**.
- An update in Read/write Mode no longer ends with **Done**: it offers **Set Read-only Mode**, and staying in
  Read/write Mode takes a deliberate double click. **Cancel** became **Cancel and set Read-only Mode**.
- **Get a new video** opens the library again when a browser is already running.
- Shorter About description; Help says "Raspberry Pi" where it means the device.
- The package depends on `python3-pil` (the blur).

### Fixed

- Update Software buttons no longer stretch to the height of the links beside them.
- After Staff Display Tools was opened by the player (during an update) and then closed, the video stayed
  paused until the player restarted: the closed window still looked open. Lock checks now ignore finished
  and reused process numbers.
- Typing in Help's search bar after reading a guide no longer stops after the first letter.
- Updating a display that was already in Read/write Mode could end without Read-only Mode being set.
- A restarted player is paused as soon as it starts while Staff Display Tools is open.
- The video no longer stays held when Read-only Mode fails to turn on after an update.
- Staff Display Tools pauses the video before it appears, so the video window can't land on top of a page.
- Test VM: a restart no longer outruns the rebuild of its boot menu, so Read-only Mode takes effect.

## [1.2.0] · not released

The idle screen can be a video, and a round of fixes. Built and tested on the VM (2026-11-28) but never released
to displays; 1.3.0 ships these changes.

### Added

- The idle screen can be your own video (MP4, MOV, M4V or MKV, up to 500 MB) as well as a picture, in LOOP Setup,
  Settings and `loop-setup --idle-image` / `--idle-portrait`. It keeps its length and sound, and is turned and
  sized for the display; a 1920 x 1080 H.264 video on a landscape display is used as it is.
- `loop-idle-video` accepts videos.

### Changed

- The **Pictures** tab in LOOP Setup and Settings is now **Media**.
- Documented that rotated displays are not supported for now: Raspberry Pi Connect pointer positions don't match a
  rotated screen. The orientation settings are unchanged.

### Fixed

- Going live from Read-only Mode now turns SSH off on the SD card. Before, SSH could come back at the restart.
  **Check displays that went live with 1.1.0 or earlier:** `loop-maintenance status` shows whether SSH is on.
- **Performance history** shows data again; it stopped on a missing import and reported no data.
- **Restart video** brings the video back while Staff Display Tools is open, which stays in front.
- **Show idle screen** and **Resume** no longer start playback behind Staff Display Tools while it is open.
- **Videos kept on the display** is applied; the player always kept three.
- A burn-in test that needs a restart is no longer stopped before the restart happens.
- Opening Staff Display Tools during a burn-in test no longer pauses the video and fails the test.
- Saving settings keeps a custom profile's branding notice and extra theme colors.
- Saving twice in Settings can no longer erase the data drive, or reset the pictures, a second time.
- Switching to another starting profile remakes the idle video.
- Staff Display Tools opened by the player stays open when the player restarts.
- `loop-maintenance` usage lists every command, and the older install scripts copy every module.

## [1.1.0] · 2026-11-25

A shared visual language for every window: icons with fixed meanings, clickable setup steps, and consistent
wording. [docs/DESIGN_LANGUAGE.md](docs/DESIGN_LANGUAGE.md) describes it.

### Added

- Lucide icons on every button, card, link, step and tab, from one icon table (`src/ui_icons.py`). Each icon is
  drawn in its control's text color at the window's scale, and a spinning loader replaces it while a control
  works. The icons are bundled in `src/icons/` (Lucide 1.80.0; GitHub from 1.0.0; ISC License), and Lucide is
  credited in About.
- LOOP Setup's steps are clickable. Completed steps open again; a step opens only once the one before it is
  complete, and later steps are muted and ignore clicks.
- Settings tabs and Update Software's steps show the same icons. Update Software's steps stay progress markers.
- Tests: `test_icons.py` keeps the icon table, the bundled icons and the design document in step;
  `test_contrast.py` checks icon colors for 3:1 contrast.

### Changed

- Renamed: **Done – back to fullscreen** is now **Start fullscreen playback**; **Finish Setup (Go Live)** is now
  **Finish setup (go live)**; **Performance History** is now **Performance history**; the **Setup & burn-in**
  button is now **Setup & Burn-in**.
- Update Software's steps are now **Read/write Mode**, **Check for updates**, **Set Read-only Mode** and
  **Return to video**.
- Update Software's buttons:
  - **Enable Read-Only Mode** is now **Set Read-only Mode**.
  - **Skip updates – Enable Read-Only Mode** is now **Skip updates & set Read-only Mode**.
  - **Finish – resume video** is now **Cancel** on the update step and **Done** when updates are finished.
  - **Check For Updates** is now **Check for updates**, and **Update All** is now **Update all**.
- Wording is in sentence case, apart from a short list of proper terms (for example Read-only Mode and Setup
  Mode).

## [1.0.0] · 2026-11-25

First release.

### Playback

- VLC starts at login and loops the newest finished video in the data drive's `videos` folder. Partial downloads
  are ignored, and a new video starts when the current loop ends.
- Fallback chain: the newest USB video, then a backup video, then the idle screen.
- The idle screen plays as a 60-second H.264 video made from a picture, turned 0, 90, 180 or 270 degrees for the
  display's mounting.
- The player pauses and leaves fullscreen while Staff Display Tools is open, and resumes afterwards. It returns to
  fullscreen two minutes after someone leaves it.

### Staff Display Tools

- A mouse-only control window: Get a new video, Open videos folder, Show idle screen, Restart video, Display status,
  Performance History, Help, About, Release Notes and Settings.
- Instant feedback on every click; repeat clicks are ignored while an action runs.
- Help guides in Markdown with screenshots, filled in from the profile and site settings.
- One 1280×720 layout, scaled for 1080p and 4K.

### Setup and maintenance

- The LOOP Setup wizard opens at the first login, and the same pages are available later as Settings. They cover
  the organization, video library link, display mounting, the USB data drive, pictures and colors. Everything is
  checked before saving with the administrator password.
- Setup Mode: a burn-in test with a configurable length and limits for temperature, memory, dropped frames and
  uptime, judged automatically. A finished or failed test can be changed and rerun. **Finish Setup (Go Live)**
  completes setup.
- Read-only mode keeps the operating system on the SD card read-only (overlayroot with `recurse=0`). Videos, state
  and Performance History are written directly to the USB data drive.
- Update Software switches to read/write mode, installs updates, and returns to read-only mode, with the video held
  on the idle screen throughout.
- Performance History records temperatures, throttling, memory and VLC frame statistics every 5 seconds.

### Profiles and appearance

- Organization settings live in `profile.json` (identity and theme) and `site.json` (deployment settings), with
  `basedOn` to start from a packaged profile. No organization text is hard-coded in `src/`.
- WCAG 2.2 contrast checks, with one-click readable-shade suggestions (OKLCH) and a custom two-tone background.
- The desktop, wallpaper, title bars, taskbar colors and boot screen follow the profile. Taskbar colors are written
  to a user copy of the Pi OS theme, so they survive restarts.

### Packaging

- `loop-display` Debian package for Raspberry Pi OS (trixie): install, `loop-setup`, and removal that restores the
  desktop user's settings.
- Pi Imager image built from the official Raspberry Pi OS image, with a `cloudinit-rpi` repository file so Imager's
  OS customisation works.
- Locked-down Chromium: private windows only, downloads go to the data drive, a library bookmark, and no keyring
  prompt.

### Development

- Unit tests, a GTK window smoke test, and CI on every push.
- A Docker GTK screenshot bench that also generates the Help pictures.
- Raspberry Pi OS virtual machines for whole-system tests.
