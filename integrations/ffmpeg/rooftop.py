"""Deterministic 2.5-D cinematic art for the rooftop stock recipe."""
from functools import lru_cache
from math import cos, exp, pi, sin
import random

from PIL import Image, ImageChops, ImageDraw

PALETTE = {
    "demo-teal": (("#8eeed8", "#358c9b", "#1c4a67"), "#9effe4"),
    "demo-orange": (("#ffd4a0", "#bb6a6d", "#734460"), "#ffd29a"),
}


def lerp(a, b, t):
    return tuple(int(c+(d-c)*t) for c,d in zip(a,b))


def smooth(x):
    x = min(max(x,0),1)
    return x*x*(3-2*x)


class Painter:
    """Art direction in an adaptable 360×640 viewport, rasterized at output size."""
    def __init__(self, image, origin=0):
        self.d = ImageDraw.Draw(image)
        self.sy = image.height / 640
        self.sx = min(image.width / 360, self.sy)
        self.cx = (image.width - 360*self.sx)/2+origin*self.sx
        self.left=-self.cx/self.sx
        self.right=(image.width-self.cx)/self.sx

    def pt(self, v):
        return (round(v[0]*self.sx+self.cx),round(v[1]*self.sy))

    def poly(self, vertices, fill, outline=None):
        self.d.polygon([self.pt(p) for p in vertices],fill=fill,outline=outline)

    def line(self, vertices, color, width=1):
        self.d.line([self.pt(p) for p in vertices],fill=color,width=max(1,round(width*self.sx)),joint="curve")

    def rect(self, x0,y0,x1,y1, fill):
        self.d.rectangle([self.pt((x0,y0)),self.pt((x1,y1))],fill=fill)

    def disk(self, x,y,rx,ry, fill, outline=None, width=1):
        self.d.ellipse([self.pt((x-rx,y-ry)),self.pt((x+rx,y+ry))],fill=fill,outline=outline,width=max(1,round(width*self.sx)))

    def capsule(self,x0,y0,x1,y1,r,fill,outline=None):
        self.d.rounded_rectangle([self.pt((x0,y0)),self.pt((x1,y1))],radius=max(0,round(r*self.sx)),fill=fill,outline=outline)


@lru_cache(maxsize=12)
def sky(width,height,shot):
    im=Image.new("RGB",(width,height))
    p=Painter(im)
    horizon={"wide":(64,44,94),"insert":(50,52,82),"reaction":(86,50,112)}[shot]
    for y in range(height):
        color=lerp((7,12,36),horizon,(y/height)**1.8)
        p.d.line((0,y,width,y),fill=color)
    rnd=random.Random(109)
    for _ in range(125):
        x=rnd.uniform(p.left,p.right)
        y=rnd.uniform(19,435)
        r=rnd.choices([.45,.7,1,1.7],[40,30,20,3])[0]
        p.disk(x,y,r,r,rnd.choice(["#666b8f","#7f7e9a","#9c9bae","#d0c3c1"]))
    mx,my,mr={"wide":(266,138,29),"insert":(76,159,42),"reaction":(282,104,47)}[shot]
    for i in range(15,1,-1):
        z=1+i*.105
        color=lerp((13,18,45),(65,56,81),(.97-i*.055)**2)
        p.disk(mx,my,mr*z,mr*z,color)
    p.disk(mx,my,mr,mr,"#d0bba5")
    p.disk(mx+4,my-4,mr*.91,mr*.91,"#f0d5b7")
    for x,y,rr in [(-7,-5,.18),(11,7,.12),(-8,14,.07),(10,-13,.11),(-18,2,.07)]:
        p.disk(mx+x*mr/30,my+y*mr/30,mr*rr,mr*rr,"#dac2af")
    return im


