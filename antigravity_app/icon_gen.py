"""Generate the Antigravity delta application icon (assets/antigravity.ico & .png)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def generate_icons(out_dir: Path = Path("assets")) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (19, 19, 20, 255))
    draw = ImageDraw.Draw(img)

    # Outer dark circle badge
    draw.ellipse((12, 12, size - 12, size - 12), fill=(24, 24, 26, 255), outline=(48, 50, 56, 255), width=4)

    # Stylized Antigravity 'A' delta
    draw.line([(56, 196), (128, 54), (200, 196)], fill=(236, 238, 242, 255), width=20, joint="curve")
    # Inner blue floating arc
    draw.line([(86, 158), (128, 122), (170, 158)], fill=(59, 130, 246, 255), width=14, joint="curve")

    png_path = out_dir / "antigravity.png"
    ico_path = out_dir / "antigravity.ico"
    img.save(png_path, format="PNG")
    img.save(ico_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])


if __name__ == "__main__":
    generate_icons()
