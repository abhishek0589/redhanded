"""Render docs/demo.gif from the real output of a demo run (light theme).

    pip install pillow
    python scripts/render_demo_gif.py <dir with 1.txt..6.txt> docs/demo.gif

See docs/RECORDING.md for the commands that produce 1.txt..6.txt.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(sys.argv[1])
DEST = Path(sys.argv[2])

W, H = 1100, 560
PAD_X, TOP = 22, 50
LH, FS = 21, 15
ROWS = (H - TOP - 16) // LH
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", FS)
BOLD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", FS)
TITLE = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)

BG, FG, MUTED = "#ffffff", "#1f2328", "#6e7781"
GREEN, RED, BLUE, AMBER = "#1a7f37", "#cf222e", "#0550ae", "#9a6700"
PROMPT = "~/shop $ "


def style(line: str):
    """(color, bold) for an output line."""
    s = line.strip()
    if s.startswith("culprit:"):
        return RED, True
    if s.startswith(("proof:", "PASS:")) or "Confidence: high" in s:
        return GREEN, True
    if s.startswith("TypeError") or s.startswith("-    "):
        return RED, False
    if s.startswith("+    "):
        return GREEN, False
    if s.startswith(("1. ", "## ", "### ")):
        return FG, True
    if s.startswith(("- ", "innermost")):
        return MUTED, False
    return FG, False


class Term:
    def __init__(self):
        self.lines = []  # list of (segments) where segment = (text, color, bold)
        self.frames, self.durations = [], []

    def render(self, cursor=False):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, 34], fill="#f6f8fa")
        d.line([0, 34, W, 34], fill="#d0d7de")
        for i, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]):
            d.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=c)
        d.text((W // 2, 17), "redhanded: production error in, proven culprit out", font=TITLE, fill=MUTED, anchor="mm")
        visible = self.lines[-ROWS:]
        for r, segs in enumerate(visible):
            x = PAD_X
            y = TOP + r * LH
            for text, color, bold in segs:
                f = BOLD if bold else FONT
                d.text((x, y), text, font=f, fill=color)
                x += d.textlength(text, font=f)
            if cursor and r == len(visible) - 1:
                d.rectangle([x + 1, y + 2, x + 9, y + LH - 3], fill=FG)
        return img

    def snap(self, ms, cursor=False):
        self.frames.append(self.render(cursor))
        self.durations.append(ms)

    def type_cmd(self, cmd_lines, chunk=4, ms=45):
        for k, cmd in enumerate(cmd_lines):
            prefix = [(PROMPT, GREEN, True)] if k == 0 else [("  ", FG, False)]
            self.lines.append(prefix)
            for i in range(0, len(cmd) + chunk, chunk):
                self.lines[-1] = prefix + [(cmd[:i], BLUE, True)]
                self.snap(ms, cursor=True)
            self.lines[-1] = prefix + [(cmd, BLUE, True)]
        self.snap(350)

    def output(self, text, per_frame=2, ms=70, hold=1600):
        lines = text.rstrip("\n").splitlines()
        for i in range(0, len(lines), per_frame):
            for line in lines[i : i + per_frame]:
                color, bold = style(line)
                self.lines.append([(line, color, bold)])
            self.snap(ms)
        self.lines.append([])
        self.snap(hold)

    def clear(self):
        self.lines = []


def read(n):
    return (OUT / f"{n}.txt").read_text()


t = Term()
t.lines.append([(PROMPT, GREEN, True)])
t.snap(700, cursor=True)
t.lines.pop()
t.type_cmd(["cat prod-error.txt"])
t.output(read(1), per_frame=7, hold=1800)
t.type_cmd(["redhanded suspects --trace prod-error.txt --good v1.4.0"])
t.output(read(2), per_frame=1, ms=120, hold=1800)
t.type_cmd(['redhanded bisect --good v1.4.0 --test "python -m pytest -q ~/repro/test_repro.py"'])
t.snap(900)  # bisect running
t.output(read(3), per_frame=1, ms=250, hold=2600)
t.clear()
t.type_cmd(["git diff shop/pricing.py   # the agent's fix"])
t.output(read(4), per_frame=4, hold=1600)
t.type_cmd(
    [
        "redhanded verify --repro-test tests/test_no_discount.py \\",
        '--repro "python -m pytest -q tests/test_no_discount.py" \\',
        '--suite "python -m pytest -q tests --junitxml={junit}"',
    ],
    chunk=6,
)
t.snap(900)  # gate running
t.output(read(5), per_frame=1, ms=200, hold=2000)
t.clear()
t.type_cmd(["redhanded report"])
report = "\n".join(read(6).splitlines()[:19])
t.output(report, per_frame=3, ms=90, hold=5000)

DEST.parent.mkdir(parents=True, exist_ok=True)
# One shared palette, so colours do not shift from frame to frame.
keys = [t.frames[i] for i in range(0, len(t.frames), max(1, len(t.frames) // 12))] + [t.frames[-1]]
sheet = Image.new("RGB", (W, H * len(keys)))
for i, k in enumerate(keys):
    sheet.paste(k, (0, H * i))
ref = sheet.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
pal = [f.quantize(palette=ref, dither=Image.Dither.NONE) for f in t.frames]
pal[0].save(DEST, save_all=True, append_images=pal[1:], duration=t.durations, loop=0, optimize=True, disposal=1)
print(f"{len(t.frames)} frames, {sum(t.durations) / 1000:.1f}s")
