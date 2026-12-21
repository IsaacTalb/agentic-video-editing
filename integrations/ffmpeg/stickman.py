"""Original bounded 2D stick-figure animation, using data-only Studio recipes."""
from functools import lru_cache
from math import cos, pi, sin

from PIL import Image, ImageDraw

from .illustrate import font

STYLES = {
    "stickman-whiteboard": {
        "label": "WHITEBOARD", "paper": "#f6f2e4", "grid": "#e5dec9", "ink": "#212c39",
        "edge": "#cbc1a6", "accents": ("#005c83", "#a13723"), "muted": "#a3987c", "glow": None,
    },
    "stickman-neon": {
        "label": "NEON", "paper": "#12112c", "grid": "#24234a", "ink": "#eff1ff",
        "edge": "#515280", "accents": ("#5ef3db", "#ff98dd"), "muted": "#8582bd", "glow": "#343058",
    },
}
ACTIONS = frozenset(("idle", "wave", "point", "jump"))
CUE_ANCHORS = {"pop": {"wave": 8, "point": 9}, "land": {"jump": 24}}


@lru_cache(maxsize=12)
def board(width, height, preset):
    p = STYLES[preset]
    image = Image.new("RGB", (width, height), p["paper"])
    d = ImageDraw.Draw(image)
    step = max(15, int(min(width, height) * .061))
    stroke = max(1, int(step / 24))
    for x in range(step // 2, width, step):
        d.line((x, 0, x, height), fill=p["grid"], width=stroke)
    for y in range(step // 2, height, step):
        d.line((0, y, width, y), fill=p["grid"], width=stroke)
    d.rounded_rectangle((width * .075, height * .065, width * .925, height * .94),
                        radius=step, outline=p["edge"], width=stroke * 2)
    d.line((width * .12, height * .75, width * .88, height * .75), fill=p["edge"], width=stroke * 2)
    return image


def figure(d, px, floor, scale, p, color, action, frame, speaker):
    t = frame / 24
    active_jump = action == "jump" and 2 <= frame <= 24
    lift = 37 * sin(pi * (frame-2) / 22) if active_jump else 0
    bob = 1.5 * sin(2 * pi * t) if not active_jump else 0
    shadow = 17 - .19 * lift

    def xy(x, y):
        return px + x * scale, floor + (y - lift + bob) * scale

    def stroke(points, fill, weight=4):
        spots = [xy(*point) for point in points]
        radius = weight * scale / 2
        if p["glow"]:
            d.line(spots, fill=p["glow"], width=max(1, int(weight * scale * 2.4)), joint="curve")
        d.line(spots, fill=fill, width=max(1, int(weight * scale)), joint="curve")
        for x, y in spots:
            d.ellipse((x-radius, y-radius, x+radius, y+radius), fill=fill)

    d.ellipse((px-shadow*scale, floor+2*scale, px+shadow*scale, floor+6*scale), fill=p["edge"])
    bounce = 6 * lift / 37
    stroke([(0, -57), (0, -26)], p["ink"])
    stroke([(0, -26), (-7-bounce, -13-bounce), (-15-bounce, 0)], p["ink"])
    stroke([(0, -26), (7+bounce, -13-bounce), (15+bounce, 0)], p["ink"])
    stroke([(0, -51), (-14, -44-lift*.22), (-23, -31-lift*.22)], color)
    if action == "wave":
        a = sin(2 * pi * t * 2) * 7
        hand = (19 + a, -77 + 2 * cos(2 * pi * t * 2))
        stroke([(0,-51), (19,-55), hand], color)
        stroke([(hand[0]+7, hand[1]+1), (hand[0]+12, hand[1]-5)], p["muted"], 1.5)
    elif action == "point":
        extension = 10 * min(1, frame / 9)
        stroke([(0,-51), (15,-47), (22+extension,-46)], color)
        stroke([(29+extension,-46), (34+extension,-46)], p["muted"], 1.4)
    else:
        stroke([(0,-51), (14,-44-lift*.25), (23,-31-lift*.55)], color)
    d.ellipse((*xy(-13, -85), *xy(13, -59)), fill=p["paper"], outline=p["ink"], width=max(1, int(3.7*scale)))
    for eye in (-5,5):
        d.ellipse((*xy(eye-1.3,-76.3),*xy(eye+1.3,-73.7)),fill=color)
    if speaker and frame % 6 < 4:
        d.ellipse((*xy(-3,-70), *xy(4,-65)), fill=p["ink"])
    else:
        d.arc((*xy(-4,-72),*xy(4,-65)), 15, 165, fill=p["ink"], width=max(1,int(1.5*scale)))


def render(episode, shot, plan, local_frame, width, height):
    preset = episode["environment"]
    p = STYLES[preset]
    image = board(width, height, preset).copy()
    d = ImageDraw.Draw(image)
    u = min(width / 360, height / 430)
    d.text((width*.12, height*.11), "STICKMAN / " + p["label"], fill=p["accents"][0],
           font=font(max(11, int(12*u)), True))
    # Keep discretionary script strings out of layout, and clamp the fixed title to the safe area.
    title = episode["title"].replace("\n", " ").replace("\r", " ")[:30]
    f = font(max(12, int(20*u)), True)
    while title and d.textlength(title, font=f) > width*.76:
        title = title[:-1]
    d.text((width*.12, height*.16), title, fill=p["ink"], font=f)
    d.text((width*.5, height*.33), shot["action"].upper(), anchor="mm", fill=p["muted"],
           font=font(max(13, int(23*u)), True))
    cast = [c for c in episode["cast"] if c["character"] == "stickman"]
    t = plan["start"] + local_frame
    active = next((line["speaker"] for line in plan["lines"] if line["start"] <= t < line["end"]), None)
    visible_ids = {member["id"] for member in cast}
    lead = next((line["speaker"] for line in plan["lines"] if line["speaker"] in visible_ids), cast[0]["id"])
    scale = u * (1.67 if shot["camera"] == "detail" else 1.38)
    for idx, member in enumerate(cast):
        x = width * (.50 if len(cast) == 1 else .30 + .40*idx)
        figure(d, x, height*.73, scale, p, p["accents"][idx],
               shot["action"] if member["id"] == lead else "idle",
               local_frame, active == member["id"])
    d.text((width*.5, height*.875), "OFFLINE DIRECTOR", anchor="mm", fill=p["muted"],
           font=font(max(8, int(10*u)), True))
    return image
