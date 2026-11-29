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

## 1.2.0

- The idle screen can be a video as well as a picture.
- Fixes: SSH at go-live, Performance history, Restart video, videos kept, burn-in tests that need a restart,
  saving settings, and the idle video after switching profiles.
- The **Pictures** tab is now **Media**.
- Rotated displays documented as not supported for now.

## Exploring: full-screen Staff Display Tools and Setup

Not scheduled; nothing is implemented. The goal is an experience on rails: one thing on screen, one task at each
step, no windows to juggle, and a clear switch from watching the video to working with the display.

**Shape to explore**

- One full-screen window for Staff Display Tools. Help, About, Display status, Performance history, Settings,
  Setup & burn-in and Update Software become pages in it, each with one way back.
- LOOP Setup in the same frame, so first-time setup and daily use look alike.
- A permanent **Home** button in the upper left corner of every page (Lucide `house` with the word Home), so there is
  always a way back to the main menu.
- When leaving a page would discard changes, a pop-up asks to **discard** them or **cancel** and stay on the page.
- One clear control that returns to the video. The 10-minute auto-close stays.
- Standard landscape only.

**Questions to answer with a prototype first**

- Do windows LOOP doesn't draw still appear in front on the Pi desktop: the administrator password dialog, the
  file chooser, the video library browser, the videos folder?
- True full screen, or a borderless window that fills the screen?
- How does staff or IT reach the desktop when they need it?
- How does it read over Raspberry Pi Connect screen sharing?
- Where does the logo go, now that Home takes the upper left corner?
- Should the discard pop-up be drawn inside the page, so it can't open behind the window?
- What happens to unsaved changes when the 10-minute auto-close runs out?

**Done means**

- Every page fits without scrolling or clipping at 1280×720, 1366×768, 1920×1080, 1920×1200 and 3840×2160,
  checked by the Docker screenshot run.
- Margins allow for a TV that crops its edges (overscan).
- Screens narrower than 1280 px are handled (see below), since there is no window to move.

## After 1.0

- **Settings:** burn-in default limits, advanced data-drive options, and removing one picture to go back to the
  profile's.
- **Rotated displays:** not supported for now, because Raspberry Pi Connect pointer positions don't match a rotated
  screen. Decide later whether to support them or remove the rotation choices, `--idle-portrait` and
  `loop-idle-video --rotate`.
- **USB data drive:** if the drive resets (for example when a device is plugged into the port beside it), the
  display stays on its idle screen until a restart. Possible work: reconnect the drive automatically and say so
  in Staff Display Tools.
- **Screens narrower than 1280 px:** windows keep their 1280×720 design, so smaller screens cut off the right side.
- **Docs:** generate a printable staff guide from the Help Markdown; an administrator guide.
- **Cleanup:** retire the original install scripts (`src/install*.sh`) and the older `sim/vm` test bench in favour
  of the package and `sim/pios`; reorganize `src/` into packages.
