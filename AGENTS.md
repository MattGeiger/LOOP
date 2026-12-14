# Agent guide

LOOP (Local Outreach on Pi) turns a Raspberry Pi and a TV into an outreach display that loops an organization's
video by itself.
Read [README.md](README.md) and [docs/ROADMAP.md](docs/ROADMAP.md) first.

## Rules

- This repository is public. Never commit credentials, home-network addresses, device logs, session
  transcripts, browser profiles or production media. Keep documentation to development: no deployment
  narrative or operational data. Deployment notes belong in the organization's own private repository.
- Organization-specific values (names, logos, colors, wording, the video library URL, device names) belong in a
  profile under `profiles/`, never hard-coded in `src/`.
- Icons and wording follow [docs/DESIGN_LANGUAGE.md](docs/DESIGN_LANGUAGE.md). Icons are a visual language, not
  decoration: each one has a fixed meaning, comes from the shared icon table, and every control shows an icon
  plus text. Check new controls, windows and workflows against it. Use sentence case except the proper terms it
  lists, and American English spelling. If a new meaning or a casing question comes up, ask the maintainer
  before adding it.
- Keep the display mouse-only: keyboard shortcuts are unreliable over Pi Connect from a Mac. Every control
  shows immediate feedback and ignores repeat clicks while busy.
- Screen rotation (see README, Screen orientation): keep both Pi outputs, and LOOP's windows, in normal landscape.
  Never rotate the screen in Raspberry Pi OS or suggest it: Pi Connect pointer positions don't match a rotated
  screen. A TV mounted on its side or upside down is supported through LOOP's **How the TV is mounted** (`rotate`)
  setting, which turns only the idle screen and the desktop picture (and moves the desktop Staff Tools icon). LOOP
  never turns staff videos; they are exported to match the TV. Rotation features must keep this split.
- Privileged actions go only through the root helper and its polkit action, behind the administrator password.
- Run the tests in `tests/` before committing. Changes that touch a live display are tested on one device first.
- Code is AGPL-3.0-or-later; add the SPDX header used in LOTTO and FEED to new source files.

## Helping with a display in service

Follow [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). Displays are reached through the Raspberry Pi Connect
remote shell, not SSH, which is normally off. Start with its safe checks, and ask before anything that restarts the
Pi or stops the video.

## Attribution

Matt Geiger, Temple Consulting, LLC. is the creator. Credits in the About window follow LOTTO and FEED.
