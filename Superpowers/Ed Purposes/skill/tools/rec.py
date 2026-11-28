import sys,time,os,ctypes
from PIL import ImageGrab,Image,ImageDraw
ctypes.windll.user32.SetProcessDPIAware()
secs=float(sys.argv[1]);name=sys.argv[2];fps=float(sys.argv[3]) if len(sys.argv)>3 else 4
fr=[];t0=time.time()
while time.time()-t0<secs:
    t=time.time();fr.append((t-t0,ImageGrab.grab((0,0,1920,1080)).resize((384,216),Image.BILINEAR)))
    time.sleep(max(0,1/fps-(time.time()-t)))
step=int(sys.argv[4]) if len(sys.argv)>4 else 1
os.makedirs(name+'_f',exist_ok=True)
[im.save(f'{name}_f/{i:03d}.jpg') for i,(tt,im) in enumerate(fr)]
fr=fr[::step]
cols=6;rows=(len(fr)+cols-1)//cols
sh=Image.new('RGB',(cols*384,rows*216))
d=ImageDraw.Draw(sh)
for i,(tt,im) in enumerate(fr):
    x,y=(i%cols)*384,(i//cols)*216;sh.paste(im,(x,y));d.text((x+4,y+4),f'{tt:.1f}s',fill=(255,255,0))
sh.save(name);print(name,len(fr))