@lru_cache(maxsize=9)
def skyline(width,height,level,angle):
    im=Image.new("RGBA",(width,height))
    p=Painter(im)
    rnd=random.Random(240+level)
    x=p.left-115
    while x<p.right+115:
        w=rnd.uniform(13,42)/(1.35 if level==0 else 1)
        top={0:355,1:374,2:411}[level]-rnd.uniform(12,95)*(level+1)*.48
        p.rect(x,top,x+w,640,["#282943","#1a213c","#121c35"][level])
        p.rect(x+2,top+4,x+max(2.5,w*.16),640,["#272842","#212644","#1e2542"][level])
        if rnd.random()<.34:
            p.line([(x+w*.57,top-13),(x+w*.57,top)],["#444258","#514361","#3f375a"][level],.65)
            p.disk(x+w*.57,top-13,.7,.9,"#c66a78")
        for v in range(5,int(w)-2,5+level):
            for t in range(int(top+9),443,8+2*level):
                if rnd.random()<.32:
                    p.rect(x+v,t,x+v+1.5+level*.55,t+2+level*.4,
                           rnd.choice(["#8a676d","#b78573","#47667d","#6e688e"]))
        x+=w+rnd.uniform(1.3,4.0)
    scale=1+(0,.03,.08)[level]*(1 if angle!='wide' else .1)
    return im.resize((round(width*scale),round(height*scale)),Image.Resampling.BILINEAR) if scale>1 else im


@lru_cache(maxsize=64)
def _halo(radius,color):
    n=2*radius+1
    result=Image.new("RGB",(n,n))
    row=[]
    for y in range(n):
        for x in range(n):
            q=((x-radius)**2+(y-radius)**2)/(radius*radius)
            t=max(0,(exp(-q*5)-.0068))*.58
            row.append(tuple(int(c*t) for c in color))
    result.putdata(row)
    return result


def halo(im,p,x,y,r,color,amount=1):
    # Work at low resolution and interpolate to make the soft light inexpensive.
    r=max(1,round(r*p.sx))
    sprite=_halo(44,color).resize((2*r,2*r),Image.Resampling.BILINEAR)
    if amount<1:
        sprite=sprite.point(lambda v:int(v*amount))
    cx,cy=p.pt((x,y))
    a,b,c,d=max(cx-r,0),max(cy-r,0),min(cx+r,im.width),min(cy+r,im.height)
    if a<c and b<d:
        box=(a,b,c,d)
        im.paste(ImageChops.screen(im.crop(box),sprite.crop((a-cx+r,b-cy+r,c-cx+r,d-cy+r))), (a,b))


def rooftop(p, variant, drift):
    # Perspectival slabs, venetian parapet, neon utility puddles.
    roof={"wide":468,"insert":492,"reaction":518}[variant]
    p.rect(p.left,roof,p.right,640,"#16182e")
    for j in range(10):
        q=(j/9)**1.7
        y=roof+q*(640-roof)
        p.rect(p.left,y,p.right,min(640,y+max(2,2+j*3)),lerp((26,27,50),(14,19,36),q))
    for j in range(-9,10):
        x=176+j*26+drift*.21
        p.line([(x,roof),(176+j*78+drift,672)],"#323148",.85)
        p.line([(x+1,roof+2),(180+j*78+drift,672)],"#1c233c",.7)
    p.poly([(p.left,roof-16),(p.right,roof-16),(p.right,roof+3),(p.left,roof+3)],"#232743")
    p.line([(p.left,roof-16),(p.right,roof-16)],"#5e5773",1.7)
    for x in range(round(p.left)-5,round(p.right)+15,32):
        p.line([(x+drift*.38,roof-15),(x+drift*.38+2,roof+3)],"#3a3d58",1)
    for x in (21,330):
        p.disk(x,roof-16,2,2,"#fa9786")
        p.line([(x,roof-15),(x,roof-5)],"#a35c77",2)
    return roof


