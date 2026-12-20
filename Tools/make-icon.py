from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
directory = root / "Assets/SongLab.iconset"
directory.mkdir(parents=True, exist_ok=True)
image = Image.new("RGBA", (1024, 1024))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((40, 40, 984, 984), radius=220, fill="#202824", outline="#465548", width=9)
draw.rounded_rectangle((116, 116, 908, 908), radius=168, fill="#edb681")
for x, length in [(282, 176), (374, 342), (466, 524), (558, 396), (650, 252), (742, 142)]:
    draw.rounded_rectangle((x-20, 512-length/2, x+20, 512+length/2), radius=20, fill="#2a3028")
for size in (16, 32, 128, 256, 512):
    for scale in (1, 2):
        suffix = "@2x" if scale == 2 else ""
        image.resize((size*scale, size*scale), Image.Resampling.LANCZOS).save(directory / f"icon_{size}x{size}{suffix}.png")
image.save(root / "Assets/songlab-1024.png")
