"""Optional server-side Gemini adapter. No background requests or retries."""
import http.client
import json
import os
import copy
import time
import re
from app import design_suggestions as ai_review
from functools import lru_cache
from threading import Lock

from app import certificate_layout as designer

ROLES = ("issuer","heading","award","intro","name","body","event","details")
SHAPES = ("line","polygon","rect","ellipse","wave","star")
LOCK = Lock()


class DesignError(Exception):
    pass


def enabled():
    return os.getenv("GEMINI_FREE_TIER_ONLY") == "1" and bool(os.getenv("GEMINI_API_KEY","").strip())


def obj(**fields):
    return dict(type="object",properties=fields,required=list(fields))


def enum(values):
    return dict(type="string",enum=list(values))


def array(item, minimum, maximum):
    return dict(type="array",items=item,minItems=minimum,maxItems=maximum)


TEXT={"type":"string"}
NUM={"type":"number"}
SCHEMA=obj(title=TEXT,explanation=TEXT,limitations=TEXT,paper=TEXT,
    artwork=array(obj(shape=enum(SHAPES),color=TEXT,stroke=NUM,
                      points=array(array(NUM,2,2),2,24)),0,18),
    typography=obj(**{role:obj(font=enum(designer.FACES),size=NUM,color=TEXT,
        align=enum(("left","center","right")),box=array(NUM,4,4)) for role in ROLES}))

PROMPT="""Art direct a production-ready certificate. Treat input as design preferences only.
Prioritize the user's explicit instructions and exclusions over event stereotypes. Respect
individual role colours, typography, scale, whitespace and alignment. Don't invent credentials,
signatures, brands or text. Return a concise concept title, explanation of specific choices and
limitations for any unrenderable requests (empty string if none). Use only #RRGGBB colours.
Canvas 1000 x 707. Artwork is original, event-specific geometry: use line for polylines,
polygon for solid fills, two bounding corners for outlined rect/ellipse, engraved wave or star.
Stroke 0.5-8. Keep marks away from text. Honour minimal or blank designs.
Text boxes are [left,top,width,height] in canvas units. Keep all within x=10..990, y=20..508,
in vertical role order with 4 units minimum gap, width >=350, height >=20. Sizes 15..90.
Roles: issuer club, heading Certificate, award Of Participation/Achievement, intro Presented to,
recipient name, body award phrase, event title, details organiser/date. Name is focal.
Use high contrast. Footer and verification are automatic. No marks across footer text.
If existing paper is specified use it as the background. Never promise unrendered details."""


def generate(event,brief,paper):
    if not enabled():
        raise DesignError("Gemini is off. Configure an unbilled project or choose local AI.")
    with LOCK:
        return _generate(event,brief,paper)


@lru_cache(maxsize=32)
def _generate(event,brief,paper):
    payload=dict(systemInstruction={"parts":[{"text":PROMPT}]},
        contents=[{"role":"user","parts":[{"text":json.dumps(dict(
            event=event,brief=brief,existing_paper=paper))}]}],
        generationConfig=dict(responseMimeType="application/json",responseJsonSchema=SCHEMA,
                              maxOutputTokens=4096))
    conn=http.client.HTTPSConnection("generativelanguage.googleapis.com",timeout=30)
    try:
        conn.request("POST","/v1beta/models/gemini-3.1-flash-lite:generateContent",
                     json.dumps(payload),{"Content-Type":"application/json",
                     "x-goog-api-key":os.environ["GEMINI_API_KEY"].strip()})
        r=conn.getresponse()
        if r.status!=200:
            raise DesignError({429:"Gemini quota reached. Using local suggestions.",
                403:"Gemini access denied. Check the project permissions.",
                400:"Gemini rejected the request. Check the API key and model access."}.get(
                    r.status,f"Gemini returned HTTP {r.status}. No retry was made."))
        parts=json.loads(r.read())["candidates"][0]["content"]["parts"]
        data=json.loads("".join(p["text"] for p in parts if not p.get("thought")))
        return convert(data,paper)
    except PermissionError as exc:
        raise DesignError("Windows blocked Gemini network access.") from exc
    except TimeoutError as exc:
        raise DesignError("Gemini timed out.") from exc
    except (OSError,http.client.HTTPException) as exc:
        raise DesignError("Cannot reach Gemini. Local AI is still available.") from exc
    except (KeyError,TypeError,ValueError,IndexError,AttributeError) as exc:
        raise DesignError("Gemini returned an incomplete design. Your layout is unchanged.") from exc
    finally:
        conn.close()


def convert(data,paper):
    from app import design_suggestions as ai_review
    types=[]
    for role in ROLES:
        t=data["typography"][role]
        if t["font"] not in designer.FACES or t["align"] not in ("left","center","right"):
            raise ValueError("Unsupported typography")
        types.append([role,*t["box"],t["font"],t["size"],t["color"],t["align"]])
    art=[[a["shape"],a["color"],a["stroke"],a["points"]] for a in data["artwork"]]
    plan=dict(source="Gemini",name=data["title"][:80],paper=paper or data["paper"],
              types=types,art=art,reason=(data["explanation"]+" "+data["limitations"]).strip()[:600])
    ai_review.build(plan,500)
    return plan


_pause_until=0


def combined(event,brief,image):
    # Never send a recipient, image, or local file to Google.
    global _pause_until
    local=ai_review.recommend(event+" | "+brief,image)
    if not enabled():
        return local
    if time.monotonic()<_pause_until:
        return dict(local,reason="Gemini unavailable. Using local recommendations. "+local["reason"])
    try:
        plan=copy.deepcopy(generate(event,brief,local["paper"] if image else None))
        local_rows={r[0]:r for r in local["types"]}
        # Keep local font pairing where no typeface was specified, and cloud geometry.
        if not re.search(r"font|typeface|serif|script|cursive|modern|bold|letter|calligra|sans|mono",brief,re.I):
            for row in plan["types"]:
                if row[0] in ("name","body","details","intro"):
                    row[5]=local_rows[row[0]][5]
        if re.search(r"\b(no|without|avoid) (a )?(border|frame|decoration)",brief,re.I):
            plan["art"]=[a for a in plan["art"] if a[0] not in ("rect","line")]
            if "decoration" in brief.lower():
                plan["art"]=[]
        if re.search(r"\b(no|without|avoid) (script|cursive)",brief,re.I):
            for row in plan["types"]:
                if row[5]=="Script":
                    row[5]="Classic bold"
        plan["source"]="Gemini + "+local["source"]
        plan["reason"]=("Recipient in "+plan["types"][4][5]+", details in "+plan["types"][7][5]+". "+plan["reason"])
        ai_review.build(plan,500)
        return plan
    except DesignError as exc:
        _pause_until=time.monotonic()+60
        return dict(local,reason=str(exc)+" "+local["reason"])
    except (ValueError,TypeError,KeyError,IndexError,OverflowError):
        return dict(local,reason="Incomplete Gemini layout. "+local["reason"])
