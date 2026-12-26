"""Generate crisp SubForge desktop icons (PNG + multi-size ICO) for Tauri v2."""

from pathlib import Path
from PIL import Image, ImageDraw


def main() -> None:
    icons_dir = Path(__file__).resolve().parents[1] / "src-tauri" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    img = Image.new("RGBA", (256, 256), (11, 14, 20, 255))
    draw = ImageDraw.Draw(img)
    # Indigo studio frame
    draw.rounded_rectangle([16, 16, 240, 240], radius=48, fill=(99, 102, 241, 255))
    # Subtle dark play screen inset
    draw.rounded_rectangle([36, 40, 220, 146], radius=16, fill=(15, 20, 31, 235))
    # Play triangle
    draw.polygon([(112, 68), (112, 118), (156, 93)], fill=(230, 236, 245, 255))
    # Two crisp subtitle bars (white + amber translated accent)
    draw.rounded_rectangle([46, 166, 210, 188], radius=8, fill=(255, 255, 255, 255))
    draw.rounded_rectangle([68, 200, 188, 218], radius=7, fill=(245, 158, 11, 255))

    img.save(icons_dir / "icon.png")
    img.save(
        icons_dir / "icon.ico",
        sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)],
    )
    print(f"Generated icons in {icons_dir}")


if __name__ == "__main__":
    main()
