import bpy, sys, numpy as np
a=sys.argv[sys.argv.index("--")+1:]; out=a[0]
X0, END, CUFF, FLARE = 0.14, float(a[1]) if len(a)>1 else 0.215, 0.035, float(a[2]) if len(a)>2 else 0.3
o=next(o for o in bpy.data.objects if o.type=='MESH' and o.data.materials and 'shirt' in o.data.materials[0].name.lower())
me=o.data; n=len(me.vertices)
co=np.zeros(n*3); me.vertices.foreach_get("co",co); co=co.reshape(-1,3)
ax=np.abs(co[:,0]); xmax=ax.max()
new=co.copy()
MID=set(); RING={}; ANG={}
for sgn in (-1,1):
    side=(np.sign(co[:,0])==sgn)&(ax>X0)
    bins=np.arange(X0,xmax+0.011,0.01); cen={}
    for b in bins:
        m=side&(ax>=b)&(ax<b+0.01)
        if m.sum(): cen[round(b,2)]=co[m,1:].mean(0)
    keys=sorted(cen); ks=np.array(keys); cs=np.array([cen[k] for k in keys])
    c_at=lambda x: np.stack([np.interp(x,ks,cs[:,0]),np.interp(x,ks,cs[:,1])],1)
    r0=np.median(np.linalg.norm(co[side&(ax<X0+0.01),1:]-c_at(ax[side&(ax<X0+0.01)]),axis=1))
    idx=np.where(side)[0]; x=ax[idx]
    xn=np.where(x>xmax-CUFF, END-CUFF+(x-(xmax-CUFF))*(CUFF/CUFF), X0+(x-X0)*((END-CUFF-X0)/max(1e-6,xmax-CUFF-X0)))
    rad=co[idx,1:]-c_at(x); rl=np.linalg.norm(rad,axis=1)
    rloc=np.interp(x,ks,[np.median(np.linalg.norm(co[side&(ax>=k)&(ax<k+0.01),1:]-cen[k],axis=1)) for k in keys])
    t=(xn-X0)/(END-X0)
    c0=c_at(np.full_like(x,X0))
    unit=rad/np.maximum(rl,1e-6)[:,None]
    new[idx,0]=sgn*xn; new[idx,1:]=c0+unit*(r0*(1+FLARE*t))[:,None]          # a clean flared tube: the squashed folds would zigzag
    # ease the ring just before X0 into the tube
    e=np.where((np.sign(co[:,0])==sgn)&(ax>X0-0.06)&(ax<=X0))[0]
    if len(e):
        ce=c_at(np.full(len(e),X0)); re_=co[e,1:]-ce; rn=np.linalg.norm(re_,axis=1); w=(((ax[e]-(X0-0.06))/0.06)**1.5)[:,None]
        new[e,1:]=ce+re_*(1-w)+re_/np.maximum(rn,1e-6)[:,None]*r0*w
    MID.update(int(i) for i in idx[x<=xmax-CUFF])
    ring=np.where((np.sign(co[:,0])==sgn)&(np.abs(ax-X0)<0.006))[0]
    RING[sgn]=(ring, np.arctan2(*(co[ring,1:]-c_at(ax[ring])).T)) if len(ring) else None
    ANG.update({int(i): a_ for i,a_ in zip(idx, np.arctan2(*rad.T))})
me.vertices.foreach_set("co",new.ravel()); me.update()
uvl=me.uv_layers.active.data
vuv={}
for l in me.loops: vuv.setdefault(l.vertex_index, tuple(uvl[l.index].uv))
for l in me.loops:                                     # the squashed part takes the plain cloth just above it, not compressed fold paint
    vi=l.vertex_index
    if vi in MID:
        sg=1 if co[vi,0]>0 else -1
        ring,angs=RING[sg]
        d=np.abs((angs-ANG[vi]+np.pi)%(2*np.pi)-np.pi)
        uvl[l.index].uv=vuv[int(ring[d.argmin()])]
# moved part rides on the upper arm
for side in ('L','R'):
    ua=next((g for g in o.vertex_groups if f'_{side}_UpperArm' in g.name),None)
    low=[g for g in o.vertex_groups if f'_{side}_' in g.name and any(k in g.name for k in ('Forearm','Hand','Wrist','Ulna','Elbow','Finger'))]
    if not ua: continue
    for v in me.vertices:
        if abs(new[v.index,0])<=X0 or np.sign(new[v.index,0])!=(-1 if side=='L' else 1): continue
        s=0.0
        for g in v.groups:
            if o.vertex_groups[g.group] in low: s+=g.weight; g.weight=0
        if s: ua.add([v.index], s, 'ADD')
print("SLEEVES", o.name, round(xmax,3), "->", END)
bpy.ops.wm.save_as_mainfile(filepath=out)
