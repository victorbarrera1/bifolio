"""Record docs/demo.gif from real command output.

Every line in the GIF comes from running the commands below; nothing is typed by hand.
Needs Pillow (pip install pillow), bifolio installed in the same environment, and a
monospace font (DejaVu Sans Mono by default, or set DEMO_FONT).

    python scripts/demo_gif.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "demo.gif"
FONT = os.environ.get("DEMO_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")
W, H, PAD, LINE, SIZE = 1100, 580, 22, 23, 16
BG, FG, DIM = (24, 26, 33), (220, 223, 228), (130, 136, 150)
GREEN, RED, YELLOW, BLUE, PROMPT = (126, 200, 120), (240, 110, 110), (230, 190, 100), (120, 170, 240), (120, 200, 140)

SCENES = [
    ["bifolio init", "bifolio build resume.json"],
    ["head -9 _site/llms.txt"],
    ["bifolio audit spa-portfolio"],
    ["bifolio tailor resume.json --job job.txt"],
    ["bifolio screen _site --job job.txt"],
]


def run(cmd: str, cwd: Path) -> list[str]:
    env = {**os.environ, "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8"}
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    proc = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8")
    text = (proc.stdout + proc.stderr).replace(str(cwd) + os.sep, "")
    return [line.rstrip() for line in text.splitlines()]


def colour(line: str) -> tuple[int, int, int]:
    s = line.strip()
    if s.startswith("✓"):
        return GREEN
    if s.startswith("✗"):
        return RED
    if s.startswith("!"):
        return YELLOW
    if s.startswith(("↑", ">", "#")):
        return BLUE
    if s.startswith(("score", "checked", "Next:", "Match for", "job terms")):
        return DIM
    return FG


def shorten(line: str, limit: int = 106) -> str:
    line = re.sub(r" \[[A-Z]\d{3}\]$", "", line)
    return line if len(line) <= limit else line[: limit - 1] + "…"


def frame(lines: list[tuple[str, tuple[int, int, int]]], font, cursor: bool) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for i, c in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
        d.ellipse((PAD + i * 22, 12, PAD + i * 22 + 13, 25), fill=c)
    visible = lines[-((H - 50) // LINE) :]
    y = 44
    for text, col in visible:
        if text.startswith("$ "):
            d.text((PAD, y), "$", font=font, fill=PROMPT)
            d.text((PAD + 21, y), text[2:], font=font, fill=FG)
        else:
            d.text((PAD, y), text, font=font, fill=col)
        y += LINE
    if cursor:
        last = visible[-1][0] if visible else ""
        x = PAD + int(font.getlength(last))
        d.rectangle((x + 2, y - LINE + 3, x + 11, y - 3), fill=(160, 165, 175))
    return img


def main() -> int:
    font = ImageFont.truetype(FONT, SIZE)
    frames: list[Image.Image] = []
    durations: list[int] = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(ROOT / "examples" / "spa-portfolio", work / "spa-portfolio")
        for scene in SCENES:
            screen: list[tuple[str, tuple[int, int, int]]] = []
            for cmd in scene:
                typed = ""
                for ch in cmd:
                    typed += ch
                    if len(typed) % 3 == 0 or typed == cmd:
                        frames.append(frame(screen + [("$ " + typed, FG)], font, True))
                        durations.append(45)
                frames.append(frame(screen + [("$ " + cmd, FG)], font, False))
                durations.append(350)
                screen.append(("$ " + cmd, FG))
                for line in run(cmd, work):
                    screen.append((shorten(line), colour(line)))
                    frames.append(frame(screen, font, False))
                    durations.append(80)
                screen.append(("", FG))
            frames.append(frame(screen + [("$ ", FG)], font, True))
            durations.append(3400)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    palette_frames = [f.quantize(colors=64, method=Image.Quantize.MEDIANCUT) for f in frames]
    palette_frames[0].save(
        OUT, save_all=True, append_images=palette_frames[1:], duration=durations, loop=0, optimize=True, disposal=1
    )
    print(f"wrote {OUT} ({len(frames)} frames, {OUT.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
