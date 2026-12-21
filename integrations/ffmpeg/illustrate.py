"""Original locally generated illustration; not a physics simulation."""
from functools import lru_cache
from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageFont

PALETTES = {"demo-teal": ("#6ee7c7", "#168d81"), "demo-orange": ("#ff9b69", "#bb544a")}


@lru_cache(maxsize=12)
def font(size: int, bold: bool = False):
    names = (("DejaVuSans-Bold.ttf", "arialbd.ttf") if bold else ("DejaVuSans.ttf", "arial.ttf"))
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _star(cx, cy, r, angle=0):
    return [(cx + (r if j % 2 == 0 else r * .44) * sin(angle + j * pi / 5),
             cy - (r if j % 2 == 0 else r * .44) * cos(angle + j * pi / 5)) for j in range(10)]


@lru_cache(maxsize=16)
def background(width, height, environment):
    im = Image.new("RGB", (width, height), "#142039")
    d = ImageDraw.Draw(im)
    for y in range(height):
        u = y / height
        color = (int(18 + 13 * u), int(26 + 39 * u), int(54 + 35 * u))
        d.line((0, y, width, y), fill=color)
    u = min(width / 360, height / 510)
    for i in range(42):
        x = (i * 199 + 13) % width
        y = ((i * 43 + 19) % max(1, int(height * .59)))
        r = (1 + i % 3 * .23) * u
        d.ellipse((x-r, y-r, x+r, y+r), fill=("#546482", "#626c89", "#7c879d")[i%3])
    floor = int(height * .735)
    if environment == "demo-rooftop":
        moon_x, moon_y = width * .71, height * .25
        for factor, color in [(2.7,"#283552"), (2.3,"#2d3b58"), (1.7,"#3b4864"), (1,"#f9dfaa")]:
            r = 31 * u * factor
            d.ellipse((moon_x-r, moon_y-r, moon_x+r, moon_y+r), fill=color)
        for j in range(14):
            x = j * width / 13
            top = floor - (j * 17 % 52 + 20) * u
            ww = (12 + j * 9 % 24) * u
            d.rectangle((x, top, x + ww, floor), fill=("#1a2945", "#223252", "#253755")[j%3])
            for k in range(4):
                yy = top + (k + 1) * 7 * u
                if yy < floor - 4*u:
                    d.rectangle((x + 5*u, yy, x + 8*u, yy + 1.7*u), fill="#807c91")
    else:
        for j in range(2):
            left = width * (.19 + .38*j)
            d.rounded_rectangle((left, height*.21, left+width*.24, height*.50), radius=9*u, fill="#293655", outline="#536583", width=max(1,int(2*u)))
            d.line((left+width*.12, height*.21, left+width*.12, height*.50), fill="#536583", width=max(1,int(2*u)))
            d.line((left, height*.35, left+width*.24, height*.35), fill="#536583", width=max(1,int(2*u)))
    d.rectangle((0, floor, width, height), fill="#121c31")
    d.line((0, floor, width, floor), fill="#536683", width=max(1,int(2*u)))
    for k in range(-4,5):
        d.line((width*.5 + k*width*.12, floor, width*.5 + k*width*.33, height), fill="#24324a", width=max(1,int(u)))
    for f in (.76,.80,.86,.94):
        d.line((0,height*f,width,height*f), fill="#27334b", width=max(1,int(u)))
    return im


def _robot(draw, x, floor, scale, character, bob, talking, blink, wave):
    light, shade = PALETTES[character]
    def box(x0, y0, x1, y1):
        return tuple((x + f*scale if i % 2 == 0 else floor + f*scale) for i, f in enumerate((x0,y0,x1,y1)))
    def rbox(coords, color, radius=6):
        draw.rounded_rectangle(box(*coords), radius=max(1, int(radius*scale)), fill=color)
    draw.ellipse(box(-40,-7,40,9), fill="#0c1428")
    rbox((-24,-34,-7,-4),"#293c58")
    rbox((7,-34,24,-4),"#293c58")
    rbox((-30,-12,-6,1),shade)
    rbox((6,-12,30,1),shade)
    arm = -58 - 37 * wave
    rbox((-37,-65,-26,-36),shade)
    rbox((26,arm,38,arm+31),shade)
    rbox((-25,-63,25,-23),shade)
    rbox((-24,-63,21,-29),light)
    rbox((-8,-53,9,-40),"#daeef5",4)
    dy = 3 * bob
    rbox((-34,-113+dy,33,-57+dy),shade,10)
    rbox((-34,-113+dy,28,-62+dy),light,10)
    rbox((-26,-103+dy,20,-73+dy),"#212842",8)
    for eye in (-20,7):
        rbox((eye,-97+dy,eye+8,-88+dy if not blink else -94+dy),"#f2f6ff",3)
    rbox((-8,-86+dy,3,-82+dy + 3*talking),"#d5e9f6",3)
    draw.line(box(-4,-113+dy,0,-125+dy), fill=shade, width=max(1,int(3*scale)))
    draw.ellipse(box(-4,-131+dy,5,-122+dy), fill="#f7dd90")


