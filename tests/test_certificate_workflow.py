import datetime
import base64
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

import pymupdf as fitz
from PIL import Image, ImageDraw
from app import routes as app
from app import certificate_renderer as certgen
from app import certificate_layout as designer

SAMPLE_SHEET = Path(__file__).resolve().parents[1] / "static" / "sample-attendees.csv"


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.base = Image.new("RGB", (1754, 1240), "#102942")
        draw = ImageDraw.Draw(self.base)
        draw.rectangle((55,55,1699,1185),outline="#d9ad55",width=5)
        draw.rectangle((700,480,1054,610),fill="#d9ad55")
        self.ev = dict(id=1, name="Innovation Challenge", event_date=datetime.date(2026,5,1),
                       club_code="SC", club_name="Sample Club", status="draft", sheet_file="test.csv",
                       google_refresh_token=None, drive_folder_id=None, base_ready=1, area_x=None,
                       area_y=None,area_w=None,area_h=None,text_winner="",text_participant="",
                       font_key="serif",text_color="#111111",qr_position="under_id")

    def test_obstacles_and_fit(self):
        layers=designer.suggest(self.base)
        designer.validate(layers)
        for l in layers:
            self.assertFalse(certgen._rect_hit((l["x"],l["y"],l["x"]+l["w"],l["y"]+l["h"]),
                                               (.4,.388,.60,.49)))
        self.assertNotEqual(layers[0]["color"],"#10141b")
        short=designer.fit(layers[0],"Test",650,100,2)
        long=designer.fit(layers[0],"An Extremely Long Recipient Name With Several Parts",650,100,2)
        self.assertGreater(short[0].size,long[0].size)
        layers[0]["x"]=-1
        with self.assertRaises(ValueError):
            designer.validate(layers)

    def test_images_effects_and_warnings(self):
        base=Image.new("RGB",(1754,1240),"white")
        layers=designer.suggest(base)
        layers[0].update(color="#eeeeee",effect="Shadow")
        buf=io.BytesIO()
        Image.new("RGBA",(150,80),"red").save(buf,"PNG")
        layers.append(dict(kind="image",x=.45,y=.38,w=.1,h=.1,angle=30,
                           src="data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()))
        designer.validate(layers)
        rows=certgen.parse_sheet(str(SAMPLE_SHEET))["rows"]
        settings=dict(layers=layers,event_name="Workshop",club_name="Club",event_date=self.ev["event_date"])
        img,report=designer.compose(base,settings,rows[0],"DEMSC26xxxxxxxx","https://example.org")
        self.assertEqual(img.getpixel((877,533)),(255,0,0))
        detail=report["checks"][0]["detail"]
        self.assertIn("low contrast",detail)
        self.assertIn("overlaps",detail)
        rows[-1]["name"]="W"*500
        with self.assertRaisesRegex(ValueError,"cannot fit"):
            designer.preflight(settings,rows,base.size)

    def test_gallery_and_name_rule(self):
        from app import certificate_templates as stationery
        im=Image.new("RGB",(1600,1120),"white")
        ImageDraw.Draw(im).line((140,560,1460,560),fill="black",width=3)
        name,body,*_=designer.suggest(im)
        self.assertLess(name["y"]+name["h"],.5)
        self.assertGreater(body["y"],.5)
        for style in stationery.STYLES:
            designer.validate(stationery.layout(style))
            self.assertTrue(stationery.thumbnail(style).startswith(bytes([255,216])))

    def test_gemini(self):
        from app import gemini_design as gem
        import json
        gem._generate.cache_clear()
        self.addCleanup(gem._generate.cache_clear)
        flags={"GEMINI_API_KEY":"fake","GEMINI_FREE_TIER_ONLY":"0"}
        with patch.dict(gem.os.environ,flags,clear=True), patch.object(gem.http.client,"HTTPSConnection") as connect:
            with self.assertRaises(gem.DesignError):
                gem.generate("Event","brief",None)
            connect.assert_not_called()
            gem.os.environ["GEMINI_FREE_TIER_ONLY"]="1"
            reply=connect.return_value.getresponse.return_value
            reply.status=429
            with self.assertRaisesRegex(gem.DesignError,"quota"):
                gem.generate("Event","brief",None)
            reply.status=200
            data=dict(title="Recital",paper="#fffafa",artwork=[],explanation="Simple",limitations="",
                typography={k:dict(font="Script" if k=="name" else "Classic",size=32,
                    align="right",color="#141424",box=[100,30+i*60,800,50]) for i,k in enumerate(gem.ROLES)})
            reply.read.return_value=json.dumps(dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(data))]))]))
            brief="A piano recital. "*40+"Right aligned, no border."
            plan=gem.generate("Event",brief,None)
            self.assertIn(brief,connect.return_value.request.call_args.args[2])
            _,layers=app.ai_review.build(plan,800)
            self.assertEqual(layers[0]["align"],"right")
            self.assertEqual(layers[0]["font"],"Script")
            self.assertEqual(plan["art"],[])
            gem.generate("Event",brief,None)
            self.assertEqual(connect.call_count,2)

    def test_combined(self):
        from app import gemini_design as gem
        with patch.object(gem,"enabled",return_value=True), patch.object(gem,"_pause_until",0), \
             patch.object(gem,"generate") as cloud, patch.object(app.ai_review,"direction",return_value={"name_font":"Script"}):
            sample=app.ai_review.recommend("Music | formal")
            cloud.return_value=dict(sample,paper="#fffafa")
            plan=gem.combined("Music","formal",None)
            self.assertEqual(plan["paper"],"#fffafa")
            self.assertIn("Gemini +",plan["source"])
            cloud.side_effect=gem.DesignError("Network blocked.")
            fallback=gem.combined("Music","formal",None)
            self.assertIn("Network blocked",fallback["reason"])
            gem.combined("Music","formal",None)
            self.assertEqual(cloud.call_count,2)

    def test_offline_design(self):
        with patch.object(app.ai_review,"direction",side_effect=ConnectionError):
            plan=app.ai_review.recommend("Music | navy and gold, script")
            self.assertTrue(plan["source"].startswith("Offline"))
            self.assertEqual(plan["paper"],"#102343")
            self.assertEqual(plan["types"][4][5],"Script")
            designer.validate(app.ai_review.build(plan,900)[1])

    def test_ai_proposal(self):
        roles=["issuer","heading","award","intro","name","body","event","details"]
        design=dict(name="Test composition",reason="Formal",paper="#fffaee",
                    art=[["wave","#abc123",1,[[0,0],[1000,20]]]],
                    types=[[role,110,30+i*58,780,50,"Classic",25,"#142238","left"]
                           for i,role in enumerate(roles)])
        with tempfile.TemporaryDirectory() as tmp, patch.object(app.Config,"UPLOAD_DIR",tmp), \
             patch.object(app.db,"one",return_value=self.ev), patch.object(app.db,"run"), \
             patch.object(app.ai_review,"recommend",return_value=design) as ai, \
             patch.dict(app.app.config,TESTING=True,SECRET_KEY="test"):
            self.ev.update(base_ready=0,sheet_file=None)
            client=app.app.test_client()
            with client.session_transaction() as session:
                session.update(head_id=1,_csrf="test")
            result=client.post("/events/1/recommend",data=dict(csrf_token="test",brief="Music"))
            self.assertEqual(result.status_code,200)
            self.assertIsNone(ai.call_args.args[1])
            self.assertFalse(Path(app.base_png(1)).exists())
            token=result.get_json()["proposal"]
            response=client.post("/events/1/blueprint",data=dict(csrf_token="test",proposal=token))
            self.assertEqual(response.status_code,302)
            self.ev.update(base_ready=1,blueprint_file="generated:custom")
            self.assertEqual(client.get("/events/1/studio").get_json()["auto"][0]["align"],"left")
            ai.assert_called_once()

    def test_workflow(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app.Config,"UPLOAD_DIR",tmp),              patch.object(app.db,"one",return_value=self.ev), patch.object(app.db,"run") as update,              patch.object(app.db,"connect_plain") as connect, patch.object(app.ai_review,"recommend",return_value=None),              patch.dict(app.app.config,TESTING=True,SECRET_KEY="test"):
            folder=Path(app.event_dir(1))
            self.base.save(folder/"base.png")
            (folder/"test.csv").write_bytes(SAMPLE_SHEET.read_bytes())
            client=app.app.test_client()
            with client.session_transaction() as session:
                session.update(head_id=1,_csrf="test")
            self.assertEqual(client.get("/events/1").status_code,200)
            path="/events/1/studio"
            layers=client.get(path).get_json()["layers"]
            def post(save):
                return client.post(path,json=dict(layers=layers,save=save,index=0),headers={"X-CSRF-Token":"test"})
            result=post(False).get_json()
            self.assertIn("image",result,str(result.get("error")))
            self.assertTrue(result["check"]["ok"],result["check"])
            self.assertTrue(post(True).get_json()["saved"])
            self.ev.update(zip(("area_x","area_y","area_w","area_h"),update.call_args.args[1]))
            self.assertEqual(client.get(path).get_json()["layers"],layers)
            self.assertEqual(client.get("/events/1/preview").status_code,200)
            conn=MagicMock()
            connect.return_value=conn
            cursor=conn.cursor.return_value.__enter__.return_value
            cursor.fetchone.return_value=self.ev
            cursor.fetchall.return_value=[]
            cfg=dict(app.app.config,UPLOAD_DIR=tmp,GENERATED_DIR=tmp)
            with patch.dict(app.JOBS,{1:dict(failed=0,done=0)}):
                app.generation_worker(cfg,1)
                self.assertEqual(app.JOBS[1]["status"],"done")
                self.assertEqual(app.JOBS[1]["failed"],0)
            files=list(folder.glob("*.pdf"))
            self.assertEqual(len(files),len(app.sheet_for(self.ev)["rows"]))
            for path in files:
                with fitz.open(path) as doc:
                    self.assertEqual(len(doc),1)
                    self.assertGreater(doc[0].get_pixmap().width,300)


if __name__=="__main__":
    unittest.main()
