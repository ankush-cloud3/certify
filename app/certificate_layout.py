"""Local blueprint analysis and layered certificate composition."""
import base64
import io
import re
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import qrcode

from app import certificate_renderer as cg

FACES = {"Classic": "CrimsonText-Regular.ttf", "Classic bold": "CrimsonText-Bold.ttf",
         "Script": "GreatVibes-Regular.ttf", "Modern": "Lato-Regular.ttf",
         "Modern bold": "Lato-Bold.ttf", "Mono": cg.ID_FONT}


def scan(base):
    # Preserve thin strokes by max pooling gradients into a 100 x 100 occupancy grid.
    rgb = np.asarray(base.convert("RGB").resize((800, 800)), dtype=np.int16)
    edge = np.maximum(abs(np.diff(rgb, axis=0, prepend=rgb[:1])),
                      abs(np.diff(rgb, axis=1, prepend=rgb[:, :1]))).max(axis=2)
    busy = (edge.reshape(100, 8, 100, 8).max(axis=(1, 3)) > 21).astype(int)
    return rgb, busy


def ink(rgb, rect):
    x, y, w, h = [round(n * 800) for n in rect]
    bg = np.median(rgb[y:y+h, x:x+w], axis=(0, 1))
    lum = np.array([.213, .715, .072])
    def light(c):
        return ((c / 255) ** 2.2) @ lum + .05
    palette = rgb[::5, ::5].reshape(-1, 3)
    ratio = light(palette) / light(bg)
    colors = palette[(ratio > 4.7) | (ratio < 1/4.7)]
    if len(colors):
        bins, counts = np.unique(colors // 16, axis=0, return_counts=True)
        return "#%02x%02x%02x" % tuple(bins[counts.argmax()] * 16 + 7)
    return "#ffffff" if light(bg) < .23 else "#10141b"


def suggest(base):
    rgb, grid = scan(base)
    def place(sizes, target):
        integral = np.pad(grid.cumsum(0).cumsum(1), 1)
        best = None
        for w, h in sizes:
            counts = integral[h:, w:] - integral[:-h, w:] - integral[h:, :-w] + integral[:-h, :-w]
            y, x = np.indices(counts.shape)
            score = (counts > 0)*10000 + counts*12 + (abs(x+w/2-target[0]) +
                    abs(y+h/2-target[1])) - w*.36 - h*.36
            score[:2] = score[-2:] = score[:, :2] = score[:, -2:] = 1e8
            j, i = np.unravel_index(score.argmin(), score.shape)
            candidate = (score[j, i], int(i), int(j), w, h)
            if best is None or candidate < best:
                best = candidate
        _, x, y, w, h = best
        grid[y-1:y+h+1, x-1:x+w+1] += 100
        return [x/100, y/100, w/100, h/100]

    def layer(kind, rect, **kw):
        return dict(kind=kind, x=rect[0], y=rect[1], w=rect[2], h=rect[3],
                    color=ink(rgb, rect), align="center", angle=0, spacing=1.2, **kw)
    # A continuous central rule usually separates the name from the citation.
    edges = abs(np.diff(rgb[:,100:700],axis=0)).max(axis=2)
    rules = np.where((edges>14).mean(axis=1)>.7)[0]
    anchor = None
    for line in sorted({int(i//8) for i in rules if 320<i<515},key=lambda i:abs(i-51)):
        top = line-1
        while top>line-15 and not grid[top-1,21:79].any():
            top -= 1
        start = line+2
        end = start
        while end<min(78,start+19) and not grid[end,19:81].any():
            end += 1
        rule = int(rules[rules//8==line].min())
        above = np.where(edges[max(0,rule-115):rule-4,70:530].max(axis=1)>21)[0]
        first = rule-115+(int(above[-1])+5 if len(above) else 0)
        if rule-first>=20 and end-start>=9:
            anchor = ([.21,first/800,.58,(rule-first-4)/800],
                      [.19,start/100,.62,(end-start)/100])
            grid[top:end,18:82] += 100
            break
    if not anchor:
        x, y, w, h = place([(a,b) for a in (78,68,58,48,38) for b in (31,25,19,14)], (50,52))
        anchor = ([x,y,w,h*.39],[x,y+h*.46,w,h*.54])
    name = layer("text",anchor[0],role="name",text="{name}",winner="",font="Classic bold",size=51)
    body = layer("text",anchor[1],role="body",font="Classic",size=21,
                 text="In recognition of participation in {event},\norganised by {club} on {date}.",
                 winner="For securing {position} place in {event},\norganised by {club} on {date}.")
    ident = layer("id", place([(19,4)], (85,8)), font="Mono", size=11)
    ratio = base.width/base.height
    width = min(18, max(9, round(10/ratio)))
    qr = layer("qr", place([(width,min(28,round(width*ratio)))], (85,87)))
    return [name, body, ident, qr]


@lru_cache(maxsize=8)
def asset(data):
    if not isinstance(data,str) or not data.startswith("data:image/png;base64,") or len(data)>2000000:
        raise ValueError("Use a smaller PNG image.")
    with Image.open(io.BytesIO(base64.b64decode(data.split(",",1)[1], validate=True))) as im:
        if im.format != "PNG" or max(im.size)>1600:
            raise ValueError("Invalid image dimensions.")
        return im.convert("RGBA")


def validate(layers, strict=True):
    if not isinstance(layers,list) or not 1 <= len(layers) <= 24:
        raise ValueError("Use between 1 and 24 layers.")
    def number(key, lo, hi):
        v = item.get(key)
        if type(v) not in (int,float) or not lo <= v <= hi:
            raise ValueError("Invalid layer setting: " + key)
        return v
    for item in layers:
        if not isinstance(item,dict) or item.get("kind") not in ("text","id","qr","image"):
            raise ValueError("Unknown layer.")
        for pos, dim in (("x","w"),("y","h")):
            if number(pos,0,1)+number(dim,.02,1)>1.00001:
                raise ValueError("Move all boxes inside the certificate.")
        angle = number("angle",-180,180)
        if item["kind"]=="image":
            asset(item.get("src"))
        elif item["kind"]=="qr":
            if angle:
                raise ValueError("Keep the QR upright.")
        else:
            number("size",6,120)
            number("spacing",1,2)
            if item.get("effect","Plain") not in ("Plain","Shadow","Outline","Uppercase"):
                raise ValueError("Unknown text effect.")
            if item.get("font") not in FACES or item.get("align") not in ("left","center","right") or not re.fullmatch("#[0-9a-fA-F]{6}",item.get("color","")):
                raise ValueError("Invalid text style.")
            for k in ("text","winner"):
                if not isinstance(item.get(k,""),str) or len(item.get(k,""))>600 or "\x00" in item.get(k,""):
                    raise ValueError("Limit each text to 600 characters.")
    if sum(i["kind"]=="id" for i in layers)!=1 or sum(i["kind"]=="qr" for i in layers)>1:
        raise ValueError("Keep one ID and at most one QR.")
    for winner in (False,True):
        if strict and not any("{name}" in copy_for(i,winner) for i in layers if i["kind"]=="text"):
            raise ValueError("Include {name} for both participants and winners.")


def copy_for(item,winner):
    return (winner and item.get("winner")) or item.get("text","")


def fit(item, text, w, h, scale):
    def measure(px):
        font = cg._font(FACES[item["font"]],px)
        lines = []
        for paragraph in text.split("\n"):
            line = ""
            for word in paragraph.split():
                candidate = (line+" "+word).strip()
                if line and font.getlength(candidate)>w:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            lines.append(line)
        boxes = [font.getbbox(line, anchor="ls") for line in lines]
        step = max(px*item["spacing"],max(b[3]-b[1] for b in boxes)*1.08)
        top = min(i*step+b[1] for i,b in enumerate(boxes))
        bottom = max(i*step+b[3] for i,b in enumerate(boxes))
        if bottom-top<=h and all(b[2]-b[0]<=w for b in boxes):
            return font,lines,boxes,step,(h-bottom-top)/2
    lo, hi = 6, max(6,round(item["size"]*scale))
    result = measure(hi)
    if result:
        return result
    while lo<=hi:
        mid = (lo+hi)//2
        trial = measure(mid)
        if trial:
            lo,result = mid+1,trial
        else:
            hi = mid-1
    return result


def substitute(item,values):
    template = copy_for(item,values["winner"])
    text = re.sub(r"\{(name|usn|event|club|date|position)\}",lambda m: str(values[m[1]]),template)
    return text.upper() if item.get("effect")=="Uppercase" else text


def preflight(settings,rows,size):
    """Measure all distinct text strings without rasterising a page per attendee."""
    W,H = size
    scale = max(size)/1000
    small = set()
    for n,item in enumerate(settings["layers"],1):
        if item["kind"]!="text":
            continue
        seen = {}
        for row in rows:
            values = dict(cg._values(settings,row),winner=row["kind"]=="winner")
            text = substitute(item,values)
            if not text.strip():
                continue
            if text not in seen:
                layout = fit(item,text,round(W*item["w"]),round(H*item["h"]),scale)
                if not layout:
                    raise ValueError(f"Layer {n} cannot fit {row['name']}. Enlarge the box before generating.")
                seen[text] = layout[0].size/scale
            if seen[text]<13:
                small.add(row["usn"])
    return len(small)


def compose(base,settings,row,cid,url):
    out = base.convert("RGB")
    W,H = out.size
    scale = max(W,H)/1000
    values = dict(cg._values(settings,row),winner=row["kind"]=="winner")
    warnings, occupied, fixes = [], [], {}
    if "_scan" not in settings:
        settings["_scan"] = scan(base)
    rgb,grid = settings["_scan"]
    for n,item in enumerate(settings["layers"],1):
        kind = item["kind"]
        x,y,w,h = [round(item[k]*s) for k,s in zip("xywh",(W,H,W,H))]
        label = f"Layer {n} ({item.get('role') or kind})"
        if kind=="image":
            tile = ImageOps.contain(asset(item["src"]),(w,h),Image.Resampling.LANCZOS)
        elif kind=="qr":
            qr = qrcode.QRCode(box_size=1,border=4)
            qr.add_data(url)
            code = qr.make_image().convert("RGBA")
            side = min(w,h)//code.width*code.width
            if min(w,h)*3508/max(W,H) < code.width*3:
                warnings.append(label+" needs a larger box for scanning.")
            side = side or min(w,h)
            tile = code.resize((side,side),Image.Resampling.NEAREST)
        else:
            text = cid if kind=="id" else substitute(item,values)
            if not text.strip():
                continue
            layout = fit(item,text,w,h,scale)
            if not layout:
                raise ValueError(label+" cannot fit. Enlarge its box or shorten the text.")
            font,lines,boxes,step,start = layout
            if font.size/scale < (9 if kind=="id" else 13):
                warnings.append(label+" is small. Increase its size or box.")
            tile = Image.new("RGBA",(w,h))
            draw = ImageDraw.Draw(tile)
            for j,(line,b) in enumerate(zip(lines,boxes)):
                left = (w-b[2]+b[0])*{"left":0,"center":.5,"right":1}[item["align"]]-b[0]
                point = round(left),round(start+j*step)
                effect = item.get("effect")
                offset = max(1,round(font.size*.025))
                if effect=="Shadow":
                    draw.text((point[0]+offset,point[1]+offset),line,font=font,anchor="ls",fill=(0,0,0,90))
                draw.text(point,line,font=font,anchor="ls",fill=item["color"],
                          stroke_width=offset if effect=="Outline" else 0,stroke_fill="white")
        if item["angle"]:
            tile = tile.rotate(-item["angle"],expand=True,resample=Image.Resampling.BICUBIC)
        left,top = x+(w-tile.width)//2,y+(h-tile.height)//2
        bounds = tile.getbbox()
        if not bounds:
            continue
        rect = tuple(a+b for a,b in zip(bounds,(left,top,left,top)))
        a,b,c,d = rect
        if a<0 or b<0 or c>W or d>H:
            warnings.append(label+" extends past the page.")
        if any(cg._rect_hit(rect,r) for r in occupied):
            warnings.append(label+" overlaps another element.")
        occupied.append(rect)
        if grid[max(0,b*100//H):max(0,-(-d*100//H)),max(0,a*100//W):max(0,-(-c*100//W))].any():
            warnings.append(label+" may cover blueprint details.")
        if kind in ("text","id"):
            bg = rgb[max(0,b*800//H):max(0,d*800//H),max(0,a*800//W):max(0,c*800//W)]
            if bg.size:
                fg = np.array(list(bytes.fromhex(item["color"][1:])))
                light = (np.array([fg,np.median(bg,axis=(0,1))])/255)**2.2 @ [.213,.715,.072] + .05
                if light.max()/light.min()<3:
                    fixes[str(n-1)] = "#fffaf0" if light[1]<.22 else "#182638"
                    warnings.append(label+" has low contrast.")
        out.paste(tile,(left,top),tile)
    return out, {"fixes":fixes,"checks":[dict(label="Layout review",ok=not warnings,
                    detail=" ".join(warnings) or "Text fits and no collisions were detected.")]}
