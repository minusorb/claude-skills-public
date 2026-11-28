import ctypes, ctypes.wintypes as wt, sys, time, os
from PIL import ImageGrab
u=ctypes.windll.user32
u.SetProcessDPIAware()
def find():
    res=[]
    def cb(h,l):
        n=u.GetWindowTextLengthW(h)
        b=ctypes.create_unicode_buffer(n+1);u.GetWindowTextW(h,b,n+1)
        if os.environ.get('W','Buckshot')==b.value or (os.environ.get('W') is None and 'Buckshot' in b.value) and u.IsWindowVisible(h): res.append(h)
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool,wt.HWND,wt.LPARAM)(cb),0)
    return res[0] if res else None
def focus(h):
    u.keybd_event(0x12,0,0,0);u.keybd_event(0x12,0,2,0)
    u.ShowWindow(h,9);u.SetForegroundWindow(h);time.sleep(0.3)
def rect(h):
    r=wt.RECT();u.GetClientRect(h,ctypes.byref(r));p=wt.POINT(0,0);u.ClientToScreen(h,ctypes.byref(p))
    return p.x,p.y,r.right,r.bottom
def _abs(px,py,flags):
    vx,vy=u.GetSystemMetrics(76),u.GetSystemMetrics(77);vw,vh=u.GetSystemMetrics(78),u.GetSystemMetrics(79)
    ax=int((px-vx)*65535/(vw-1));ay=int((py-vy)*65535/(vh-1))
    u.mouse_event(flags|0x8000|0x4000|1,ax,ay,0,0)
def click(h,x,y,right=False):
    X,Y,W,H=rect(h)
    for dx in (-12,-6,-2,0): _abs(X+x+dx,Y+y+dx,0);time.sleep(0.04)
    time.sleep(0.3)
    d,up=(8,16) if right else (2,4)
    _abs(X+x,Y+y,d);time.sleep(0.1);_abs(X+x,Y+y,up)
def move(h,x,y):
    X,Y,W,H=rect(h);u.SetCursorPos(X+x,Y+y)
def shot(h,path):
    X,Y,W,H=rect(h);ImageGrab.grab((X,Y,X+W,Y+H),all_screens=True).save(path)
    print('saved',path,W,H)
if __name__=='__main__':
    h=find();a=sys.argv[1:]
    if not h: print('no window');sys.exit(1)
    i=0
    while i<len(a):
        c=a[i]
        if c=='focus': focus(h)
        elif c=='click': click(h,int(a[i+1]),int(a[i+2]));i+=2
        elif c=='rclick': click(h,int(a[i+1]),int(a[i+2]),True);i+=2
        elif c=='move': move(h,int(a[i+1]),int(a[i+2]));i+=2
        elif c=='wait': time.sleep(float(a[i+1]));i+=1
        elif c=='shot': shot(h,a[i+1]);i+=1
        elif c=='rect': print(rect(h))
        i+=1
def key(vk):
    u.keybd_event(vk,0,0,0);time.sleep(0.05);u.keybd_event(vk,0,2,0)
if __name__=='__main__' and os.environ.get('KEY'):
    key(int(os.environ['KEY'],16))
def typetext(s):
    for ch in s:
        vk=u.VkKeyScanW(ord(ch))&0xff;key(vk);time.sleep(0.03)
if __name__=='__main__' and os.environ.get('TEXT'):
    typetext(os.environ['TEXT'])