def robot(p,x,y,u,name,*,time,gaze=0,recoil=0,talk=False,pose=0,lit=0,foreground=False):
    shades,led=PALETTE[name]
    # Each laminated shell gets a secondary edge and late-amber reflected light.
    top,side,deep=shades
    wob=2*sin(time*4.05)-9*recoil
    lean=7*gaze*recoil
    def Q(a,b):
        return x+(a+lean*min(1,-b/130))*u,y+(b+wob*min(1,-b/85))*u
    def box(a,b,c,d,r,fill,outline=None):
        p.capsule(*Q(a,b),*Q(c,d),r*u,fill,outline)
    def poly(points,fill,stroke=None): p.poly([Q(*a) for a in points],fill,stroke)
    def line(points,fill,w): p.line([Q(*a) for a in points],fill,w*u)
    p.disk(x+3*u,y,40*u,9*u,"#0d1124")
    leg="#23304a"
    for j in (-1,1):
        a=j*15
        box(a-6,-37,a+6,-5,4,leg)
        box(a-11,-11,a+11,2,4,deep)
        line([(a-8,-8),(a+8,-8)],side,1.35)
        line([(a-6,-21),(a+6,-21)],"#556179",1.2)
    poly([(-28,-70),(18,-72),(30,-65),(29,-31),(-21,-23),(-31,-34)],deep)
    poly([(-27,-69),(18,-71),(22,-64),(20,-33),(-19,-28),(-28,-34)],side)
    poly([(-28,-69),(17,-74),(26,-67),(20,-63),(-26,-61)],top)
    line([(-24,-62),(-24,-35),(-16,-31)],led,1)
    box(-11,-56,9,-38,3,"#19273c")
    for j in range(3):
        p.disk(*Q(-6+j*5,-46),1.2*u,1.2*u,led)
    for j in (-1,1):
        b=-37 - recoil*22 - (pose*21 if j==1 else pose*3)
        a=j*(39+pose*9)
        poly([(j*27,-63),(j*33,-60),(a,b-5),(a-j*5,b)],side)
        p.disk(*Q(a,b-2),6*u,5*u,deep)
        line([(a-j*3,b-3),(a+j*4,b+2),(a+j*5,b-2)],top,1.55)
    depth=8 if gaze<0 else -8
    poly([(-33,-118),(28,-116),(36,-107),(35,-76),(24,-64),(-31,-66),(-38,-81),(-38,-108)],deep)
    poly([(-31,-119),(27,-119),(35,-111),(23,-103),(-30,-104),(-37,-110)],top)
    poly([(-35,-109+abs(depth)*.15),(25,-110),(30,-103),(29,-76),(16,-68),(-32,-71),(-36,-79)],side)
    box(-29,-106,24,-76,6,"#10172d",deep)
    # Face tracks partner or object and holds a raised, skeptical brow on payoff.
    pupil=gaze*3
    blink=(int(time*24+7)%94 in (55,56,57)) and recoil<.45
    ey=3 if blink else (11+recoil*4)
    for a in (-20,7):
        box(a+pupil,-98,a+7+pupil,-98+ey,2,led)
    if recoil>.55:
        line([(-24+pupil,-102),(-12+pupil,-104)],led,1)
        p.disk(*Q(-2+pupil,-80),3.1*u,4.5*u,led)
    elif talk:
        h=2+3*abs(sin(time*29))
        box(-8+pupil,-84,3+pupil,-84+h,1.5,led)
    else:
        line([(-7+pupil,-83),(1+pupil,-83),(4+pupil,-85 if foreground else -82)],led,1.5)
    if lit>.03:
        highlight=lerp((130,102,120),(255,213,134),lit)
        line([(-33,-111),(-28,-115),(24,-115)],highlight,1.5+lit*2)
        e=26 if x<180 else -31
        line([(e,-103),(e,-80),(e-5*(1 if e>0 else -1),-72)],highlight,1.5+lit*u*.14)
        line([(-17,-30),(17,-30)],highlight,1.25)
    line([(-4,-118),(gaze*5,-133)],side,3)
    p.disk(*Q(gaze*5,-134),3*u,3*u,led)


