"""Local-only art direction. Only the event title and brief go to loopback."""
import http.client
import json
import math
import re
from functools import lru_cache
from threading import Lock
from PIL import Image, ImageDraw
from app import certificate_layout as designer

_lock=Lock()
OPTIONS={
    "motif":["wave","star","rect","ellipse","line"],
    "name_font":["Script","Classic bold","Modern bold"],
    "body_font":["Classic","Modern"],
    "align":["center","left"],
    "scale":["grand","balanced","compact"],
}
KEYS=[*OPTIONS,"paper","accent"]
SCHEMA={"type":"object","properties":{
    k:{"type":"string","enum":OPTIONS[k]} if k in OPTIONS else
    {"type":"string","pattern":"^#[A-Fa-f0-9]{6}$"} for k in KEYS},
    "required":KEYS,"additionalProperties":False}


@lru_cache(maxsize=48)
def direction(event):
    prompt=("Art direct award: "+event+
        '. JSON motif, name_font, body_font, align, scale, paper and accent hex colors. '
        'Music: wave and Script. Tech: line and Modern bold. Respect requested colors.')
    body=json.dumps(dict(model="qwen3.5:0.8b",prompt=prompt,stream=False,think=False,
        format=SCHEMA,keep_alive="2m",options=dict(num_thread=2,num_ctx=1536,num_predict=100,temperature=.45)))
    conn=http.client.HTTPConnection("127.0.0.1",11434,timeout=45)
    try:
        conn.request("POST","/api/generate",body,{"Content-Type":"application/json"})
        response=conn.getresponse()
        if response.status!=200:
            raise ValueError("Local model unavailable")
        data=json.loads(json.loads(response.read())["response"])
        if any(data[k] not in v for k,v in OPTIONS.items()):
            raise ValueError("Invalid style")
        color(data["paper"])
        color(data["accent"])
        return data
    finally:
        conn.close()


def light(hexcode):
    return .05+sum(w*(int(hexcode[i:i+2],16)/255)**2.2 for i,w in zip((1,3,5),(.213,.715,.072)))


def recommend(event,image=None):
    from app import certificate_templates as stationery
    try:
        with _lock:
            spec=dict(direction(event))
        source="Local AI · Qwen"
    except (OSError,http.client.HTTPException,KeyError,ValueError,TypeError):
        spec={}
        source="Offline rules · local model unavailable"
    key,_=stationery.pick(event)
    ink,paper,trim,face,body=stationery.STYLES[key]
    paper=spec.get("paper",paper)
    trim=spec.get("accent",trim)
    brief=event.partition("|")[2].lower()
    palette={"navy":"#102343","indigo":"#241c47","black":"#11131a","white":"#ffffff",
             "ivory":"#fffaf0","burgundy":"#481a2a","emerald":"#094936","gold":"#d4af37",
             "silver":"#d8dce6","copper":"#d69868","champagne":"#ebcf98","teal":"#097570"}
    colors=[palette.get(c,c) for c in re.findall(r"#[a-f0-9]{6}|\b(?:"+"|".join(palette)+r")\b",brief)]
    if len(colors)>1:
        paper,trim=colors[:2]
    elif colors:
        if any(word in brief for word in ("ink","accent","lettering")):
            trim=colors[0]
        else:
            paper=colors[0]
    if image:
        import io
        with Image.open(io.BytesIO(image)) as im:
            sample=im.convert("RGB").resize((32,32))
            paper="#%02x%02x%02x"%max(sample.getcolors(1024))[1]
    dark=light(paper)<.22
    ink="#fff8e9" if dark else "#182238"
    if max(light(trim),light(paper))/min(light(trim),light(paper))<4:
        trim="#efc88b" if dark else "#723b29"
        if max(light(trim),light(paper))/min(light(trim),light(paper))<4:
            trim=ink
    face=spec.get("name_font",face)
    if "script" in brief and "no script" not in brief:
        face="Script"
    body=spec.get("body_font",body)
    motif=spec.get("motif","wave" if key=="Aria" else "rect")
    align=spec.get("align","center")
    size={"grand":69,"balanced":57,"compact":47}[spec.get("scale","balanced")]
    if re.search(r"\b(no|without|avoid) (script|cursive)",brief):
        face="Classic bold"
    if re.search(r"\b(sans[- ]serif|modern bold)",brief):
        face="Modern bold"
    if re.search(r"\b(center|centre)",brief):
        align="center"
    elif re.search(r"\b(left|right)[ -]align",brief):
        align="right" if "right" in brief else "left"
    if re.search(r"\b(no|without|avoid) (a )?(border|frame|decoration)",brief):
        motif="none"
    if "no waves" in brief and motif=="wave":
        motif="none"
    height=63 if face!="Script" else 78
    art=[["line",trim,1,[[135,365],[865,365]]]]
    if motif=="none":
        art=[]
    elif motif=="rect":
        art += [["rect",trim,sw,[[i,i],[1000-i,707-i]]] for i,sw in [(13,3),(20,.7)]]
    elif motif=="wave":
        for x in (0,765):
            for y in (0,672):
                art.append(["wave",trim,.55,[[x,y],[x+235,y+35]]])
    else:
        for x in (14,908):
            for y in (14,615):
                art.append([motif,trim,1,[[x,y],[x+78,y+78]]])
        art.append(["rect",trim,1,[[10,10],[990,697]]])
    left=135 if align=="left" else 110
    def row(role,y,h,font,px,c=ink):
        return [role,left,y,1000-2*left,h,font,px,c,align]
    types=[row("issuer",40,32,"Modern bold",21,trim),
           row("heading",87,76,"Modern bold" if face=="Modern bold" else "Classic",74),
           row("award",170,32,"Modern",21,trim),
           row("intro",222,29,body,18),
           row("name",268,height,face,size,trim),
           row("body",378,31,body,19),
           row("event",414,49,body+" bold",33,trim),
           row("details",469,37,body,18)]
    return dict(name=spec.get("title") or key,source=source,paper=paper,art=art,types=types,
        reason=f"{face} at {size} for the recipient, {body} for details. {align.title()} alignment with {motif} artwork and {trim} accents.")


