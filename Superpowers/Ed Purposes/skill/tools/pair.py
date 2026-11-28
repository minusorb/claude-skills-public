import sys,os,json,numpy as np
sys.path.insert(0,os.path.expanduser('~/.claude/skills/ed'));A=sys.argv[1:];sys.argv=['x'];import trainer as t
ST=os.path.expanduser('~/.claude/ed/pair.json')
def rd(h,a):
    b=t.read(h,a-8,40)
    if not b or len(b)<40: return None
    tg1=int.from_bytes(b[0:4],'little');v1=int.from_bytes(b[8:16],'little',signed=True)
    tg2=int.from_bytes(b[24:28],'little');v2=int.from_bytes(b[32:40],'little',signed=True)
    return (v1,v2) if tg1==2 and tg2==2 else None
if A[0]=='start':
    pid=t.find_pid('Buckshot Roulette.exe');h=t.open_proc(pid);out={}
    for base,rs in t.regions(h):
        for off in range(0,rs,1<<24):
            c=t.read(h,base+off,min(1<<24,rs-off))
            if not c: continue
            a=np.frombuffer(c[:len(c)//8*8],dtype='<i8')
            if len(a)<6: continue
            tag1=(a[:-4]&0xffffffff)==2;v1=a[1:-3];tag2=(a[3:-1]&0xffffffff)==2;v2=a[4:]
            idx=np.nonzero(tag1&tag2&(v1>=1)&(v1<=6)&(v2>=1)&(v2<=6))[0]
            for i in idx: out[str(base+off+(int(i)+1)*8)]=[int(v1[i]),int(v2[i])]
    json.dump({'pid':pid,'a':out},open(ST,'w'));print(len(out))
    from collections import Counter;print(Counter(tuple(v) for v in out.values()).most_common(10))
else:
    s=json.load(open(ST));h=t.open_proc(s['pid']);k={}
    for a,o in s['a'].items():
        n=rd(h,int(a))
        if n is None: continue
        if A[0]=='same' and list(n)==o: k[a]=list(n)
        if A[0]=='p1dec' and n[0]<o[0] and n[1]==o[1]: k[a]=list(n)
        if A[0]=='p2dec' and n[1]<o[1] and n[0]==o[0]: k[a]=list(n)
        if A[0]=='eq' and list(n)==[int(A[1]),int(A[2])]: k[a]=list(n)
    s['a']=k;json.dump(s,open(ST,'w'));print(len(k));print({hex(int(a)):v for a,v in list(k.items())[:30]})