def star(p,x,y,r,t):
    # Rounded perspective proxy for a faceted extruded five-point star. Rotate
    # around two axes; z-sort sides and front triangles before painting.
    theta=t*2.4+.2
    tilt=t*1.23+.21
    def project(a,b,c):
        X=a*cos(theta)+c*sin(theta)
        Z=-a*sin(theta)+c*cos(theta)
        Y=b*cos(tilt)-Z*sin(tilt)
        D=b*sin(tilt)+Z*cos(tilt)
        w=1/(1-D*.31)
        return x+X*r*w,y+Y*r*w,D
    v=[]
    for d in (-.15,.15):
        for j in range(10):
            a=j*pi/5+t*.39
            l=1 if j%2==0 else .42
            v.append(project(sin(a)*l,-cos(a)*l,d))
    faces=[]
    for j in range(10):
        k=(j+1)%10
        faces.append(([v[j],v[k],v[k+10],v[j+10]],"#9c5b74" if j%2 else "#f09168"))
    gold=["#fff9d0","#ffde86","#ffd579","#fff4b0","#ffac67","#ffe4a2"]
    for level in [0,1]:
        pivot=project(-.09,.07,-.20 if level==0 else .23)
        for j in range(10):
            faces.append(([pivot,v[level*10+j],v[level*10+(j+1)%10]],gold[(j+level*2)%len(gold)]))
    for vertices,color in sorted(faces,key=lambda i:sum(pt[2] for pt in i[0])/len(i[0])):
        p.poly([(i,j) for i,j,_ in vertices],color)
    bright=max(v,key=lambda a:a[-1])
    p.disk(bright[0],bright[1],max(1,r*.023),max(1,r*.023),"#fffce2")


def sparks(p,x,y,r,t,amount,pulse):
    for j in range(36):
        u=(j * 37 % 103)/103
        phase=t*(.35+u*.45)+j*.91
        rr=(r*(.66+u*.69)+pulse*80*u)*(1+.13*sin(t+j))
        yy=.54*sin(phase)*rr+(j%4)*sin(phase*.4)
        xx=cos(phase)*rr
        size=.55+(1.4+amount*1.1)*(1-u)
        p.disk(x+xx,y+yy,size,size,"#fff1bb" if j%3==0 else "#eab093")
        if j%10==0:
            p.line([(x+xx-size*2.2,y+yy),(x+xx+size*2.2,y+yy)],"#fff5cb",1)
            p.line([(x+xx,y+yy-size*2.2),(x+xx,y+yy+size*2.2)],"#fff5cb",1)
    for j in range(2):
        ring=r*(.8+j*.24)+pulse*(80-j*11)
        if ring<4:
            continue
        a=(t*.6+j*.4)%(pi*2)
        pts=[(x+ring*cos(a+v*.049),y+ring*.46*sin(a+v*.049)) for v in range(75)]
        p.line(pts,"#f8c992" if j==0 else "#b77779",1.4 if j==0 else .7)


def ticket(p,x,y,t):
    shift=3*sin(t*9)
    p.poly([(x,y),(x+12,y-2),(x+21+shift,y+29),(x+12+shift,y+36),(x+5,y+31)],"#ffddac","#fff5ce")
    for j in range(7):
        a=j*3
        p.line([(x+4+shift*j/8,y+4+a),(x+10+shift*j/8,y+3+a)],"#a47880",.8)


