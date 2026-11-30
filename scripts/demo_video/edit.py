"""Edits recorded scenes into a finished demo video with ffmpeg.

Cuts the model's thinking time, speeds up typing, adds a caption bar and title
cards. Every frame of the app is real footage from record.py.

Usage:  python scripts/demo_video/edit.py            # media/vexn-demo.mp4
        python scripts/demo_video/edit.py --short    # media/vexn-demo-short.mp4
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "media" / "raw"
FONT = "/usr/share/fonts/google-noto/NotoSans-Regular.ttf"
FONT_BOLD = "/usr/share/fonts/google-noto/NotoSans-Bold.ttf"
BG = "0x0b0d11"
W, H, FPS = 1920, 1080, 30
# The app is shown at 90% with a caption bar underneath, so captions never cover the chat.
VW, VH, VX, VY = 1728, 972, 96, 14

TYPE_SPEED = 1.75  # typing plays faster than real time
MAX_WAIT = 0.5     # model thinking time is cut to this

CARDS = {
    "intro": ("VEXN Receptionist", "One AI agent platform. Two real clients. Opposite needs."),
    "northstar": ("Northstar Utility Group", "Public website assistant  ·  Customers and staff  ·  Azure"),
    "birchcare": ("Birch Care Group", "Internal assistant for the director  ·  On-prem: data stays in the building"),
    "outro": ("github.com/vexn999/vexn-receptionist",
              "Python  ·  FastAPI  ·  Azure AI Foundry  ·  AI Search  ·  Cosmos DB  ·  Docker  ·  CI"),
}
# Short cut for the ~35s demo slot in the application video.
SHORT_SKIP_CAPTIONS = {"Agent: collects what it needs for a quote request"}
SHORT_MAX = {"hold": 1.8, "reply": 3.4}
SHORT_CARD_SECONDS = 1.6

FULL = ["card:intro", "card:northstar", "northstar", "staff", "card:birchcare", "birchcare", "card:outro"]
SHORT = ["card:northstar", "northstar", "staff", "card:birchcare", "birchcare"]


def run(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def text_file(tmp: Path, name: str, text: str) -> str:
    # drawtext reads from a file so captions need no escaping.
    path = tmp / f"{name}.txt"
    path.write_text(text, encoding="utf-8")
    return str(path)


ENCODE = ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
          "-r", str(FPS), "-an"]


def card(tmp: Path, key: str, seconds: float = 2.4) -> Path:
    title, subtitle = CARDS[key]
    t, s = text_file(tmp, f"{key}-t", title), text_file(tmp, f"{key}-s", subtitle)
    out = tmp / f"card-{key}.mp4"
    vf = (f"drawtext=fontfile={FONT_BOLD}:textfile={t}:fontsize=76:fontcolor=white:"
          f"x=(w-tw)/2:y=h/2-th-22,"
          f"drawtext=fontfile={FONT}:textfile={s}:fontsize=38:fontcolor=0x9aa0aa:"
          f"x=(w-tw)/2:y=h/2+26,"
          f"drawbox=x=(iw-120)/2:y=ih/2-4:w=120:h=4:color=0x7c5cff:t=fill,"
          f"fade=in:st=0:d=0.3,fade=out:st={seconds - 0.3}:d=0.3")
    run(["-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}:d={seconds}:r={FPS}",
         "-vf", vf, *ENCODE, str(out)])
    return out


def segments(events: list[dict], short: bool = False) -> list[tuple[float, float, float, str]]:
    """(start, end, speed, caption) for each kept piece of footage."""
    kept = []
    for e in events:
        start, end = e["start"], e["end"]
        if short:
            if e["caption"] in SHORT_SKIP_CAPTIONS:
                continue
            end = min(end, start + SHORT_MAX.get(e["kind"], end - start))
        if e["kind"] == "type":
            kept.append((start, end, TYPE_SPEED, e["caption"]))
        elif e["kind"] == "wait":
            if end - start > 0.05:
                kept.append((max(start, end - MAX_WAIT), end, 1.0, e["caption"]))
        else:
            kept.append((start, end, 1.0, e["caption"]))
    return kept


def scene(tmp: Path, name: str, short: bool = False) -> Path:
    events = json.loads((RAW / f"{name}.json").read_text())
    parts, labels = [], []
    for i, (start, end, speed, caption) in enumerate(segments(events, short)):
        cap = text_file(tmp, f"{name}-{i}", caption)
        parts.append(
            f"[0:v]trim=start={start}:end={end},setpts=(PTS-STARTPTS)/{speed},fps={FPS},"
            f"scale={VW}:{VH},pad={W}:{H}:{VX}:{VY}:color={BG},"
            f"drawtext=fontfile={FONT}:textfile={cap}:fontsize=36:fontcolor=white:"
            f"x=(w-tw)/2:y={VY + VH}+({H - VY - VH}-th)/2[v{i}]"
        )
        labels.append(f"[v{i}]")
    graph = ";".join(parts) + f";{''.join(labels)}concat=n={len(labels)}:v=1:a=0,fade=in:st=0:d=0.25[out]"
    out = tmp / f"scene-{name}.mp4"
    run(["-i", str(RAW / f"{name}.webm"), "-filter_complex", graph, "-map", "[out]",
         *ENCODE, str(out)])
    return out


def main(short: bool) -> None:
    plan = SHORT if short else FULL
    out = ROOT / "media" / ("vexn-demo-short.mp4" if short else "vexn-demo.mp4")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        clips = [card(tmp, item[5:], SHORT_CARD_SECONDS if short else 2.4)
                 if item.startswith("card:") else scene(tmp, item, short)
                 for item in plan]
        listing = tmp / "list.txt"
        listing.write_text("".join(f"file '{c}'\n" for c in clips))
        run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy",
             "-movflags", "+faststart", str(out)])
    seconds = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True, check=True).stdout)
    print(f"{out.relative_to(ROOT)}: {seconds:.1f}s")


if __name__ == "__main__":
    main(short="--short" in sys.argv)