def color(c):
    if not isinstance(c,str) or not re.fullmatch("#[a-fA-F0-9]{6}",c):
        raise ValueError("Invalid colour")
    return c


def number(v,a,b):
    if type(v) not in (float,int) or not math.isfinite(v):
        raise ValueError("Invalid dimension")
    return min(b,max(a,v))


def build(plan,width):
    from app import certificate_templates as stationery
    scale=width/1000
    im=Image.new("RGB",(width,round(width*2480/3508)),color(plan["paper"]))
    d=ImageDraw.Draw(im)
    for shape,ink,stroke,coords in plan["art"][:24]:
        ink=color(ink)
        sw=max(1,round(number(stroke,.4,8)*scale))
        pts=[(number(x,0,1000)*scale,number(y,0,707)*scale) for x,y in coords[:32]]
        if len(pts)<2:
            continue
        (x,y),(u,v)=pts[:2]
        a,b=sorted((x,u))
        c,e=sorted((y,v))
        if shape=="line":
            d.line(pts,ink,sw,joint="curve")
        elif shape=="polygon":
            d.polygon(pts,ink)
        elif shape in ("rect","ellipse"):
            (d.rectangle if shape=="rect" else d.ellipse)((a,c,b,e),outline=ink,width=sw)
        elif shape=="wave":
            for j in range(15):
                d.line([(a+(b-a)*i/240,c+(e-c)*(.5+.46*math.sin(i*.033+j*.17)))
                        for i in range(241)],ink,sw)
        elif shape=="star":
            for j in range(12):
                ring=[]
                for i in range(361):
                    t=math.pi*i/180
                    r=.74+.23*math.sin(12*t+j*.51)
                    ring.append(((a+b+(b-a)*r*math.cos(t))/2,(c+e+(e-c)*r*math.sin(t))/2))
                d.line(ring,ink,sw)
    layers=stationery.layout("Regent")
    roles={l.get("role"):l for l in layers}
    rows={r[0]:r[1:] for r in plan["types"]}
    prev=20
    for i,key in enumerate(("issuer","heading","award","intro","name","body","event","details")):
        x,y,w,h,font,size,ink,align=rows[key]
        w=number(w,350,960)
        y=number(y,prev,508-24*(8-i))
        h=number(h,20,508-y-24*(7-i))
        prev=y+h+4
        roles[key].update(x=number(x,10,990-w)/1000,y=y/707,w=w/1000,h=h/707,
            font=font if font in designer.FACES else "Classic",size=number(size,15,90),
            color=color(ink),align=align if align in ("left","center","right") else "center")
    roles["heading"].update(text="Certificate")
    roles["intro"].update(text="Presented to")
    roles["body"].update(text="For participation in",winner="For earning {position} place in")
    for l in layers:
        if l.get("role") in ("caption","id"):
            l["color"]=roles["details"]["color"]
    for x in (270,730):
        d.line(((x-95)*scale,592*scale,(x+95)*scale,592*scale),roles["issuer"]["color"],max(1,round(scale)))
    designer.validate(layers)
    return im,layers
