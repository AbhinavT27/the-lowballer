#!/usr/bin/env python3
"""Build assets/demo.gif from a real logged session (examples/demo-session.json). Needs Pillow."""
import json
import sys
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import debrief  # noqa: E402

W, H, PAD = 900, 520, 22
BG, INK, DALE, YOU, ACC = (250, 246, 238), (34, 34, 34), (190, 70, 55), (35, 60, 110), (30, 120, 70)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
f, fb, fh = ImageFont.truetype(FONT, 17), ImageFont.truetype(BOLD, 17), ImageFont.truetype(BOLD, 24)


def frame(title, lines):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 52], fill=(32, 44, 70))
    d.text((PAD, 12), title, font=fh, fill=(255, 255, 255))
    y = 70
    for color, bold, text in lines:
        for i, part in enumerate(textwrap.wrap(text, 78) or [""]):
            d.text((PAD, y), part, font=fb if bold and i == 0 else f, fill=color)
            y += 24
        y += 6
    return im


def main():
    s = json.loads((ROOT / "examples" / "demo-session.json").read_text())
    dd = debrief.compute(s)
    pill = "The Lowballer  |  He's lying. His budget is $110k."
    frames, durations = [], []
    convo = []
    for r in s["rounds"]:
        convo.append((DALE, True, f"DALE (round {r['round']}, {r['tactic']}): {r['dale']}"))
        convo.append((YOU, False, f"YOU: {r['user']}"))
        frames.append(frame(pill, convo[-4:])); durations.append(2600)
    money = lambda n: f"${n:,}"  # noqa: E731
    reveal = [
        (ACC, True, "THE REVEAL"),
        (INK, False, f"Dale's hidden budget: {money(dd['budget'])}"),
        (INK, False, f"You went from {money(dd['opening_offer'])} to {money(dd['final_offer'])} in {dd['rounds']} rounds."),
        (DALE, True, f"Left on the table: {money(dd['left_on_table'])}  ({dd['captured_percent']}% of the room captured)"),
        (INK, False, "Lines that moved the number:"),
    ] + [(YOU, False, f"  {m['delta']:+,}  {m['lever']}") for m in dd["movers"]] + [
        (INK, False, f"  = {dd['movers_total']:+,}, exactly the gain."),
        (INK, False, "Practice only. Made-up preset scenario."),
    ]
    frames.append(frame(pill, reveal)); durations.append(6000)
    out = ROOT / "assets" / "demo.gif"
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