def _gear(draw, x, y, r, count, angle, color, shadow):
    facets=[]
    for j in range(count*4):
        a=angle+2*pi*j/(count*4)
        rr=r*(1 if j%4 in (1,2) else .875)
        facets.append((x+rr*cos(a),y+rr*sin(a),a))
    sx=r*.06
    sy=r*.11
    draw.ellipse((x-r*.96,y-r*.78,x+r*1.05,y+r*1.03),fill="#111b31")
    draw.polygon([(a+sx,b+sy) for a,b,_ in facets],fill=shadow)
    draw.polygon([(a,b) for a,b,_ in facets],fill=color)
    rim=[(x+(a-x)*.93,y+(b-y)*.93) for a,b,_ in facets]
    def tint(c,m):
        return tuple(min(255,max(0,round(int(c[i:i+2],16)*m))) for i in (1,3,5))
    for j,(a,b,t) in enumerate(facets):
        k=(j+1)%len(facets)
        c,d,_=facets[k]
        draw.polygon([(a,b),(c,d),rim[k],rim[j]],fill=tint(color,.96+.28*sin(t+1.3)))
    for j in range(5):
        q=angle+j*2*pi/5
        xx=x+r*.61*cos(q)
        yy=y+r*.61*sin(q)
        h=r*.086
        draw.ellipse((xx-h,yy-h,xx+h,yy+h),fill=shadow)
        draw.arc((xx-h,yy-h,xx+h,yy+h),0,180,fill=tint(color,1.23),width=max(1,int(r*.012)))
    for scale,z in ((.42,shadow),(.38,tint(color,.64)),(.33,"#263553")):
        d=r*scale
        draw.ellipse((x-d,y-d,x+d,y+d),fill=z)
    a=angle+pi/2
    q=r*.045
    cx=x+r*.79*cos(a); cy=y+r*.79*sin(a)
    draw.ellipse((cx-q,cy-q,cx+q,cy+q),fill="#fff8dc")


def draw_frame(episode, shot, plan, local_frame, width, height):
    from .stickman import STYLES as STICKMAN_STYLES, render as render_stickman
    if episode["environment"] in STICKMAN_STYLES:
        return render_stickman(episode, shot, plan, local_frame, width, height)
    if episode["environment"] == "demo-rooftop" and shot.get("prop") in {None, "demo-star"}:
        from .rooftop import draw
        return draw(episode,shot,plan,local_frame,width,height)
    im = background(width,height,episode["environment"]).copy()
    d = ImageDraw.Draw(im)
    u = min(width / 360, height / 540)
    sec = local_frame / 24
    floor = height * .744
    center = width / 2
    globally = plan["start"] + local_frame
    active = next((ln for ln in plan["lines"] if ln["start"] <= globally < ln["end"]), None)
    detail = shot.get("camera") == "detail"
    prop = shot.get("prop")
    if prop == "demo-gears":
        base = min(width*.14,height*.105) * (1.15 if detail else .95)
        phase = globally/24 * pi * .60
        # Pitch radii 12:24, angular speeds 2:1 in opposite directions.
        _gear(d, center-base*1.8, height*.59, base, 12, phase*2, "#6ee7c7", "#168d81")
        _gear(d, center+base*.98, height*.59, base*2, 24, pi-phase, "#ff9b69", "#bb544a")
        for label, x in (("12",center-base*1.8),("24",center+base*.98)):
            d.text((x,height*.59),label,font=font(int(17*u),True),fill="#ffffff",anchor="mm")
        d.text((center, height*.32),"OPPOSITE TURNS",font=font(int(17*u),True),fill="#edf2ff",anchor="mm")
        d.text((center, height*.36),"2 turns : 1 turn",font=font(int(13*u)),fill="#bcccf0",anchor="mm")
    else:
        visible = [c for c in episode.get("cast",[]) if c.get("character") in PALETTES][:2]
        for index, cast in enumerate(visible):
            x = center if len(visible) == 1 else width * (.24 + .52*index)
            scale = u * (.91 if detail else 1.13)
            talking = int(bool(active and active["speaker"] == cast["id"] and int(sec*12)%3 != 2))
            _robot(d,x,floor,scale,cast["character"],sin(sec*3.3),talking,
                   int(sec*24+index*17)%71 in (0,1,2),.55*(1+sin(sec*5))/2 if shot["action"]=="wave" else 0)
        if prop:
            action = shot["action"]
            impact = (plan.get("impactFrame") or plan["start"]+12) - plan["start"]
            t = local_frame / max(1,impact)
            center_y = floor - u*43
            if action == "drop":
                center_y -= u * max(0,1-t*t) * (128 if detail else 84)
            size = (30 if detail else 24) * (1 + 1.7*min(1,sec/1.1) if action == "grow" else 1)*u
            for ratio,shade in ((1.55,"#445358"),(1.25,"#6d685a")):
                d.ellipse((center-size*ratio, center_y-size*ratio, center+size*ratio, center_y+size*ratio), fill=shade)
            if prop == "demo-star":
                d.polygon(_star(center,center_y,size,angle=sec*.8),fill="#ffcf76",outline="#fff1b1")
                d.polygon(_star(center,center_y,size*.63,angle=sec*.8),fill="#ffe8a6")
            elif prop == "demo-token":
                d.ellipse((center-size,center_y-size,center+size,center_y+size), fill="#ffd37f", outline="#fff3be", width=max(1,int(3*u)))
            elif prop == "demo-table":
                d.rounded_rectangle((center-size, center_y, center+size, center_y+size/2), radius=max(1,int(3*u)),fill="#c6a582")
            if abs(local_frame-impact) < 7 and action == "drop":
                for n in range(8):
                    r=size+abs(local_frame-impact)*3*u
                    x=center+r*cos(n*pi/4); y=center_y+r*sin(n*pi/4)
                    d.ellipse((x-u*2,y-u*2,x+u*2,y+u*2),fill="#fff7d8")
    d.text((width*.06,height*.06),"SHORTS STUDIO / OFFLINE",font=font(max(10,int(10*u)),True),fill="#b9cae6")
    d.text((width*.06,height*.09),episode["title"][:30],font=font(max(13,int(18*u)),True),fill="#f1f5fd")
    return im
