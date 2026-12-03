"""Draw the app logo (same as docs/favicon.svg) into music_downloader/assets/icon.ico and icon.png.

  python packaging/make_icon.py

Needs Pillow (pip install pillow). Only run it when the logo changes: the
generated files are committed, so building the exes doesn't need Pillow.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "music_downloader" / "assets"
BIG = 1024  # draw large, then shrink, for smooth edges
ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
START, END = (0x7C, 0x5C, 0xFF), (0xFF, 0x5C, 0x9A)  # the website's gradient


def draw(size: int = BIG) -> Image.Image:
    k = size / 64  # the SVG's coordinates are 0..64
    # Diagonal gradient, top-left to bottom-right.
    grad = Image.new("RGB", (size, size))
    px = grad.load()
    for y in range(size):
        for x in range(size):
            f = (x + y) / (2 * (size - 1))
            px[x, y] = tuple(round(a + (b - a) * f) for a, b in zip(START, END, strict=True))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=14 * k, fill=255)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.paste(grad, mask=mask)

    # The white double note: two heads, two stems and the beam.
    d = ImageDraw.Draw(img)
    white = (255, 255, 255, 255)
    for cx, cy in ((19.5, 44.5), (39.5, 38.5)):
        d.ellipse([(cx - 6.5) * k, (cy - 6.5) * k, (cx + 6.5) * k, (cy + 6.5) * k], fill=white)
    d.polygon([(x * k, y * k) for x, y in
               [(22, 18), (46, 14), (46, 38.5), (42, 38.5), (42, 21.2), (26, 23.9), (26, 44.5), (22, 44.5)]],
              fill=white)
    return img


def main():
    ASSETS.mkdir(exist_ok=True)
    big = draw()
    big.resize((256, 256), Image.LANCZOS).save(ASSETS / "icon.png", optimize=True)
    big.save(ASSETS / "icon.ico", sizes=[(s, s) for s in ICO_SIZES])
    print(f"Wrote {ASSETS / 'icon.png'} and {ASSETS / 'icon.ico'}")


if __name__ == "__main__":
    main()
