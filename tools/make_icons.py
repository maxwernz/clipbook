"""Generate all platform icon files from packaging/icon/app_icon.png (1024x1024 master).

    uv run python tools/make_icons.py
Writes packaging/icon/app_icon.icns (macOS), app_icon.ico (Windows)
and src/clipbook/gui/assets/app_icon.png (256, window icon).
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "packaging" / "icon"


def main() -> None:
    master = Image.open(ICON / "app_icon.png").convert("RGBA")
    if master.size != (1024, 1024):
        master = master.resize((1024, 1024), Image.Resampling.LANCZOS)

    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = {s: master.resize((s, s), Image.Resampling.LANCZOS) for s in ico_sizes}
    frames[256].save(
        ICON / "app_icon.ico",
        format="ICO",
        sizes=[(s, s) for s in ico_sizes],
        append_images=[frames[s] for s in ico_sizes[:-1]],
    )
    master.save(ICON / "app_icon.icns", format="ICNS")
    frames[256].save(ROOT / "src" / "clipbook" / "gui" / "assets" / "app_icon.png")
    print("icons written to", ICON)


if __name__ == "__main__":
    main()
