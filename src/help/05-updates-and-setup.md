# Updates and Setup

First setup, settings, software updates, burn-in testing and going live. Every step that changes the display asks for the administrator password.

## First Setup

After LOOP is installed, **LOOP Setup** opens by itself at the next login (it is also in the Raspberry Pi menu under **Preferences**). It walks through eight steps: where to start from, your organization, the link to your video library, how this TV is mounted (keep **Landscape (normal)**) and which USB drive holds the videos, your logo, icon and idle screen (a picture or a video), your colors, self-healing, and a final review. **Help** and **About** are at the bottom left of every step, and **Quit without saving** leaves without changing anything. Click a step at the top to go back to it, or forward to a step you have already completed; steps further on stay grey until the ones before them are done.

![LOOP Setup, the first step](images/setup-wizard.png)

On the **Colors** step every color is checked for readable contrast. If one is too light or too dark, a **Use readable** button offers the nearest shade of the same color that passes; the preview shows the result.

The **Self-healing** step decides how the display puts its video right by itself, with nobody there. We recommend keeping all four on:

- **Playback watchdog:** if the video stops or freezes for 30 seconds, LOOP plays it again, and restarts VLC if that doesn't help.
- **Turn off VLC's keyboard and mouse pause:** VLC's own keys and controls can't pause or stop the video. Double-click still leaves fullscreen, so you can still reach Staff Display Tools.
- **Daily VLC restart:** the video player restarts every day at the time you choose beside the switch, which takes a few seconds and keeps its memory use low. Pick a time when the store is closed.
- **Weekly Pi restart:** the whole Pi restarts once a week on the day and at the time beside the switch, which takes about two minutes. In Read-only Mode everything the system writes is kept in memory until the next restart, so this clears it before it fills up. It waits while someone is working on the display or an update is under way, and it is skipped that week if the Pi has already restarted in the last 24 hours. Leave at least half an hour after the daily VLC restart.

![The Self-healing step: four switches, each with its times and what it does beside it](images/self-healing.png)

A video paused with Staff Display Tools closed always plays again after 10 seconds, whatever these settings say.

![A color that is hard to read, with its readable shade offered](images/wizard-colors.png)

## Update Software

Click **Update Software** next to **Start fullscreen playback** and follow the steps. The display switches to Read/write Mode and restarts, installs updates, restarts, then returns to Read-only Mode and restarts again. The video stays on the idle screen while updates are installed. If an update is left unfinished, for example after a power cut, the video plays again after 5 minutes. After the restart that follows, the video plays again and Staff Display Tools opens to ask for **Set Read-only Mode**. Every update ends with that step.

![Update Software, step 1](images/update-software.png)

- **Update all** is recommended. You can also choose groups: Raspberry Pi OS & security, VLC, Raspberry Pi Connect, or Chromium.
- If the window was closed, open Staff Display Tools again and click **Update Software** to continue from the same step.
- If the power went out during an install, the next start offers **Repair**.
- **Cancel and set Read-only Mode** stops an update and protects the Raspberry Pi again.
- While LOOP is in Read/write Mode, Staff Display Tools shows a warning at the bottom left. Click it to go straight to **Set Read-only Mode**.
- **Resume video without read-only** is not recommended: losing power in Read/write Mode can corrupt the storage card.

## Setup and Burn-in

A **SETUP MODE** banner means the display is still being tested. Click **Setup & Burn-in** to set the test length and limits, then **Start burn-in test**. The window shows progress, the highest readings and any failed check. Besides temperature, memory and dropped frames, the test checks that the video was really playing: it fails if the chosen video (not the idle screen) played less than 95% of the time, or stopped for more than 2 minutes at once. The result says how many hours the video played. A planned daily VLC restart or weekly Pi restart doesn't count against the test, and the result is saved when the time is up, even if nobody is looking.

![Setup & Burn-in](images/setup-burnin.png)

## Settings

Click **Settings** at the bottom of Staff Display Tools to change anything you chose in LOOP Setup: the organization details, the video library link, how this TV is mounted (keep **Landscape (normal)**; turned screens are not supported for now), the logo and icon pictures, the idle screen (a picture or a video), the colors, and self-healing. Click a page at the top, or use the large arrows at the left and right edges. **Start** keeps your **Current settings** or goes back to **LOOP standard settings (Default)** (or an organization's), and can also switch back to that set's pictures; **Open LOOP Setup** there runs the whole setup again, step by step. The **Colors** tab also sets the Staff Tools window's two-tone background. **Save settings** lights up once you change something, and asks for the administrator password. While a change is unsaved the way out says **Quit without saving**, which leaves your changes behind; otherwise, including after you save, it says **Quit settings**. Settings can only be saved while Read-only Mode is off: in Read-only Mode, Settings sends you to **Update Software**, which turns it off for you and offers **Change settings** once it is off.

![Settings, Video library page](images/settings.png)

## Going Live

When a test passes, click **Go live now**. It turns off SSH (recommended), turns on Read-only Mode, switches to Production Mode with 24 hours of Performance history, and restarts.

## Command Line

In the Pi Connect remote shell, **loop-maintenance status** shows the mode, update step and burn-in test, and **loop-maintenance burnin** prints the test report.
