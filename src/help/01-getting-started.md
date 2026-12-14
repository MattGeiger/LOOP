# Getting Started

What {{identity.displays_name}} do on their own, and how to open Staff Display Tools when you need them.

## What the Displays Do

Each display's Raspberry Pi plays its video on a loop by itself. It starts again after a power cut and keeps playing when the internet is down. You only need Staff Display Tools to **change the video** or to **check a problem**.

Use the **mouse only**. Keyboard shortcuts are unreliable over Raspberry Pi Connect.

## Before You Start

1. Sign in to **Raspberry Pi Connect**.
2. Open **Screen sharing** for the display you want to work on.

## Screen Orientation

A TV can be mounted in the **normal landscape** position, on its side or upside down. Choose which in **Settings > This display**, under **How the TV is mounted**. LOOP turns the idle screen and the desktop picture to match.

- **Videos are not turned for you.** For a TV on its side or upside down, they must be exported already turned to match.
- **Don't turn the screen in the Raspberry Pi's Screen Configuration.** Over Raspberry Pi Connect, the pointer on your computer wouldn't line up with the turned screen, so clicks would land in the wrong place.
- **Staff Display Tools is not turned.** It looks turned on the TV itself, and normal on your computer over Raspberry Pi Connect.

## Open Staff Display Tools

![The taskbar with the Staff Tools icon at the top left](images/taskbar-launcher.png)

1. **Double-click the video** to leave full screen. The taskbar appears at the top.
2. Click the **Staff Tools icon** at the top left of the taskbar, or double-click **{{identity.launcher_name}}** on the desktop.
3. Click a button **once**. It turns **yellow** and says what it is doing. Extra clicks are ignored, so wait for the message under the buttons.
4. When you finish, click **Start fullscreen playback**.

Staff Display Tools fills the screen, and the video pauses while it is open. It carries on when you click **Start fullscreen playback**. (During a burn-in test the video keeps playing behind it.)

![Staff Display Tools with its six buttons](images/main-window.png)

Video playback resumes automatically if Staff Display Tools is idle for 5 minutes, even with Help or Settings open, so it never stays on the public screen.

**About**, **Release Notes**, **Display status** and **Performance history** open on top of the window. Close one with the round **×** at its top right, or click outside it.

## Search Help

Type a word in the bar at the top of Help to find the sections that mention it, then click a result. **Clear search** goes back to where you were.

The **version** under the heading (for example "Version 1.3.0") opens **Release Notes**: what changed in each update, newest first.
