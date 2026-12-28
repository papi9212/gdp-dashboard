import math,random
R=random.Random(7)
def poly(p):return 'M'+'L'.join(f'{x:.1f} {y:.1f}' for x,y in p)+'Z'
def baobab(x,y,h,seed):
    """Tronc renflé, branches courtes et ramifiées, petites touffes de feuilles."""
    r=random.Random(seed);o=[];w=h*.17
    top=y-h*.55
    o.append(f'M{x-w*1.25:.1f} {y:.1f}C{x-w:.1f} {y-h*.06:.1f} {x-w*1.15:.1f} {y-h*.3:.1f} {x-w*.72:.1f} {top:.1f}L{x+w*.72:.1f} {top:.1f}C{x+w*1.15:.1f} {y-h*.3:.1f} {x+w:.1f} {y-h*.06:.1f} {x+w*1.25:.1f} {y:.1f}Z')
    leaf=[]
    def br(x,y,a,l,t,n):
        x2,y2=x+math.cos(a)*l,y-math.sin(a)*l;t2=t*.58
        dx,dy=math.sin(a),math.cos(a)
        o.append(poly([(x-dx*t/2,y-dy*t/2),(x+dx*t/2,y+dy*t/2),(x2+dx*t2/2,y2+dy*t2/2),(x2-dx*t2/2,y2-dy*t2/2)]))
        if n==0:
            for _ in range(3):leaf.append((x2+r.uniform(-1,1)*h*.05,y2+r.uniform(-1,.6)*h*.03,h*r.uniform(.028,.05)))
            return
        for d in ((-.42,.38) if n>1 else (-.5,0,.5)):br(x2,y2,a+d+r.uniform(-.14,.14),l*r.uniform(.62,.78),t2,n-1)
    for k,a in enumerate((.42,.95,1.57,2.19,2.72)):
        br(x-w*.6*math.cos(math.pi-a)*1.0,top+h*.02,a,h*r.uniform(.17,.22),w*.62,3)
    return ''.join(o),''.join(f'<ellipse cx="{a:.1f}" cy="{b:.1f}" rx="{c*1.5:.1f}" ry="{c*.75:.1f}"/>' for a,b,c in leaf)
def colline(y,amp,pas,seed,W=1600,H=520):
    r=random.Random(seed);ph=[r.uniform(0,6) for _ in range(3)]
    p=[(x,y+amp*(math.sin(x/pas+ph[0])+.45*math.sin(x/pas*2.3+ph[1]))) for x in range(0,W+20,20)]
    return poly([(0,H)]+p+[(W,H)]),lambda q:y+amp*(math.sin(q/pas+ph[0])+.45*math.sin(q/pas*2.3+ph[1]))
def pirogue(x,y,s,c1,c2):
    f=lambda a,b:f'{x+a*s:.1f} {y+b*s:.1f}'
    return (f'<path fill="{c1}" d="M{f(-60,-15)}C{f(-35,2)} {f(35,2)} {f(62,-17)}C{f(50,6)} {f(38,12)} {f(28,12)}L{f(-30,12)}C{f(-42,12)} {f(-52,2)} {f(-60,-15)}Z"/>'
     f'<path fill="none" stroke="{c2}" stroke-width="{2.6*s:.1f}" d="M{f(-53,-7)}C{f(-32,6)} {f(32,6)} {f(55,-9)}"/>'
     +''.join(f'<path fill="#17302D" d="M{f(a-4,2)}L{f(a-3.4,-13)}L{f(a+3.4,-13)}L{f(a+4,2)}Z"/><circle fill="#17302D" cx="{x+a*s:.1f}" cy="{y-17*s:.1f}" r="{3.6*s:.1f}"/>' for a in (-24,4,26))
     +f'<path stroke="#17302D" stroke-width="{1.8*s:.1f}" d="M{f(28,-10)}L{f(43,14)}"/>')
