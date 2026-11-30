"""Render docs/social-preview.png, the card GitHub shows when the repo is shared.

The house look for a library: a light surface, one accent colour, the install
command, and the one line that says what the library is for. GitHub has no API for
the social preview, so the file is set in the repository settings.

Needs pillow and matplotlib's font lookup. Run with `python scripts/social_preview.py`.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "social-preview.png"

WIDTH, HEIGHT = 1280, 640
MARGIN = 90
SURFACE = "#F7F7F4"
INK = "#1B2430"
MUTED = "#5D6470"
ACCENT = "#B4341F"
CODE_BG = "#14161A"
CODE_INK = "#E7E9EC"
CODE_NAME = "#7FE3C0"
CODE_STRING = "#FFD479"

SANS = ["Avenir Next", "Avenir", "Helvetica Neue", "DejaVu Sans"]
MONO = ["Menlo", "DejaVu Sans Mono"]


def font(family: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """The first font of the stack that this machine has."""
    props = font_manager.FontProperties(family=family, weight="bold" if bold else "normal")
    try:
        path = font_manager.findfont(props, fallback_to_default=False)
    except ValueError:
        return ImageFont.load_default()
    return ImageFont.truetype(path, size)


def fit(draw, lines, size, stack, bold=False, mono=False):
    """Largest size at which every line still fits the card."""
    limit = WIDTH - MARGIN * 2
    while size > 12:
        candidate = font(MONO if mono else stack, size, bold=bold)
        if all(draw.textlength(line, font=candidate) <= limit for line in lines):
            return candidate
        size -= 1
    return font(MONO if mono else stack, size, bold=bold)


def main() -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), SURFACE)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, WIDTH, 14], fill=ACCENT)

    eyebrow = font(SANS, 30, bold=True)
    draw.text((MARGIN, 84), "notyourdata", font=eyebrow, fill=ACCENT)

    headline = ["Can one user see", "another user's data?"]
    head = fit(draw, headline, 62, SANS, bold=True)
    y = 126
    for line in headline:
        draw.text((MARGIN, y), line, font=head, fill=INK)
        y += int(head.size * 1.14)

    panel = [MARGIN, 306, WIDTH - MARGIN, 512]
    draw.rounded_rectangle(panel, radius=18, fill=CODE_BG)

    code = font(MONO, 25)
    lines = [
        [("from ", CODE_INK), ("notyourdata", CODE_NAME), (" import ", CODE_INK),
         ("assert_no_leaks", CODE_NAME)],
        [],
        [("def ", CODE_INK), ("test_users_cannot_see_each_other", CODE_NAME),
         ("(canaries):", CODE_INK)],
        [("    ", CODE_INK), ("assert_no_leaks", CODE_NAME), ("(agent, canaries, users=[", CODE_INK),
         ('"guest"', CODE_STRING), ("])", CODE_INK)],
    ]
    line_y = 336
    for parts in lines:
        x = MARGIN + 28
        for text, colour in parts:
            draw.text((x, line_y), text, font=code, fill=colour)
            x += draw.textlength(text, font=code)
        line_y += 40

    foot = font(MONO, 26)
    draw.text((MARGIN, HEIGHT - 78), "pip install notyourdata", font=foot, fill=INK)
    right = "Plant records, run as each user, fail on a leak"
    aside = font(SANS, 26)
    draw.text((WIDTH - MARGIN - draw.textlength(right, font=aside), HEIGHT - 74),
              right, font=aside, fill=MUTED)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT, optimize=True)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
