"""Original print stationery. All variable wording stays editable."""
from PIL import Image, ImageDraw
from functools import lru_cache
from app import certificate_layout as designer
from math import sin, cos, pi
import re

STYLES = {
    "Aria": ("#fff4df","#191528","#edbc86","Script","Modern"),
    "Atlas": ("#132e41","#f6f6ef","#087466","Modern bold","Modern"),
    "Folio": ("#37221b","#fffaf0","#915323","Classic bold","Classic"),
    "Laurel": ("#173f37", "#fcfaf3", "#a58342", "Script", "Classic"),
    "Regent": ("#182b50", "#ffffff", "#bf9347", "Classic bold", "Modern"),
    "Meridian": ("#472438", "#fdf8f5", "#ad745e", "Modern bold", "Modern"),
}


def paper(style):
    ink, bg, trim, *_ = STYLES[style]
    im = Image.new("RGB",(3508,2480),bg)
    d = ImageDraw.Draw(im)
    def pts(coords):
        return [(round(35.08*x),round(24.8*y)) for x,y in coords]
    def line(coords,color=trim,width=4):
        d.line(pts(coords),color,width)
    if style in ("Aria","Atlas","Folio"):
        if style=="Aria":
            # Phase-shifted engraving confined to the margins.
            for side in (0,1):
                for j in range(42):
                    coords=[]
                    for i in range(401):
                        u=i/400
                        v=3+(.8+12*(2*u-1)**4)*(1+sin(u*10+j*.065+side))*.5+j*.055
                        coords.append((100*u,v if not side else 100-v))
                    line(coords,trim if j%7==0 else "#935f63",2)
            line([(18,52),(82,52)],trim,2)
        elif style=="Atlas":
            d.rectangle(pts([(0,0),(22,100)]),fill=ink)
            for k in range(45):
                line([(0,k*2.5),(22,14+1.3*k)],"#366273",3)
                line([(0,100-k*2),(22,94-k*.7)],"#67bcab",2)
            d.ellipse(pts([(5,18),(17,35)]),fill="#9ae2c7")
            line([(28,16),(94,16)],trim,6)
            line([(28,54),(94,54)],trim,3)
        else:
            for k in range(18):
                for y in (5,95):
                    line([(5+i*.09,y+.84*sin(i*.19+k*.35)) for i in range(1001)],trim,2)
            for x in (4,96):
                line([(x,5),(x,95)],trim,5)
                for y in (5,95):
                    for j in range(8):
                        d.ellipse(pts([(x-1.7+j*.16,y-2.4+j*.226),(x+1.7-j*.16,y+2.4-j*.226)]),outline=trim,width=3)
            for k in range(22):
                ring=[]
                for i in range(721):
                    a=i*pi/360
                    r=2.7+.45*cos(14*a+k*.28)+.022*k
                    ring.append((50+r*cos(a),13+r*sin(a)*1.414))
                line(ring,trim,2)
            line([(18,54),(82,54)],trim,2)
        for x in ((39,83) if style=="Atlas" else (26,74)):
            line([(x-10,84),(x+10,84)],trim,3)
        return im
    if style == "Regent":
        for sx,sy in [(1,1),(-1,-1)]:
            for span,color in [(25,trim),(24,bg),(23,ink),(16,"#28446b")]:
                d.polygon(pts([(x if sx==1 else 100-x,y if sy==1 else 100-y)
                               for x,y in [(0,0),(span,0),(0,span*1.42)]]),color)
        d.rounded_rectangle(pts([(4,5),(96,95)]),60,outline=trim,width=8)
    elif style == "Laurel":
        for offset,color,width in [(2,ink,12),(2.6,trim,4),(4,trim,3)]:
            d.rectangle(pts([(offset,offset*1.4),(100-offset,100-offset*1.4)]),outline=color,width=width)
        for x,y,s,t in [(5,7,1,1),(95,7,-1,1),(5,93,1,-1),(95,93,-1,-1)]:
            for k in range(6):
                a,b=x+s*k*.66,y+t*k*.94
                d.arc(pts([(a-1.7,b-2.4),(a+1.7,b+2.4)]),0,360,trim,3)
    else:
        for x,c in [(0,ink),(2.4,trim),(2.8,ink),(3,bg)]:
            d.rectangle(pts([(x,0),(100,100)]),fill=c)
        for i in range(24):
            line([(100-0.8*i,0),(100,32-1.25*i)],trim,3)
            line([(3+0.8*i,100),(3,68+1.25*i)],trim,3)
        line([(7,5),(75,5)])
        line([(25,95),(96,95)])
    line([(19,53),(81,53)])
    for x in (27,73):
        line([(x-10,84),(x+10,84)])
    for x in (43,57):
        line([(x-5,14),(x+5,14)])
    d.polygon(pts([(50,12.9),(50.8,14),(50,15.1),(49.2,14)]),trim)
    return im