def drone(x,y,s):
    p=lambda a,b:f'{x+a*s:.1f} {y+b*s:.1f}'
    return (f'<path fill="url(#cone)" d="M{p(-5,8)}L{p(-120,250)}L{p(95,250)}L{p(5,8)}Z"/><g stroke="#fff" stroke-width="{3*s:.1f}" stroke-linecap="round" fill="none"><path d="M{p(-26,-4)}L{p(26,-4)}M{p(-26,-4)}L{p(-26,-11)}M{p(26,-4)}L{p(26,-11)}"/>'
     f'<path stroke-width="{2*s:.1f}" d="M{p(-42,-12)}L{p(-10,-12)}M{p(10,-12)}L{p(42,-12)}M{p(-9,4)}L{p(-14,13)}M{p(9,4)}L{p(14,13)}"/></g><rect x="{x-12*s:.1f}" y="{y-9*s:.1f}" width="{24*s:.1f}" height="{13*s:.1f}" rx="{5*s:.1f}" fill="#fff"/><circle cx="{x}" cy="{y+6*s:.1f}" r="{4*s:.1f}" fill="#17302D"/>')
def scene():
    W,H=1600,520;o=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax slice">'
    '<defs><linearGradient id="ciel" x2="0" y2="1"><stop stop-color="#0B4A47"/><stop offset=".42" stop-color="#2E7F6E"/><stop offset=".66" stop-color="#E9B44C"/><stop offset=".78" stop-color="#F0803C"/></linearGradient>'
    '<linearGradient id="mer" x2="0" y2="1"><stop stop-color="#E08A45"/><stop offset=".25" stop-color="#1F7A78"/><stop offset="1" stop-color="#0B4A47"/></linearGradient>'
    '<linearGradient id="cone" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
    f'<rect width="{W}" height="{H}" fill="url(#ciel)"/><circle cx="1010" cy="350" r="66" fill="#FFE3A0"/><circle cx="1010" cy="350" r="105" fill="#FFE3A0" opacity=".2"/>',
    f'<rect y="372" width="{W}" height="{H-372}" fill="url(#mer)"/>']
    for i in range(26):
        y=378+i*4.2;l=R.uniform(14,60)*(1.3-i*.03);x=1010+R.uniform(-1,1)*(28+i*3.2)
        o.append(f'<rect x="{x-l/2:.0f}" y="{y:.0f}" width="{l:.0f}" height="2.2" rx="1" fill="#FFE3A0" opacity="{.75-i*.022:.2f}"/>')
    o.append(pirogue(840,426,.72,'#C8352B','#FCD116')+pirogue(1110,452,1.05,'#0E8A4B','#FCD116'))
    d,_=colline(388,7,120,3);o.append(f'<path fill="#8C4A26" opacity=".85" d="M1230 392C1330 368 1460 372 1600 360L1600 520L1330 520C1300 470 1270 420 1230 392Z"/>')
    o.append('<path fill="#17302D" d="M1290 520C1330 452 1450 434 1600 428L1600 520Z"/>')
    for x,y,h,s in ((1500,446,205,4),(1385,474,120,9)):
        t,l=baobab(x,y,h,s);o.append(f'<path fill="#17302D" d="{t}"/><g fill="#17302D">{l}</g>')
    o.append('</svg>');return ''.join(o)
def bas():
    W,H=1600,300;c1,f1=colline(236,9,170,5,W,H);c2,f2=colline(262,7,130,11,W,H)
    o=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax slice"><path fill="#EADFC3" opacity=".55" d="{c1}"/>']
    for x,h,s,q in ((150,120,3,1),(1130,150,4,1),(1390,215,8,2),(330,205,12,2),(760,95,15,1)):
        t,l=baobab(x,(f1 if q==1 else f2)(x)+5,h,s);c='#E3E9DE' if q==1 else '#D6E1D7';o.append(f'<g fill="{c}"><path d="{t}"/>{l}</g>')
    o.append(f'<path fill="#E0E8DD" d="{c2}"/></svg>');return ''.join(o)
import sys;D=sys.argv[1]
open(D+'/drone.svg','w').write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 290"><defs><linearGradient id="cone" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'+drone(130,30,1.05)+'</svg>')
open(D+'/heros.svg','w').write(scene());open(D+'/paysage.svg','w').write(bas())
