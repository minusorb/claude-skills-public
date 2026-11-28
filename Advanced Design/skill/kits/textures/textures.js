/* textures.js: 15 live backgrounds that make a design less flat. One file, no dependencies, WebGL1 + canvas 2D.
 *
 *   <div class="hero" id="hero"></div>
 *   <script src="textures.js"></script>
 *   <script>Textures.mount(document.getElementById('hero'), 'fluted', { colors: ['#ff6a3d', '#ffd36e', '#2a6cff'] });</script>
 *
 * Names: thermal, particles, fluted, rug, ascii, marble, crt, velvet, flowers, film, water, nest, iridescent, fog, metal.
 * Options (all optional): colors [hex...] (palette, meaning per texture in index.json), seed, speed (1), image (url: fluted, ascii,
 * crt, film use it as their picture), interactive (true: pointer moves light / wipes fog / ripples water), text (fog: words
 * written in the glass), still (true: draw one frame, no animation), dpr (max 1.5).
 * Returns { el, canvas, set(opts), seek(t), destroy() }.
 * Pauses off screen, draws one frame under prefers-reduced-motion, falls back to a CSS gradient without WebGL.
 * Film/render: Textures.seek(t) renders every mounted texture at time t (window.__seek is set if nothing else set it).
 */
(function () {
  'use strict';
  const RM = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const hex = (h) => { h = h.replace('#', ''); if (h.length === 3) h = h.split('').map((c) => c + c).join(''); const n = parseInt(h, 16); return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; };
  const mulberry = (a) => () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

  const HEAD = `precision highp float;
uniform vec2 R; uniform float T; uniform vec2 M; uniform float SEED; uniform vec3 C0,C1,C2,C3,C4; uniform sampler2D IMG; uniform float HASIMG; uniform sampler2D MASK;
float h1(float n){return fract(sin(n*127.1+SEED*17.)*43758.5453);}
float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7))+SEED*13.1)*43758.5453);}
vec2 h22(vec2 p){p=vec2(dot(p,vec2(127.1,311.7)),dot(p,vec2(269.5,183.3)));return fract(sin(p+SEED)*43758.5453);}
float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=0.,w=.5;mat2 r=mat2(.8,.6,-.6,.8);for(int i=0;i<6;i++){a+=w*n2(p);p=r*p*2.03;w*=.5;}return a;}
float fbm3(vec2 p){float a=0.,w=.5;for(int i=0;i<3;i++){a+=w*n2(p);p*=2.07;w*=.5;}return a;}
vec3 ramp5(float x){x=clamp(x,0.,1.)*4.;return x<1.?mix(C0,C1,x):x<2.?mix(C1,C2,x-1.):x<3.?mix(C2,C3,x-2.):mix(C3,C4,x-3.);}
vec3 img(vec2 uv){return texture2D(IMG,vec2(uv.x,1.-uv.y)).rgb;}
float grain(vec2 p){return h2(p+fract(T*7.1)*91.)-.5;}
`;

  /* ---------------- the fifteen ---------------- */
  const DEF = {
    thermal: {
      colors: ['#0a0214', '#3b0f70', '#b5367a', '#fb8861', '#fcfdbf'],
      frag: `void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.)*1.6; float t=T*.12;
        vec2 q=vec2(fbm(p+t),fbm(p+vec2(5.2,1.3)-t)); vec2 r=vec2(fbm(p+3.*q+vec2(1.7,9.2)+t*1.3),fbm(p+3.*q+vec2(8.3,2.8)-t));
        float f=fbm(p+2.5*r);
        vec2 m=M*vec2(R.x/R.y,1.)*1.6; float body=exp(-dot(p-m,p-m)*1.4)*.45;
        float b2=exp(-pow(length((p-vec2(1.1+.3*sin(t*3.),.55+.2*cos(t*2.)))*vec2(.8,1.)),2.)*2.2)*.35;
        float v=smoothstep(.32,1.02,f*1.1+body+b2); v=pow(v,1.25);
        vec3 c=ramp5(v); c+=grain(gl_FragCoord.xy)*.02; gl_FragColor=vec4(c,1.);}`,
    },
    particles: {
      colors: ['#05060a', '#ffe3b0', '#ff7a3d', '#38d6c4', '#5a7dff'],
      points: 70000,
    },
    fluted: {
      colors: ['#ff5a36', '#ffc46b', '#2b6bff', '#f2efe9', '#101820'],
      frag: `vec3 bgc(vec2 uv){ if(HASIMG>.5) return img(uv); vec2 p=uv*vec2(R.x/R.y,1.); float t=T*.15; vec3 c=C3;
          c=mix(c,C0,smoothstep(.55,.0,length(p-vec2(.35+.15*sin(t),.35+.1*cos(t*1.3)))));
          c=mix(c,C1,smoothstep(.45,.0,length(p-vec2(.95+.2*cos(t*.8),.65+.12*sin(t*1.1)))));
          c=mix(c,C2,smoothstep(.5,.0,length(p-vec2(1.45+.15*sin(t*1.2),.3+.15*cos(t*.7)))));
          c=mix(c,C4,smoothstep(.35,.0,length(p-vec2(.75+.25*sin(t*.6+2.),.95+.1*cos(t)))) *.8); return c;}
        void main(){vec2 uv=gl_FragCoord.xy/R; float w=48./R.x*(R.x/1200.); w=max(w,.022); float k=uv.x/w; float lx=fract(k)-.5; float ci=floor(k);
          vec2 s=uv; s.x=(ci+.5)*w + lx*w*(-1.6) + .02*sin(ci*1.7);
          vec3 c=vec3(0.); for(int i=-3;i<=3;i++){ c+=bgc(s+vec2(0.,float(i)*.006)); } c/=7.;
          float edge=smoothstep(.42,.5,abs(lx)); float hl=smoothstep(.12,.0,abs(lx+.28))*.22;
          c=c*(1.-edge*.35)+hl+edge*.06; c*=1.-.12*lx*lx*4.; c+=grain(gl_FragCoord.xy)*.025; gl_FragColor=vec4(c,1.);}`,
    },
    rug: {
      colors: ['#7d1a1d', '#1d2a4d', '#e9dcc0', '#c99a3a', '#2f6f6a'],
      frag: `float star(vec2 p,float n,float r){float a=atan(p.y,p.x),l=length(p);return smoothstep(r,r*.92,l*(1.+.25*cos(a*n)));}
        float diamond(vec2 p,float s){return smoothstep(s,s*.9,abs(p.x)+abs(p.y));}
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 asp=vec2(R.x/R.y,1.); vec2 p=(uv-.5)*asp; vec2 a=abs(p); vec2 hw=.5*asp-.04;
          float fringe=step(hw.x+.02,a.x); vec3 c=C0;
          float b=min(hw.x-a.x,hw.y-a.y);
          if(b<.0){ c=C2*(.85+.15*h2(floor(gl_FragCoord.xy/vec2(3.,1.)))); gl_FragColor=vec4(c*(.8+.2*sin(gl_FragCoord.y*1.7)),1.); return; }
          // borders: three bands
          if(b<.16){ float band=b/.16; vec2 q=a.x/hw.x>a.y/hw.y? vec2(p.y,b):vec2(p.x,b);
            if(band<.18||band>.82) c=C3; else if(band<.28||band>.72) c=C1;
            else { c=C1; vec2 cell=vec2(fract(q.x*7.)-.5,(band-.5)*1.8); float m=diamond(cell,.38); c=mix(c,C0,m); c=mix(c,C2,star(cell,6.,.13)); c=mix(c,C3,diamond(cell,.06)); }
          } else {
            // field: lattice of small motifs
            vec2 q=p*7.; vec2 g=fract(q)-.5; vec2 id=floor(q);
            float lat=smoothstep(.05,.0,abs(abs(g.x)+abs(g.y)-.5)); c=mix(C0,C3,lat*.85); c=mix(c,C1*1.2,diamond(g-vec2(.5,0.),.08)+diamond(g+vec2(.5,0.),.08));
            vec2 g2=g; float fl=star(g2,8.,.17)-star(g2,8.,.08); c=mix(c,mod(id.x+id.y,2.)>.5?C4:C3,clamp(fl,0.,1.));
            c=mix(c,C2,diamond(g,.05));
            // medallion and its corners
            float r=length(p); float ang=atan(p.y,p.x);
            float med=smoothstep(.27,.255,r*(1.+.12*cos(ang*12.)));
            if(med>0.){ c=mix(c,C1,med); float ring=smoothstep(.01,.0,abs(r*(1.+.12*cos(ang*12.))-.23)); c=mix(c,C3,ring);
              c=mix(c,C2,star(p,8.,.15)); c=mix(c,C0,star(p,8.,.1)); c=mix(c,C3,star(p,4.,.05)); c=mix(c,C4,smoothstep(.012,.0,abs(r-.19))*.9);
              for(int k=0;k<8;k++){ float aa=float(k)*.785; vec2 dp=p-vec2(cos(aa),sin(aa))*.2; c=mix(c,C2,diamond(dp*vec2(1.,1.),.025)); } }
            vec2 cp=a-(hw-.16); float corner=smoothstep(.3,.28,length(cp)) * step(0.,-cp.x)*step(0.,-cp.y);
            corner=smoothstep(.31,.29,length(cp*(1.+.1*cos(atan(cp.y,cp.x)*10.))));
            c=mix(c,C1,corner*.95); c=mix(c,C3,smoothstep(.01,.0,abs(length(cp)-.25))*corner);
          }
          // wool: knots, abrash (dye lots), wear
          vec2 kn=fract(gl_FragCoord.xy/vec2(4.,3.))-.5; float knot=.88+.12*(1.-length(kn)*1.6);
          float abrash=.92+.08*fbm(vec2(uv.y*3.,1.)*4.);
          float wear=smoothstep(.55,.8,fbm(uv*vec2(4.,7.)+3.))*.18;
          c=c*knot*abrash; c=mix(c,C2*.8,wear); c*=.92+.08*sin(uv.x*3.+T*.3); c+=grain(gl_FragCoord.xy)*.05;
          gl_FragColor=vec4(c,1.);}`,
    },
    ascii: {
      colors: ['#0c0f0a', '#cfe8b8', '#5f7f4e', '#ff6b4a', '#f4f1e8'],
      frag: `float ch(float n,vec2 p){p=floor(p*vec2(-4.,4.)+2.5); if(clamp(p.x,0.,4.)==p.x&&clamp(p.y,0.,4.)==p.y){float a=floor(p.x+.5)+5.*floor(p.y+.5); if(mod(floor(n/exp2(a)),2.)==1.)return 1.;} return 0.;}
        void main(){vec2 cell=vec2(10.,14.)*(R.x>1400.?1.2:1.); vec2 id=floor(gl_FragCoord.xy/cell); vec2 uv=id*cell/R; vec2 p=uv*vec2(R.x/R.y,1.);
          float l; if(HASIMG>.5){ vec3 im=img(uv); l=dot(im,vec3(.3,.59,.11)); }
          else { float t=T*.15; float d=length(p-vec2(R.x/R.y*.62,.5)); l=fbm(p*2.2+vec2(t,-t*.6))*.9; l+=.55*smoothstep(.45,.05,d)*(.6+.4*sin(d*28.-T*2.)); l+=.35*exp(-dot(p-M*vec2(R.x/R.y,1.),p-M*vec2(R.x/R.y,1.))*14.); }
          l=smoothstep(.3,.85,clamp(l,0.,1.));
          float n=4096.; if(l>.2)n=65600.; if(l>.3)n=332772.; if(l>.4)n=15255086.; if(l>.5)n=23385164.; if(l>.6)n=15252014.; if(l>.7)n=13199452.; if(l>.8)n=11512810.;
          vec2 lp=mod(gl_FragCoord.xy/cell*vec2(1.,1.),1.)*2.-1.; lp.x*=cell.x/cell.y*1.3;
          float g=ch(n,lp*.62);
          bool pix=h2(id+floor(T*1.5))>.997 && l>.4; vec3 ink=mix(C2,C1,l); if(pix) ink=C3;
          vec3 c=mix(C0,ink,pix? step(.5,l+.3):g); gl_FragColor=vec4(c,1.);}`,
    },
    marble: {
      colors: ['#f1e6cf', '#1f3a68', '#b8862f', '#7a1e22', '#2e5f5a'],
      frag: `void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.); float t=T*.03;
          vec2 q=p; q.x+=.25*fbm(p*1.5+t); q.y+=.35*fbm(p*1.3-t+4.);
          q.x+=.08*sin(q.y*28.); // the comb
          q.y+=.05*sin(q.x*9.+fbm(q*3.)*4.);
          float v=q.y*7.+fbm(q*2.)*3.; float band=fract(v); float id=floor(v);
          float k=mod(id,5.); vec3 c = k<1.?C1: k<2.?C0: k<3.?C3: k<4.?C2: C4;
          vec3 c2 = mod(id+1.,5.)<1.?C1: mod(id+1.,5.)<2.?C0: mod(id+1.,5.)<3.?C3: mod(id+1.,5.)<4.?C2: C4;
          c=mix(c,c2,smoothstep(.85,1.,band));
          float vein=smoothstep(.03,.0,abs(band-.5)) ; c=mix(c,C0,vein*.6);
          float fibre=fbm(uv*vec2(80.,8.))*.08+fbm(uv*300.)*.05; c=c*(.95+fibre)-.03;
          c+=grain(gl_FragCoord.xy)*.03; gl_FragColor=vec4(c,1.);}`,
    },
    crt: {
      colors: ['#031007', '#33ff88', '#d7ffe6', '#0b3d1f', '#ffb000'],
      frag: `vec3 scene(vec2 uv){ if(HASIMG>.5) return img(uv); vec2 p=uv*vec2(R.x/R.y,1.); float t=T*.25;
          float f=fbm(p*3.+vec2(0.,t)); float bars=smoothstep(.6,.62,fract(uv.y*6.-t*.5))*.15;
          float ring=smoothstep(.02,.0,abs(length(p-vec2(R.x/R.y*.5,.5))-.3-.02*sin(T)))*.8;
          return C3*.6 + C1*(f*.55+bars+ring) + C2*pow(f,6.)*1.5; }
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 d=uv-.5; float r2=dot(d,d); vec2 cu=.5+d*(1.+.18*r2+.08*r2*r2);
          if(cu.x<0.||cu.x>1.||cu.y<0.||cu.y>1.){gl_FragColor=vec4(0.,0.,0.,1.);return;}
          float jit=(h1(floor(T*24.))-.5)*.002*step(.92,h1(floor(T*3.)));
          vec3 c; c.r=scene(cu+vec2(.0015+jit,0.)).r; c.g=scene(cu+vec2(jit,0.)).g; c.b=scene(cu-vec2(.0015-jit,0.)).b;
          vec3 glow=scene(cu+vec2(.004,0.))+scene(cu-vec2(.004,0.))+scene(cu+vec2(0.,.004)); c+=glow*.08;
          float line=.72+.28*sin(cu.y*R.y*1.15*3.14159); c*=line;
          float m=mod(gl_FragCoord.x,3.); c*=vec3(m<1.?1.1:.85,m>=1.&&m<2.?1.1:.85,m>=2.?1.1:.85);
          c*=1.-.15*smoothstep(.0,.1,fract(cu.y*.6-T*.12))*smoothstep(.2,.1,fract(cu.y*.6-T*.12));
          c*=.94+.06*sin(T*55.); c*=1.-r2*1.6; c+=grain(gl_FragCoord.xy)*.06; gl_FragColor=vec4(c,1.);}`,
    },
    velvet: {
      colors: ['#14030a', '#6d0f26', '#c4234a', '#ff9cb1', '#2a0710'],
      frag: `float H(vec2 p){ vec2 q=p; q+=.9*vec2(fbm(p*.6+T*.02),fbm(p*.6+5.-T*.02)); float r=1.-abs(2.*fbm(q*vec2(1.4,2.2))-1.); return r*.75+fbm3(q*vec2(9.,2.5))*.25; }
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.)*2.2; float e=.004;
          float h=H(p); vec3 n=normalize(vec3((H(p-vec2(e,0.))-H(p+vec2(e,0.)))/e*.16,(H(p-vec2(0.,e))-H(p+vec2(0.,e)))/e*.16,1.));
          vec3 L=normalize(vec3((M-.5)*1.6+vec2(.3*sin(T*.2),.2),.7)); float ndl=max(dot(n,L),0.);
          float rim=pow(1.-n.z,1.2); float sheen=pow(rim,.8)*(.5+.5*ndl);
          vec3 c=mix(C0,C1,smoothstep(.3,.9,h)); c=c*(.3+.7*ndl); c+=C2*sheen*1.3*smoothstep(.2,.8,h); c+=C3*pow(sheen,2.5)*1.1;
          float crush=fbm(p*vec2(12.,3.)+h*4.); c*=.85+.3*crush; c+=grain(gl_FragCoord.xy)*.03; gl_FragColor=vec4(c,1.);}`,
    },
    flowers: { colors: ['#efe6d2', '#9c2b2b', '#d98a3a', '#41613a', '#6b4a7a'], canvas: drawFlowers },
    film: {
      colors: ['#e9c28a', '#7a4b2a', '#1a0f08', '#ff5a1f', '#fff2d6'],
      frag: `vec3 pic(vec2 uv){ if(HASIMG>.5) return img(uv); vec2 p=uv*vec2(R.x/R.y,1.);
          vec3 sky=mix(C0,C4,smoothstep(.3,1.,uv.y)); float sun=smoothstep(.16,.0,length(p-vec2(R.x/R.y*.68,.62)));
          float hills=smoothstep(.01,.0,uv.y-.32-.06*fbm(vec2(uv.x*3.,0.)));
          return mix(sky+C3*sun*.6,C1*.7+C2*.3,hills); }
        void main(){vec2 uv=gl_FragCoord.xy/R; float fr=floor(T*24.); vec2 w=vec2(h1(fr)-.5,h1(fr+3.)-.5)*.003; vec2 u=uv+w;
          vec3 c=pic(u); float lum=dot(c,vec3(.3,.59,.11)); c=mix(vec3(lum),c,.8)*vec3(1.05,.98,.85);
          c*=.92+.08*h1(fr+7.);
          for(int i=0;i<3;i++){ float x=h1(fr*.13+float(i)*7.); if(h1(fr+float(i)*3.1)>.5){ c*=1.-.5*smoothstep(.0012,.0,abs(uv.x-x-.002*sin(uv.y*40.)))*step(h1(float(i)+fr),.9); } }
          vec2 dp=uv*vec2(R.x/R.y,1.)*30.; vec2 did=floor(dp); if(h2(did+fr)>.997) c=mix(c,vec3(0.05),smoothstep(.5,.1,length(fract(dp)-.5)));
          if(h2(did*1.7+fr)>.9985) c=mix(c,vec3(1.),smoothstep(.45,.1,length(fract(dp)-.5)));
          vec2 bp=uv*vec2(R.x/R.y,1.)-vec2(R.x/R.y*.88,.82); float burnR=.12+.08*sin(T*.15)+.07*fbm(bp*9.+T*.2); float bd=length(bp)-burnR;
          c=mix(c,C3*1.5,smoothstep(.06,.0,bd)*smoothstep(-.03,.0,bd)); c=mix(c,C2*.3,smoothstep(.015,.0,bd)*smoothstep(-.01,.005,bd)); c=mix(c,C4*1.1,smoothstep(.0,-.02,bd));
          c+=C3*.35*smoothstep(.55,1.,uv.x+.2*sin(T*.3)+.15*uv.y)*(.5+.5*sin(T*.7));
          float sx=gl_FragCoord.x/R.x*R.x; float edge=min(gl_FragCoord.x,R.x-gl_FragCoord.x);
          if(edge<34.){ vec2 sp=vec2(edge-17.,mod(gl_FragCoord.y+T*0.,36.)-18.); float hole=step(abs(sp.x),7.)*step(abs(sp.y),10.); c=mix(C2*.6,vec3(.95,.9,.8),hole); }
          c*=1.-.35*pow(length(uv-.5)*1.3,2.); c+=grain(gl_FragCoord.xy)*.12; gl_FragColor=vec4(c,1.);}`,
    },
    water: {
      colors: ['#0b6e8a', '#1fb5c9', '#bff6ff', '#e9fbff', '#08394a'],
      frag: `float caus(vec2 p,float t){ vec2 i=p; float c=1.; float inten=.005; for(int n=0;n<5;n++){ float tt=t*(1.-(3.5/float(n+1))); i=p+vec2(cos(tt-i.x)+sin(tt+i.y),sin(tt-i.y)+cos(tt+i.x)); c+=1./length(vec2(p.x/(sin(i.x+tt)/inten),p.y/(cos(i.y+tt)/inten))); } c/=5.; c=1.17-pow(c,1.4); return pow(abs(c),8.); }
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.);
          vec2 m=M*vec2(R.x/R.y,1.); float d=length(p-m); vec2 rip=normalize(p-m+1e-4)*sin(d*60.-T*6.)*exp(-d*5.)*.012;
          vec2 q=p+rip+.01*vec2(sin(p.y*9.+T),cos(p.x*8.+T*1.1));
          vec2 tile=fract(q*6.); float grout=smoothstep(.04,.0,min(min(tile.x,1.-tile.x),min(tile.y,1.-tile.y)));
          vec3 c=mix(C0,C1,uv.y*.6+.2); c=mix(c,C4,grout*.35);
          float k=caus(mod(q*6.28*.9,6.28)-250.,T*.5+23.); c+=C2*k*.75; c+=C3*pow(k,3.)*.35;
          c*=1.-.25*length(uv-.5); c+=grain(gl_FragCoord.xy)*.02; gl_FragColor=vec4(c,1.);}`,
    },
    nest: {
      colors: ['#d9c8a6', '#8a7a62', '#4b4237', '#efe4cc', '#b69257'],
      frag: `vec4 hexg(vec2 p){ vec2 r=vec2(1.,1.732); vec2 h=r*.5; vec2 a=mod(p,r)-h; vec2 b=mod(p-h,r)-h; vec2 g=dot(a,a)<dot(b,b)?a:b; return vec4(g,p-g); }
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.)*7.; p+=.18*vec2(fbm(p*.5),fbm(p*.5+7.));
          vec4 hg=hexg(p); vec2 g=hg.xy; vec2 id=hg.zw;
          vec2 ag=abs(g); float hd=max(dot(ag,normalize(vec2(1.,1.732))),ag.x); float wall=smoothstep(.43,.5,hd);
          float depth=smoothstep(.0,.44,hd); float capped=step(.72,h2(floor(id*10.)));
          float stri=fbm(vec2(id.x*3.+g.x*6.,g.y*14.+id.y)); vec3 paper=mix(C1,C0,stri); paper=mix(paper,C4,smoothstep(.6,.8,fbm(id*2.+g*3.))*.5);
          vec3 inside=mix(C2*.6,C1,depth*.9); inside=mix(inside,paper*.95,capped);
          vec3 c=mix(inside,mix(C3,C0,fbm(p*9.)),wall);
          vec3 L=normalize(vec3(M-.5+vec2(-.3,.4),.8)); c*=.8+.35*dot(normalize(vec3(-g*(1.-capped)*1.2,1.)),L);
          float band=fbm(vec2(p.x*.3,p.y*2.)); c=mix(c,c*vec3(.85,.8,.72),smoothstep(.45,.6,band)*.6);
          c+=grain(gl_FragCoord.xy)*.04; gl_FragColor=vec4(c,1.);}`,
    },
    iridescent: {
      colors: ['#ece6f7', '#c9d7ff', '#ffd1e8', '#fff7d6', '#8c83b5'],
      frag: `mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
        float sdT(vec3 p,vec2 t){vec2 q=vec2(length(p.xz)-t.x,p.y);return length(q)-t.y;}
        float sdB(vec3 p,vec3 b,float r){vec3 q=abs(p)-b;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;}
        float map(vec3 p){ float t=T*.35;
          vec3 a=p-vec3(-1.2,.25,0.); a.yz*=rot(t*.7+1.); a.xy*=rot(t*.4); float d=sdT(a,vec2(.55,.22));
          vec3 b=p-vec3(.95,-.35,.3); b.xz*=rot(t*.5); b.xy*=rot(t*.3+.6); d=min(d,sdB(b,vec3(.32),.22));
          vec3 c=p-vec3(.15,.75+.08*sin(t*2.),-.6); d=min(d,length(c)-.38);
          vec3 e=p-vec3(-.25,-.85,.5); e.xy*=rot(t*.6); d=min(d,length(vec2(length(e.xy)-.0,e.z))-.0+sdT(e.xzy,vec2(.35,.12)));
          return d; }
        vec3 nor(vec3 p){vec2 e=vec2(.002,0.);return normalize(vec3(map(p+e.xyy)-map(p-e.xyy),map(p+e.yxy)-map(p-e.yxy),map(p+e.yyx)-map(p-e.yyx)));}
        void main(){vec2 uv=(gl_FragCoord.xy-.5*R)/R.y; vec3 bg=mix(C0,C1,gl_FragCoord.y/R.y*.8)+C2*.25*smoothstep(.9,.0,length(uv-vec2(.5,-.3)));
          vec3 ro=vec3(0.,0.,4.2), rd=normalize(vec3(uv,-1.6)); float t=0.,d; bool hit=false;
          for(int i=0;i<90;i++){ d=map(ro+rd*t); if(d<.001){hit=true;break;} t+=d; if(t>9.)break; }
          vec3 c=bg; if(hit){ vec3 p=ro+rd*t, n=nor(p); float fr=pow(1.-max(dot(n,-rd),0.),1.5);
            vec3 film=.55+.45*cos(6.2831*(vec3(0.,.33,.67)+fr*1.3+dot(n,vec3(.3,.5,.2))*1.2+T*.05));
            vec3 L=normalize(vec3(-.4,.8,.6)); float dif=.5+.5*dot(n,L); float sp=pow(max(dot(reflect(rd,n),L),0.),40.);
            c=mix(C3*dif,film,.55+.35*fr)*(.75+.35*dif)+sp*.9+fr*.25; c=mix(c,bg,.06); }
          else { float sh=0.; c*=1.-.08*smoothstep(1.2,.0,length(uv-vec2(0.,-.9))); }
          c+=grain(gl_FragCoord.xy)*.015; gl_FragColor=vec4(c,1.);}`,
    },
    fog: {
      colors: ['#0d1420', '#ffb347', '#ff4f6d', '#6fd3ff', '#d9e4ee'],
      mask: true,
      frag: `vec3 city(vec2 uv,float blur){ vec2 p=uv*vec2(R.x/R.y,1.); vec3 c=mix(C0*.6,C0*1.6,uv.y);
          for(int i=0;i<26;i++){ float fi=float(i); vec2 o=vec2(h1(fi)*R.x/R.y, .15+h1(fi+40.)*.6); o.x+=.02*sin(T*.2+fi);
            float r=.03+.06*h1(fi+9.)+blur; float d=length(p-o); vec3 lc=h1(fi+3.)<.45?C1:h1(fi+3.)<.7?C2:C3;
            c+=lc*smoothstep(r,r*.4,d)*(.35+.4*h1(fi+5.))*(.85+.15*sin(T*2.+fi)); }
          return c; }
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.);
          vec2 cell=p*vec2(22.,22.); vec2 id=floor(cell); vec2 f=fract(cell)-.5; vec2 o=h22(id)-.5; float r=.12+.22*h2(id+3.);
          float drop=smoothstep(r,r*.75,length(f-o*.6))*step(.7,h2(id+1.));
          vec2 tc=vec2(p.x*60.,0.); float trail=step(.93,h2(floor(tc)))*smoothstep(.8,.0,fract(uv.y*.6+h2(floor(tc))*7.-T*.03))*smoothstep(.45,.0,abs(fract(tc.x)-.5));
          float wipe=texture2D(MASK,vec2(uv.x,1.-uv.y)).r;
          float clear=clamp(max(max(drop,trail),wipe),0.,1.);
          vec2 refr=(f-o*.6)*drop*.04;
          vec3 sharp=city(uv,0.); vec3 soft=city(uv,.06); vec3 lens=city(uv+refr*6.+(f-o*.6)*.03,.01)*1.15+.05;
          vec3 fogc=mix(soft,C4,.42)+.06*fbm(p*3.+T*.02); vec3 c=mix(fogc,sharp,clamp(max(trail,wipe),0.,1.)); c=mix(c,lens,drop*.9);
          c+=drop*.25*smoothstep(.05,.0,abs(length(f-o*.6)-r*.7))*step(0.,f.y-o.y*.6); c+=grain(gl_FragCoord.xy)*.03; gl_FragColor=vec4(c,1.);}`,
    },
    metal: {
      colors: ['#0b0c0f', '#e9edf2', '#6c7380', '#ffffff', '#c7b8ff'],
      frag: `float H(vec2 p){ vec2 q=p+vec2(fbm3(p*.5+T*.05),fbm3(p*.5-T*.04+3.))*1.6; return fbm3(q*.9)+.12*n2(q*3.7); }
        vec3 env(vec3 r){ float y=r.y+.15*r.x; vec3 c=mix(C0,C2*.7,smoothstep(-.7,.0,y)); c=mix(c,C1,smoothstep(-.05,.3,y)*smoothstep(.8,.4,y)); c=mix(c,C0,smoothstep(.35,.0,abs(y-.05))*.0); c+=C3*smoothstep(.12,.0,abs(y-.72))*.8; c=mix(c,C0*1.5,smoothstep(.15,.0,abs(y+.05))*.8); c+=C4*.2*smoothstep(.4,1.,r.x); return c; }
        void main(){vec2 uv=gl_FragCoord.xy/R; vec2 p=uv*vec2(R.x/R.y,1.)*2.; vec2 m=M*vec2(R.x/R.y,1.)*2.; float e=.003;
          float bump=.2*exp(-dot(p-m,p-m)*3.)*sin(length(p-m)*14.-T*3.);
          float h=H(p)+bump; vec3 n=normalize(vec3((H(p-vec2(e,0.))-H(p+vec2(e,0.)))/e*.5,(H(p-vec2(0.,e))-H(p+vec2(0.,e)))/e*.5,1.));
          vec3 r=reflect(normalize(vec3(0.,-.45,-1.)),n); vec3 c=env(r); float fr=pow(1.-n.z,2.); c=mix(c,C1,fr*.3); c*=.85+.3*h;
          c+=grain(gl_FragCoord.xy)*.02; gl_FragColor=vec4(c,1.);}`,
    },
  };

  /* ---------------- pressed flowers (canvas 2D) ---------------- */
  function drawFlowers(cv, o) {
    const g = cv.getContext('2d'), W = cv.width, H = cv.height, r = mulberry(o.seed || 7), C = o.colors;
    g.fillStyle = C[0]; g.fillRect(0, 0, W, H);
    for (let i = 0; i < W * H / 90; i++) { g.fillStyle = `rgba(${r() < .5 ? '120,95,60' : '255,255,245'},${.03 + r() * .05})`; g.fillRect(r() * W, r() * H, 1 + r() * 8, 1); }
    const S = Math.min(W, H) / 900;
    const leaf = (x, y, a, len, wd, col) => {
      g.save(); g.translate(x, y); g.rotate(a);
      g.fillStyle = col; g.globalAlpha = .82; g.beginPath(); g.moveTo(0, 0); g.bezierCurveTo(wd, -len * .3, wd * .8, -len * .8, 0, -len); g.bezierCurveTo(-wd * .8, -len * .8, -wd, -len * .3, 0, 0); g.fill();
      g.globalAlpha = .35; g.strokeStyle = '#1e2a14'; g.lineWidth = 1.2 * S; g.beginPath(); g.moveTo(0, 0); g.quadraticCurveTo(wd * .1, -len * .5, 0, -len); g.stroke();
      for (let k = 1; k < 6; k++) { const yy = -len * k / 6.5; g.beginPath(); g.moveTo(0, yy); g.quadraticCurveTo(wd * .4, yy - len * .05, wd * .7 * Math.sin(Math.PI * k / 6.5), yy - len * .12); g.moveTo(0, yy); g.quadraticCurveTo(-wd * .4, yy - len * .05, -wd * .7 * Math.sin(Math.PI * k / 6.5), yy - len * .12); g.stroke(); }
      g.restore(); g.globalAlpha = 1;
    };
    const flower = (x, y, rad, n, col) => {
      for (let i = 0; i < n; i++) {
        const a = i / n * Math.PI * 2 + r() * .3;
        g.save(); g.translate(x, y); g.rotate(a); g.globalAlpha = .55 + r() * .25;
        const grd = g.createRadialGradient(0, -rad * .5, rad * .1, 0, -rad * .5, rad * .7); grd.addColorStop(0, col); grd.addColorStop(1, 'rgba(60,10,20,.9)');
        g.fillStyle = grd; g.beginPath(); g.ellipse(0, -rad * .55, rad * (.32 + r() * .08), rad * .58, 0, 0, Math.PI * 2); g.fill();
        g.globalAlpha = .25; g.strokeStyle = '#3a0c12'; g.lineWidth = .8 * S; for (let k = -2; k <= 2; k++) { g.beginPath(); g.moveTo(0, -rad * .1); g.quadraticCurveTo(k * rad * .08, -rad * .6, k * rad * .12, -rad * 1.0); g.stroke(); }
        g.restore();
      }
      g.globalAlpha = 1; g.fillStyle = '#2b1b0c'; g.beginPath(); g.arc(x, y, rad * .16, 0, Math.PI * 2); g.fill();
      for (let k = 0; k < 14; k++) { const a = r() * 6.28, d = r() * rad * .22; g.fillStyle = C[2]; g.beginPath(); g.arc(x + Math.cos(a) * d, y + Math.sin(a) * d, 2 * S, 0, 6.3); g.fill(); }
    };
    const count = Math.max(3, Math.round(W / (380 * S)));
    for (let i = 0; i < count; i++) {
      g.save(); const px = (i + .5) / count * W + (r() - .5) * 80 * S; g.translate(px, H * .55); g.rotate((r() - .5) * .7); const sc = .75 + r() * .45; g.scale(sc, sc); g.translate(-px, -H * .55);
      g.shadowColor = 'rgba(60,40,20,.18)'; g.shadowBlur = 6 * S; g.shadowOffsetY = 2 * S;
      const x = px, y = H * (.86 + r() * .08), top = H * (.16 + r() * .3);
      const cx = x + (r() - .5) * 160 * S;
      g.strokeStyle = C[3]; g.lineWidth = 3.2 * S; g.globalAlpha = .85; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(cx, (y + top) / 2, x + (r() - .5) * 60 * S, top); g.stroke(); g.globalAlpha = 1;
      for (let k = 0; k < 5; k++) { const t = .2 + k * .14, lx = x + (cx - x) * 2 * t * (1 - t) + (x - x) * t, ly = y + (top - y) * t; leaf(lx, ly, (k % 2 ? 1 : -1) * (.6 + r() * .5), (70 + r() * 50) * S, (22 + r() * 10) * S, C[3]); }
      flower(x + (r() - .5) * 30 * S, top, (60 + r() * 40) * S, 5 + Math.floor(r() * 4), r() < .5 ? C[1] : r() < .5 ? C[4] : C[2]);
      if (r() < .6) flower(x + (r() - .5) * 120 * S, top + (80 + r() * 90) * S, (28 + r() * 14) * S, 5, C[2]);
      g.shadowColor = 'transparent'; g.save(); g.translate(x, y - 20 * S); g.rotate((r() - .5) * .5); g.fillStyle = 'rgba(245,238,220,.75)'; g.fillRect(-40 * S, -9 * S, 80 * S, 18 * S); g.restore();
      g.restore();
    }
    g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgba(214,196,160,.35)'; g.fillRect(0, 0, W, H); g.globalCompositeOperation = 'source-over';
  }

  /* ---------------- runtime ---------------- */
  const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
  const PVERT = `precision highp float; attribute vec4 a; uniform vec2 R; uniform float T; uniform vec2 M; varying vec3 vc; varying float va; uniform vec3 C1,C2,C3,C4;
    void main(){ float r=a.x, arm=a.y, k=a.z, s=a.w; float t=T*.06;
      float ang = arm*3.14159 + log(r+.05)*2.6 + t*(1.2/(r+.3)) + (k-.5)*.55*(1.-r*.3);
      float spread=(.04+.12*r)*(fract(k*91.7)-.5)*(1.+2.*step(.85,fract(k*7.3)));
      vec3 p=vec3(cos(ang)*r + spread*cos(ang+1.57), (fract(s*37.1)-.5)*.08*(1.2-r) , sin(ang)*r + spread*sin(ang+1.57));
      if(s<.18){ float rr=pow(fract(k*17.3+a.x*5.1),2.)*.22; float a2=k*6.283; p=vec3(cos(a2)*rr,(fract(s*3.1)-.5)*.12,sin(a2)*rr); }
      float tilt=.95+.25*(M.y-.5); mat3 rx=mat3(1.,0.,0.,0.,cos(tilt),-sin(tilt),0.,sin(tilt),cos(tilt)); float yaw=.3*(M.x-.5); mat3 ry=mat3(cos(yaw),0.,sin(yaw),0.,1.,0.,-sin(yaw),0.,cos(yaw));
      p=rx*ry*p; p.z-=2.6; float asp=R.x/R.y; vec2 sc=p.xy/(-p.z)*1.6; sc.x/=asp; sc.x+=.2; sc.y-=.12;
      gl_Position=vec4(sc,0.,1.); gl_PointSize=max(1.5,(2.4+4.*step(.985,fract(s*53.)))*(R.y/700.)*(2.6/(-p.z)));
      vec3 core=C1; vec3 arm1=mix(C2,C3,step(.5,fract(k*13.))); arm1=mix(arm1,C4,step(.8,fract(s*29.)));
      vc=mix(core,arm1,smoothstep(.05,.5,r)); va=(.45+.75*fract(s*71.))*(s<.18?1.4:.9)*(1.+1.5*exp(-r*6.)); }`;
  const PFRAG = 'precision highp float; varying vec3 vc; varying float va; void main(){ vec2 d=gl_PointCoord-.5; float a=smoothstep(.5,.0,length(d)); gl_FragColor=vec4(vc*a*a*va,1.);}';

  const live = new Set();
  let ext = null; // external clock (render)

  function mount(el, name, opts = {}) {
    const def = DEF[name]; if (!def) throw new Error('textures: unknown ' + name + ' (' + Object.keys(DEF).join(', ') + ')');
    const o = Object.assign({ speed: 1, seed: 1, interactive: true, dpr: 1.5 }, opts);
    o.colors = (opts.colors || def.colors).concat(def.colors.slice((opts.colors || []).length));
    if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
    const cv = document.createElement('canvas');
    cv.setAttribute('aria-hidden', 'true');
    Object.assign(cv.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', display: 'block', zIndex: '0', pointerEvents: 'none' });
    el.prepend(cv);
    const inst = { el, canvas: cv, name, o, t0: performance.now(), visible: true, mouse: [0.5, 0.5], destroyed: false };

    const size = () => { const r = el.getBoundingClientRect(); const d = Math.min(devicePixelRatio || 1, o.dpr); cv.width = Math.max(2, Math.round(r.width * d)); cv.height = Math.max(2, Math.round(r.height * d)); };
    size();

    if (def.canvas) { // 2D texture
      inst.draw = () => { size(); def.canvas(cv, o); };
      inst.draw();
      inst.ro = new ResizeObserver(() => inst.draw()); inst.ro.observe(el);
      inst.destroy = () => { inst.ro.disconnect(); cv.remove(); };
      inst.seek = () => {}; inst.set = (n) => { Object.assign(o, n); inst.draw(); };
      return inst;
    }

    const gl = cv.getContext('webgl', { antialias: false, premultipliedAlpha: false, preserveDrawingBuffer: true });
    if (!gl) { el.style.background = `linear-gradient(135deg, ${o.colors[0]}, ${o.colors[1]} 55%, ${o.colors[2]})`; cv.remove(); return { el, set() {}, seek() {}, destroy() {} }; }
    const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(name + ': ' + gl.getShaderInfoLog(s)); return s; };
    const prog = gl.createProgram();
    if (def.points) { gl.attachShader(prog, sh(gl.VERTEX_SHADER, PVERT)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, PFRAG)); }
    else { gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, HEAD + def.frag)); }
    gl.linkProgram(prog); if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(name + ': ' + gl.getProgramInfoLog(prog));
    gl.useProgram(prog);
    const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    let count;
    if (def.points) {
      const n = def.points, rr = mulberry(o.seed * 99 + 5), d = new Float32Array(n * 4);
      for (let i = 0; i < n; i++) { d[i * 4] = Math.pow(rr(), 1.25) * 1.05 + 0.03; d[i * 4 + 1] = Math.floor(rr() * 2); d[i * 4 + 2] = Math.pow(rr(), 1.0); d[i * 4 + 3] = rr(); }
      gl.bufferData(gl.ARRAY_BUFFER, d, gl.STATIC_DRAW); const loc = gl.getAttribLocation(prog, 'a'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 4, gl.FLOAT, false, 0, 0); count = n;
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
    } else {
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const loc = gl.getAttribLocation(prog, 'a'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0); count = 3;
    }
    const U = (k) => gl.getUniformLocation(prog, k);
    const u = { R: U('R'), T: U('T'), M: U('M'), SEED: U('SEED'), HASIMG: U('HASIMG'), IMG: U('IMG'), MASK: U('MASK'), C: [0, 1, 2, 3, 4].map((i) => U('C' + i)) };
    const tex = (unit) => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 255])); return t; };
    const imgTex = tex(0), maskTex = tex(1);
    let hasImg = 0;
    const loadImg = (src) => { if (!src) return; const im = new Image(); im.crossOrigin = 'anonymous'; im.onload = () => { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, imgTex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im); hasImg = 1; inst.render(); }; im.src = src; };
    loadImg(o.image);
    // fog mask: a canvas the pointer wipes, slowly fogging back
    let mask = null, mg = null;
    if (def.mask) {
      mask = document.createElement('canvas'); mask.width = 512; mask.height = Math.round(512 * cv.height / cv.width) || 288; mg = mask.getContext('2d');
      mg.fillStyle = '#000'; mg.fillRect(0, 0, mask.width, mask.height);
      if (o.text) { mg.fillStyle = '#fff'; mg.font = `${Math.round(mask.height * .22)}px "Segoe Script","Brush Script MT",cursive`; mg.textAlign = 'center'; mg.textBaseline = 'middle'; const lines = String(o.text).split('\n'); lines.forEach((l, i) => mg.fillText(l, mask.width * .5, mask.height * (.5 + (i - (lines.length - 1) / 2) * .26))); inst.fixedText = true; }
    }
    inst.render = (tt) => {
      const t = tt != null ? tt : ((performance.now() - inst.t0) / 1000) * o.speed;
      gl.viewport(0, 0, cv.width, cv.height);
      gl.uniform2f(u.R, cv.width, cv.height); gl.uniform1f(u.T, t + o.seed * 13.7); gl.uniform2f(u.M, inst.mouse[0], inst.mouse[1]); gl.uniform1f(u.SEED, o.seed);
      o.colors.slice(0, 5).forEach((c, i) => u.C[i] && gl.uniform3fv(u.C[i], hex(c)));
      if (u.HASIMG) gl.uniform1f(u.HASIMG, hasImg);
      if (u.IMG) { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, imgTex); gl.uniform1i(u.IMG, 0); }
      if (mask) {
        if (!inst.fixedText && tt == null) { mg.fillStyle = 'rgba(0,0,0,0.006)'; mg.fillRect(0, 0, mask.width, mask.height); }
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, maskTex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, mask); gl.uniform1i(u.MASK, 1);
      }
      if (def.points) { gl.clearColor(...hex(o.colors[0]), 1); gl.clear(gl.COLOR_BUFFER_BIT); }
      gl.drawArrays(def.points ? gl.POINTS : gl.TRIANGLES, 0, count);
    };
    const onMove = (e) => {
      const r = el.getBoundingClientRect(); const x = (e.clientX - r.left) / r.width, y = 1 - (e.clientY - r.top) / r.height;
      if (x < 0 || x > 1 || y < 0 || y > 1) return;
      inst.mouse = [x, y];
      if (mask && !inst.fixedText) { mg.fillStyle = '#fff'; mg.beginPath(); mg.arc(x * mask.width, (1 - y) * mask.height, mask.width * .035, 0, 6.3); mg.fill(); }
    };
    if (o.interactive) addEventListener('pointermove', onMove, { passive: true });
    const io = new IntersectionObserver((es) => { inst.visible = es[0].isIntersecting; }); io.observe(el);
    const ro = new ResizeObserver(() => { size(); inst.render(); }); ro.observe(el);
    const loop = () => { if (inst.destroyed) return; if (inst.visible && !ext && !o.still && !RM) inst.render(); inst.raf = requestAnimationFrame(loop); };
    inst.render(0); if (!o.still && !RM) loop();
    inst.seek = (t) => inst.render(t);
    inst.set = (n) => { Object.assign(o, n); if (n.image) loadImg(n.image); inst.render(); };
    inst.destroy = () => { inst.destroyed = true; cancelAnimationFrame(inst.raf); io.disconnect(); ro.disconnect(); removeEventListener('pointermove', onMove); live.delete(inst); cv.remove(); };
    live.add(inst);
    return inst;
  }

  const api = {
    names: Object.keys(DEF),
    defaults: (n) => DEF[n] && DEF[n].colors.slice(),
    mount,
    // mount every [data-texture="name"] element; options from data-colors="#a,#b" data-seed data-image data-text
    auto(root = document) { return [...root.querySelectorAll('[data-texture]')].map((el) => mount(el, el.dataset.texture, { colors: el.dataset.colors ? el.dataset.colors.split(',') : undefined, seed: +el.dataset.seed || 1, image: el.dataset.image, text: el.dataset.text })); },
    seek(t) { ext = true; for (const i of live) i.seek(t); },
  };
  window.Textures = api;
  if (!window.__seek) { window.__seek = (t) => api.seek(t); window.__duration = window.__duration || 10; }
})();