def draw(episode,shot,plan,frame,width,height):
    is_prop=shot.get("prop")=="demo-star"
    foreshadow=episode.get("title")=="A Little Space" and any(s.get("prop")=="demo-star" for s in episode["shots"])
    angle = "insert" if shot["action"]=="drop" and is_prop else "reaction" if shot["action"]=="grow" and is_prop else "wide"
    t=frame/24
    glob=(frame+plan["start"])/24
    dlen=(plan["end"]-plan["start"])/24
    u=smooth(t/dlen)
    if angle=="wide":
        drift=-8+24*u
    elif angle=="insert":
        drift=18-29*u
    else:
        drift=-20+12*u
    im=sky(width,height,angle).copy()
    p=Painter(im)
    for level in range(3):
        layer=skyline(width,height,level,angle)
        xx=round(p.sx*drift*(.24+level*.28)-(layer.width-width)*.5)
        dy=round(p.sy*({"wide":0,"insert":41,"reaction":72}[angle] + level*2))
        im.paste(layer,(xx,dy),layer)
    p=Painter(im)
    roof=rooftop(p,angle,drift)
    if angle=="wide":
        x,y,r=179+drift*.42,410+sin(t*1.75)*5,6.5+3.5*smooth((t-1.95)/.9)
        flash=0
        lit=.15+u*.16
    elif angle=="insert":
        impact=(plan.get("impactFrame") or plan["start"]+12)-plan["start"]
        arrival=min(frame/max(1,impact),1)
        after=max(0,(frame-impact)/24)
        x=173+17*sin(t*2.9)+4*sin(t*7.3)
        y=284+116*arrival**1.72 - abs(sin(after*7.8))*38*exp(-after*3.7)
        r=24+47*smooth(.25+t/1.45)
        flash=exp(-after*5.8) if frame>=impact else 0
        lit=.43+.50*flash
    else:
        # Growing center starts well above the pair, then rises with a whiplash ease.
        swell=smooth(t/.94)
        x=179+29*sin(u*pi*1.85)
        y=331-136*swell+8*sin(t*3.8)
        r=35+61*swell+5*sin(t*4)
        flash=.35*exp(-max(0,t-.43)*2.15)*smooth(t/.35)
        lit=.6+.4*swell
    if is_prop or foreshadow:
        halo(im,p,x,y,r*2.65+36,(233,110,181),min(1,lit+.26))
        halo(im,p,x,y,r*1.55+19,(239,171,102),min(1,lit+.5*flash))
        halo(im,p,x,roof+43 if angle=="wide" else roof+22,r*.95+34,(186,93,137),lit*.37+flash*.21)
    p=Painter(im)
    shadow_y=roof+38
    if angle!="wide":
        p.disk(x,shadow_y,26+r*.18,10+r*.03,"#292332")
        p.disk(x,shadow_y,19+r*.11,6+r*.025,"#46323c")
    active=next((a["speaker"] for a in plan["lines"] if a["start"]<=frame+plan["start"]<a["end"]),None)
    cast=[c for c in episode.get("cast",[]) if c["character"] in PALETTE][:2]
    for j,c in enumerate(cast):
        if angle=="wide":
            pos=[(86+drift*.1,roof+54,1.05),(277+drift*.11,roof+56,1.20)][j]
            recoil=.05
            pose=(.75 if j==0 else .15)*smooth((t-.45)/.67)
            if shot["action"]=="wave":
                pose=.28+.67*(.5+.5*sin(t*7.4))
            if len(cast)==1:
                pos=(179+drift*.13,roof+55,1.16)
        elif angle=="insert":
            pos=[(5+drift*.16,roof+73,1.85),(350+drift*.11,roof+75,1.7)][j]
            recoil=flash*.56
            pose=.74-flash*.15
        else:
            recoil=smooth((t-.34)/.37)*(1-.36*smooth((t-1.4)/.94))
            pos=[(66-14*recoil+drift*.21,roof+74,1.25),(278+18*recoil+drift*.16,roof+85,1.63)][j]
            pose=.1+recoil*.64
        robot(p,*pos,c["character"],time=glob+.16*j,gaze=(1 if j==0 else -1),
              recoil=recoil,talk=active==c["id"],pose=pose,lit=lit,foreground=j==1)
    if is_prop or (angle=="wide" and foreshadow):
        star(p,x,y,r,glob)
        sparks(p,x,y,r,glob,(.1 if angle=="wide" else lit),flash)
    if angle=="reaction":
        # Physical sight gag: the receipt uncurls behind the glowing star and
        # wafts down between the pair, timed to the final line.
        paper=smooth((t-1.04)/.5)
        if paper>0:
            ticket(p,190+30*paper+10*sin(t*4.7),318+82*paper,t)
    if angle=="wide" and t<1.10 and episode.get("title")=="A Little Space":
        # Brief title, absent after the first beat so the picture carries the story.
        from .illustrate import font
        alpha=smooth((1.1-t)/.43)
        color=lerp((75,71,99),(238,229,218),alpha)
        p.d.text(p.pt((28,76)),"A LITTLE",fill=color,font=font(max(11,round(13*p.sx)),True))
        p.d.text(p.pt((26,92)),"SPACE",fill=color,font=font(max(20,round(35*p.sx)),True))
    return im
