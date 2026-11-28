import sys
from PIL import Image, ImageDraw
src, out, step = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 100
im = Image.open(src).convert("RGBA"); bg = Image.new("RGBA", im.size, (255,255,255,255)); bg.alpha_composite(im); im = bg.convert("RGB")
d = ImageDraw.Draw(im)
for x in range(0, im.width, step):
    d.line([(x,0),(x,im.height)], fill=(0,160,255) if x % (step*5) else (255,0,0), width=1)
    d.text((x+2, 2), str(x), fill=(0,0,255))
for y in range(0, im.height, step):
    d.line([(0,y),(im.width,y)], fill=(0,160,255) if y % (step*5) else (255,0,0), width=1)
    d.text((2, y+2), str(y), fill=(0,0,255))
im.save(out, quality=90)
