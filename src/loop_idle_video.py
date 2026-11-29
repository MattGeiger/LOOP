#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""loop-idle-video: turn an idle-screen picture or video into the idle video (installed as /usr/bin/loop-idle-video).

VLC showing a still picture redraws it in software and runs the Pi hotter, with more power, than playing an
H.264 video, which the Pi decodes in hardware. So LOOP always plays the idle screen as a video: a 60-second loop
at 2 frames per second, 1920 x 1080 (the picture is scaled to fit and centred on the theme's background colour,
never stretched), no sound. A still picture compresses to a few hundred kilobytes.

An idle screen can also be a video of your own. It keeps its length and sound, and is made into H.264 at 1920 x 1080
(at most 30 frames per second), turned and centred the same way. A video that already is all of that is copied as is.

  loop-idle-video picture-or-video [-o out.mp4] [--rotate 0|90|180|270] [--seconds 60]
      Convert one file. --seconds applies to pictures only. --rotate turns it clockwise first (for a TV mounted on its side or upside down;
      the Pi's own output always stays landscape). Also writes a matching still (.png) for the desktop.
  loop-idle-video --auto [--force]
      For this display (run by loop-setup as root): make the idle video for its rotation from the profile's
      idle art, into /var/lib/loop/idle. Skipped when it was already made from the same file and settings.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loop_profile  # noqa: E402

WIDTH, HEIGHT, FPS, SECONDS = 1920, 1080, 2, 60
TURN = {0: [], 90: ["transpose=clock"], 180: ["hflip", "vflip"], 270: ["transpose=cclock"]}


def filters(rotate, background):
    color = "0x" + background.lstrip("#")
    return ",".join(TURN[rotate] + [
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease",
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color={color}",
        "format=yuv420p"])


def is_video(path):
    return os.path.splitext(path)[1].lower().lstrip(".") in loop_profile.VIDEO_TYPES


def plays_as_is(src):
    """True for a video the Pi already decodes in hardware at the screen's size: H.264, 1920 x 1080, 4:2:0, at most
    30 frames per second, with no rotation flag, and AAC (or no) sound, in an MP4."""
    if os.path.splitext(src)[1].lower() not in (".mp4", ".m4v"):
        return False
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                              "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate:stream_side_data=rotation",
                              "-of", "json", src], capture_output=True, text=True, check=True, timeout=60).stdout
        streams = json.loads(out)["streams"]
        v = next(s for s in streams if s["codec_type"] == "video")
        num, den = (int(x) for x in v["r_frame_rate"].split("/"))
        return (v["codec_name"] == "h264" and (v["width"], v["height"]) == (WIDTH, HEIGHT)
                and v["pix_fmt"] == "yuv420p" and den > 0 and num / den <= 30.01
                and not any(d.get("rotation") for d in v.get("side_data_list", []))
                and all(s["codec_name"] == "aac" for s in streams if s["codec_type"] == "audio"))
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
        return False


def convert(src, out, rotate=0, seconds=SECONDS, background=None):
    """Write out (MP4) from a picture or a video, and a still next to it (same name, .png). Returns out."""
    if rotate not in TURN:
        raise SystemExit(f"loop-idle-video: --rotate must be 0, 90, 180 or 270 (not {rotate})")
    if not os.path.isfile(src):
        raise SystemExit(f"loop-idle-video: no file at {src}")
    if not shutil.which("ffmpeg"):
        raise SystemExit("loop-idle-video: ffmpeg is not installed")
    background = background or loop_profile.theme().get("bg_start", "#000000")
    vf = filters(rotate, background)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = out + ".part.mp4"
    still = os.path.splitext(out)[0] + ".png"
    encode = ["-c:v", "libx264", "-profile:v", "high", "-level", "4.0", "-movflags", "+faststart"]
    if not is_video(src):
        cmd = ["-loop", "1", "-framerate", str(FPS), "-i", src, "-t", str(seconds), "-vf", vf, *encode,
               "-preset", "medium", "-tune", "stillimage", "-crf", "18", "-r", str(FPS), "-an"]
    elif rotate == 0 and plays_as_is(src):
        cmd = None
    else:
        cmd = ["-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-vf", vf, *encode, "-preset", "veryfast", "-crf", "20",
               "-fpsmax", "30", "-c:a", "aac", "-b:a", "128k"]
    try:
        if cmd is None:
            shutil.copyfile(src, tmp)
        else:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd, tmp], check=True)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    # The still for the desktop: the picture itself, or the video's first frame (already turned and sized).
    frame = ["-i", out] if is_video(src) else ["-i", src, "-vf", vf.replace(",format=yuv420p", "")]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *frame, "-frames:v", "1", "-update", "1", still], check=True)
    for f in (out, still):
        os.chmod(f, 0o644)
    return out


def source_stamp(src, rotate):
    """What an idle video was made from. Compared instead of file times: a profile's art can be older than the
    video made from the previous profile's."""
    st = os.stat(src)
    return {"source": os.path.abspath(src), "size": st.st_size, "mtime": st.st_mtime, "rotate": rotate,
            "background": loop_profile.theme().get("bg_start", "#000000")}


def auto(force=False):
    rot = loop_profile.display()["rotate"]
    src = loop_profile.idle_source(rot)
    if not src:
        print("loop-idle-video: the profile has no idle picture; the packaged idle screen is used")
        return 0
    out = loop_profile.idle_generated(rot)
    stamp, stamp_file = source_stamp(src, rot), os.path.splitext(out)[0] + ".json"
    try:
        with open(stamp_file) as f:
            made_from = json.load(f)
    except (OSError, ValueError):
        made_from = None
    if not force and os.path.isfile(out) and made_from == stamp:
        print(f"loop-idle-video: idle video up to date ({os.path.basename(out)}, rotated {rot}°)")
        return 0
    convert(src, out, rot)
    with open(stamp_file, "w") as f:
        json.dump(stamp, f)
    for old in os.listdir(loop_profile.IDLE_DIR):  # videos made for an earlier rotation
        if old.startswith("idle-screen-r") and not old.startswith(f"idle-screen-r{rot}."):
            os.remove(os.path.join(loop_profile.IDLE_DIR, old))
    print(f"loop-idle-video: made {out} from {os.path.basename(src)} (rotated {rot}°, "
          f"{os.path.getsize(out) // 1024} KB)")
    return 0


def main():
    ap = argparse.ArgumentParser(prog="loop-idle-video", description=__doc__.split("\n\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("picture", nargs="?")
    ap.add_argument("-o", "--output")
    ap.add_argument("--rotate", type=int, default=0, choices=sorted(TURN))
    ap.add_argument("--seconds", type=int, default=SECONDS)
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.auto:
        return auto(a.force)
    if not a.picture:
        ap.error("give a picture or a video, or --auto")
    out = a.output or os.path.splitext(a.picture)[0] + (f"-r{a.rotate}" if a.rotate else "") + ".mp4"
    convert(a.picture, out, a.rotate, a.seconds)
    print(f"loop-idle-video: made {out} ({os.path.getsize(out) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
