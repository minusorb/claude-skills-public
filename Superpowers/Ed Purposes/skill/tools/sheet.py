import sys,glob
from PIL import Image,ImageDraw
fs=sorted(glob.glob(sys.argv[1]+'/*.jpg'));a=int(sys.argv[3]) if len(sys.argv)>3 else 0;fs=fs[a:a+36]
cols=6;rows=(len(fs)+5)//6;W,H=240,135
sh=Image.new('RGB',(cols*W,rows*H));d=ImageDraw.Draw(sh)
for i,f in enumerate(fs):
    im=Image.open(f).resize((W,H));x,y=(i%6)*W,(i//6)*H;sh.paste(im,(x,y));d.text((x+3,y+3),f[-7:-4],fill=(255,255,0))
sh.save(sys.argv[2])
