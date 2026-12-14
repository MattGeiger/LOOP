# LOOP roadmap

## 1.0

- Zero-touch playback of the newest video on the USB data drive, with a backup video and a branded idle screen.
- Staff Display Tools: mouse-only, instant feedback, Help with screenshots, Display status, Performance History.
- Setup Mode with configurable burn-in tests, going live, and Update Software with Read-only Mode around it.
- Profiles and site files for any organization, a setup wizard and Settings, WCAG 2.2 contrast checks with
  readable-shade suggestions.
- A Debian package that installs and removes cleanly, and a Pi Imager image with LOOP's boot screen.
- Tests and CI on every push.

## 1.1.0

A shared visual language: Lucide icons on every interactive control, clickable LOOP Setup steps, and consistent
wording. See [DESIGN_LANGUAGE.md](DESIGN_LANGUAGE.md) for the icon table, the rules, and the renamed controls.

- An icon table in code, read by Staff Display Tools, LOOP Setup, Settings, Setup & burn-in and Update Software.
- Lucide SVGs bundled in `src/icons/`, drawn in each control's text color at the window's scale, with a spinner
  while a control is busy. Lucide is credited in About.
- LOOP Setup steps become clickable. A step opens once the step before it is complete; until then it is muted and
  ignores clicks.
- Update Software's steps get icons and new names, and stay non-clickable progress markers.
- Renamed controls in sentence case. Help, the Help pictures and the README pictures are updated to match.
- `test_contrast.py` checks icons for WCAG's 3:1 contrast.

## 1.2.0 (not released; shipped in 1.3.4)

- The idle screen can be a video as well as a picture.
- Fixes: SSH at go-live, Performance history, Restart video, videos kept, burn-in tests that need a restart,
  saving settings, and the idle video after switching profiles.
- The **Pictures** tab is now **Media**.
- Rotated displays documented as not supported for now. (Since corrected: see After 1.0.)

## 1.3.0: full-screen Staff Display Tools and Setup (not released; shipped in 1.3.4)

Includes 1.2.0. Evaluated on the VM; to be tested on one Pi before the others. The goal is an experience on rails: one thing on screen, one task at each
step, no windows to juggle, and a clear switch from watching the video to working with the display. Standard
landscape only.

**Built**

- Staff Display Tools and LOOP Setup in true full screen.
- About, Release Notes, Display status and Performance history as cards over a blurred, darkened page.
- One placement for the way out on every screen ([design language](DESIGN_LANGUAGE.md), Navigation).
- A Read/write Mode warning, and updates that always lead to **Set Read-only Mode**.
- Help search with highlighted words and a scroll fade; side arrows in LOOP Setup and Settings.
- Titles and purpose lines at the upper left of every page.
- Self-healing: windows close after 5 idle minutes, an unfinished update never holds the video for good, the
  player remembers how VLC can draw, and a restart always returns to the chosen video.

**Ideas to judge after trying the first pass** (not decisions)

- A Home button, if getting back to the main menu turns out to need more than Close.
- One window with pages, if full-screen windows over one another feel like piling up.
- A way to show the Pi desktop and come back. Minimizing a full-screen window and restoring it works; without a
  taskbar, a minimized browser or videos folder may otherwise be out of reach.

**Tested on the VM** (1920×1080)

- The administrator password dialog, file chooser, color picker, browser and videos folder appear centered and in
  front of a full-screen window.

**Still to do**

- Check every screen at 1280×720, 1366×768, 1920×1200 and 3840×2160, with margins for a TV that crops its edges.
- A real Pi, including Raspberry Pi Connect.

## 1.3.4: self-healing settings and a burn-in that checks playback (released 2026-12-06)

A burn-in test of 1.1.0 could pass on temperature, memory and dropped frames with the video paused for days.
1.3.4 makes the test check that the video was really playing, and adds the self-healing needed to keep it
playing. Released after passing a 96-hour burn-in on two Raspberry Pi 4 displays in Read-only Mode. (1.3.1 to 1.3.3 were test builds. 1.3.3
corrected how dropped frames are counted when the video loops; its weekly Pi restart looped in Read-only Mode,
because a Pi has no clock battery, which 1.3.4 fixes.)

**Built**

- A Self-healing step in LOOP Setup and Settings: playback watchdog, VLC's keyboard and mouse pause turned off,
  a daily VLC restart at a chosen time, and a weekly Pi restart on a chosen day and time.
- A burn-in playback rule (share of time playing, longest stop), playing hours in the report, and a verdict saved
  when the time is up.
- Frames counted correctly across each loop of the video.
- A No TV connected warning, and a package check that keeps an organization's profile.
- The weekly Pi restart only after 24 hours of uptime, and the clock at boot from the data drive.
- Pop-ups that appear at once on a Pi, and fewer writes to the USB data drive.

**Checked in the burn-in** (two Pi 4 displays, Read-only Mode, 96 hours, every rule on)

- The weekly Pi restart ran once after a day of uptime. When the network then set the clock it passed the
  restart time again, and the 24-hour rule skipped it: no loop. The restart counted as planned.
- Four daily VLC restarts, each with the video back in 10–15 seconds. VLC still grows about 5–6 MB an hour, so
  the daily restart keeps it near 70–210 MB (it reached 442 MB in the 1.1.0 burn-in, which had no restart).
- The Read-only layer: about 135 MB at boot, then about 5 MB a day.
- The video never paused (100.0% playing, longest stop 5 s), so the watchdog had nothing to do.
- About and the other pop-ups open at once on a Pi.

**Still to check**

- After a weekly restart, the first samples can carry times a few seconds earlier than the last ones before it
  (the restored clock is up to a minute behind), and the burn-in report then lists the restart more than once.

## 1.3.5: clearer guidance

- Help, LOOP Setup and the docs agree on TVs mounted on their side or upside down.
- A troubleshooting guide for a display in service ([TROUBLESHOOTING.md](TROUBLESHOOTING.md)).

## After 1.0

- **Settings:** burn-in default limits, advanced data-drive options, and removing one picture to go back to the
  profile's.
- **TVs on their side or upside down:** supported through **How the TV is mounted**, which turns the idle screen
  and the desktop picture only. The Pi's screen stays at normal, because Raspberry Pi Connect pointer positions
  don't match a rotated screen, and videos are exported to match the TV. Still to check on a real turned TV.
- **USB data drive:** if the drive resets (for example when a device is plugged into the port beside it), the
  display stays on its idle screen until a restart. Possible work: reconnect the drive automatically and say so
  in Staff Display Tools.
- **Screens narrower than 1280 px:** windows keep their 1280×720 design, so smaller screens cut off the right side.
- **Docs:** generate a printable staff guide from the Help Markdown; an administrator guide.
- **Cleanup:** retire the original install scripts (`src/install*.sh`) and the older `sim/vm` test bench in favour
  of the package and `sim/pios`; reorganize `src/` into packages.
