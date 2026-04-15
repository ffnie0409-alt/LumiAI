from pathlib import Path
from PIL import Image
import cairosvg

ROOT = Path(__file__).resolve().parents[1]
assets = ROOT / 'assets'
assets.mkdir(parents=True, exist_ok=True)

svg_path = assets / 'logo.svg'
png_1024 = assets / 'logo-1024.png'

# SVG -> 1024 PNG
cairosvg.svg2png(url=str(svg_path), write_to=str(png_1024), output_width=1024, output_height=1024)

img = Image.open(png_1024).convert('RGBA')

# Common png sizes
sizes = [16, 32, 64, 128, 256, 512, 1024]
for s in sizes:
    out = assets / f'icon-{s}.png'
    img.resize((s, s), Image.Resampling.LANCZOS).save(out)

# Windows ICO
ico_sizes = [(16,16), (24,24), (32,32), (48,48), (64,64), (128,128), (256,256)]
ico_path = assets / 'app.ico'
img.save(ico_path, format='ICO', sizes=ico_sizes)

# macOS ICNS source iconset folder
iconset_dir = assets / 'AppIcon.iconset'
iconset_dir.mkdir(exist_ok=True)

mapping = {
    'icon_16x16.png': 16,
    'icon_16x16@2x.png': 32,
    'icon_32x32.png': 32,
    'icon_32x32@2x.png': 64,
    'icon_128x128.png': 128,
    'icon_128x128@2x.png': 256,
    'icon_256x256.png': 256,
    'icon_256x256@2x.png': 512,
    'icon_512x512.png': 512,
    'icon_512x512@2x.png': 1024,
}

for name, size in mapping.items():
    img.resize((size, size), Image.Resampling.LANCZOS).save(iconset_dir / name)

print('Generated icon assets in assets/')
print('Run on macOS to create icns: iconutil -c icns assets/AppIcon.iconset -o assets/app.icns')