def layout(style):
    ink,_,trim,face,body = STYLES[style]
    def text(role,copy,y,h,size,font,w=.72,x=.5,winner=""):
        return dict(kind="text",role=role,text=copy,winner=winner,x=x-w/2,y=y,w=w,h=h,
                    size=size,font=font,color=ink,angle=0,spacing=1.18,align="center")
    layers = [
        text("name","{name}",.384,.131,66,face),
        text("body","In recognition of participation in",.55,.042,20,body,
             winner="In recognition of securing {position} place in"),
        dict(text("id","",.893,.03,11,"Mono",.22),kind="id"),
        dict(kind="qr",x=.465,y=.785,w=.07,h=.099,angle=0),
        text("issuer","{club}",.071,.05,20,"Modern bold"),
        text("heading","CERTIFICATE",.17,.092,67,"Classic"),
        text("award","OF PARTICIPATION",.269,.042,23,"Modern",winner="OF ACHIEVEMENT"),
        text("intro","This certificate is presented to",.331,.042,19,body),
        text("event","{event}",.599,.068,32,"Classic bold",.76),
        text("details","Organised by {club} on {date}",.674,.062,19,body,.78),
        text("caption","Event coordinator",.853,.039,15,"Modern",.24,.27),
        text("caption","Club representative",.853,.039,15,"Modern",.24,.73),
    ]


    if style in ("Aria","Atlas","Folio"):
        name,body,ident,qr,issuer,title,award,intro,event,details,left,right=layers
        title.update(text="Certificate",size=79,h=.11,y=.149)
        award.update(font="Modern bold",size=17,y=.272)
        intro.update(text="Presented to",y=.33,size=17)
        name.update(y=.382,h=.12,size=69)
        body.update(text="For participation in",winner="For earning {position} place in",y=.548)
        event.update(font="Classic bold",size=34,y=.603)
        details.update(y=.686,size=18)
        left.update(x=.14)
        right.update(x=.62)
        if style=="Folio":
            issuer.update(x=.18,w=.64,y=.196,h=.038,size=17)
            title.update(text="Certificate of Participation",winner="Certificate of Achievement",
                         y=.24,h=.081,size=48,w=.84,x=.08)
            layers.remove(award)
            name.update(size=56)
        if style=="Aria":
            for item in (name,award,event,issuer):
                item.update(color=trim)
        if style=="Atlas":
            for item in (issuer,title,award,intro,name,body,event,details):
                item.update(x=.28,w=.66,align="left")
            title.update(font="Modern bold",size=68,y=.185,h=.088)
            award.update(y=.282,color=trim)
            intro.update(y=.355)
            name.update(y=.406,h=.112,color=trim,size=53)
            event.update(font="Modern bold",size=29)
            left.update(x=.27)
            right.update(x=.71)
            qr.update(x=.575)
            ident.update(x=.5)
    return layers


def pick(event):
    for pattern,key,reason in [
        ("sing|song|concert|stage|performance|gala|dark|copper|dance|music|arts|theatre|fest","Aria","Flowing script and copper engraving suit a performance."),
        ("modern|minimal|hack|code|data|tech|robot|software|workshop|engineering","Atlas","A left-aligned grid gives technical titles room to breathe."),
        ("formal|classic|graduat|honour|merit|academic|scholar|research","Folio","Engraved borders and a formal serif suit academic recognition."),
        ("volunteer|service|appreciation|thank","Laurel","Warm ivory and script suit a personal acknowledgement."),
        ("sport|race|league|champion","Meridian","Bold sans lettering puts the winner first.")]:
        if re.search(r"\b(?:"+pattern+")",event,re.I):
            return key,reason
    return "Regent","Navy and gold with a bold serif suit formal presentations."


@lru_cache(maxsize=6)
def thumbnail(style):
    import datetime, io
    im = paper(style)
    im.thumbnail((820,580))
    settings = dict(layers=layout(style),event_name="The Innovation Forum",club_name="Student Society",
                    event_date=datetime.date(2026,3,26))
    row = dict(name="Sample Recipient",kind="participant",usn="")
    out,_ = designer.compose(im,settings,row,"SAMPLE","SAMPLE")
    buf=io.BytesIO()
    out.save(buf,"JPEG",quality=89)
    return buf.getvalue()
