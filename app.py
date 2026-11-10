"""The website. Run it with:  python app.py"""
import csv
import datetime as dt
import io
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import traceback
import zipfile
from collections import defaultdict, deque
from functools import wraps

from flask import (Flask, abort, after_this_request, flash, g, jsonify, redirect,
                   render_template, request, send_file, session, url_for)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash

import ai_review
import certgen
import db
import drive
from config import Config

app = Flask(__name__)
app.config.from_object(Config)
app.teardown_appcontext(db.close_db)
if Config.PUBLIC_URL.startswith("http://"):
    os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")  # allows Google sign-in on localhost

os.makedirs(Config.UPLOAD_DIR, exist_ok=True)
os.makedirs(Config.GENERATED_DIR, exist_ok=True)

JOBS = {}  # event id -> progress of the certificate-making job
_hits = defaultdict(deque)
CERT_ID_RE = re.compile(r"^[A-Za-z0-9]{10,24}$")
QR_CHOICES = {"under_id": "Under the certificate ID", "bottom_left": "Bottom left corner",
              "bottom_right": "Bottom right corner", "off": "Do not add one"}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def too_many(key, limit, window):
    now = time.time()
    q = _hits[key]
    while q and q[0] < now - window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(24)
    return session["_csrf"]


def event_dir(eid):
    path = os.path.join(Config.UPLOAD_DIR, f"event_{eid}")
    os.makedirs(path, exist_ok=True)
    return path


def gen_dir(eid):
    path = os.path.join(Config.GENERATED_DIR, f"event_{eid}")
    os.makedirs(path, exist_ok=True)
    return path


def ext_of(filename):
    return os.path.splitext(filename or "")[1].lower()


def save_image_upload(file_storage, dest, max_side=1200):
    try:
        img = Image.open(file_storage.stream)
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return False
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.split()[3])
        img = bg
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    img.save(dest, "JPEG", quality=88)
    return True


def safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


@app.template_filter("longdate")
def longdate_filter(d):
    return certgen.long_date(d) if d else ""


@app.template_filter("ordinal")
def ordinal_filter(n):
    return certgen.ordinal(n)


@app.template_filter("when")
def when_filter(d):
    return d.strftime("%d %b %Y") if d else ""


app.jinja_env.globals["csrf_token"] = csrf_token


@app.context_processor
def inject_globals():
    return {
        "site_name": Config.SITE_NAME,
        "college_name": Config.COLLEGE_NAME,
        "college_code": Config.COLLEGE_CODE,
        "head": getattr(g, "head", None),
    }


@app.before_request
def guard_and_load():
    if request.endpoint in (None, "static"):
        return
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
        if not secrets.compare_digest(sent, session.get("_csrf", "")):
            abort(400, "Your page was open for too long. Go back, refresh it and try again.")
    g.head = None
    hid = session.get("head_id")
    if hid:
        g.head = db.one(
            "SELECT h.*, c.name AS club_name, c.code AS club_code FROM club_heads h "
            "JOIN clubs c ON c.id = h.club_id WHERE h.id=%s AND h.is_active=1", (hid,))
        if not g.head:
            session.clear()


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not g.head:
            flash("Please sign in first.", "err")
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        return fn(*a, **kw)
    return wrapper


def own_event(eid):
    ev = db.one("SELECT * FROM events WHERE id=%s AND club_head_id=%s", (eid, g.head["id"]))
    if not ev:
        abort(404)
    return ev


def sheet_path(ev):
    return os.path.join(event_dir(ev["id"]), ev["sheet_file"]) if ev["sheet_file"] else None


def base_png(eid):
    return os.path.join(event_dir(eid), "base.png")


def sheet_for(ev):
    return certgen.parse_sheet(sheet_path(ev)) if ev["sheet_file"] else None


def readiness(ev, sheet):
    sheet_ok = bool(sheet and sheet["ok"] and sheet["rows"])
    design_ok = bool(ev["base_ready"])
    area_ok = ev["area_x"] is not None
    return {"sheet": sheet_ok, "design": design_ok, "area": area_ok, "all": sheet_ok and design_ok and area_ok}


def settings_for(ev, head):
    return {
        "font_key": ev["font_key"], "text_color": ev["text_color"], "qr_position": ev["qr_position"],
        "text_participant": ev["text_participant"], "text_winner": ev["text_winner"],
        "area_x": ev["area_x"], "area_y": ev["area_y"], "area_w": ev["area_w"], "area_h": ev["area_h"],
        "event_name": ev["name"], "event_date": ev["event_date"],
        "club_name": head["club_name"], "club_code": head["club_code"],
    }


# --------------------------------------------------------------------------
# Public pages
# --------------------------------------------------------------------------
@app.get("/")
def home():
    return render_template("home.html", example_id=f"{Config.COLLEGE_CODE}PT26h45s9pk7")


@app.get("/check")
def check():
    cid = re.sub(r"[\s\-]", "", request.args.get("id", ""))
    if not cid:
        return redirect(url_for("home") + "#check")
    return redirect(url_for("verify", cert_id=cid[:40]))


@app.get("/v/<cert_id>")
def verify(cert_id):
    @after_this_request
    def no_cache(resp):
        resp.headers["Cache-Control"] = "no-store"
        return resp

    if too_many(("check", request.remote_addr), 40, 60):
        return render_template("verify.html", state="slow", cid=cert_id[:24]), 429
    cid = re.sub(r"[\s\-]", "", cert_id)
    cert = None
    if CERT_ID_RE.match(cid):
        cert = db.one(
            "SELECT c.cert_id, c.student_name, c.usn, c.kind, c.position, c.status, c.created_at, "
            "e.name AS event_name, e.event_date, cl.name AS club_name "
            "FROM certificates c JOIN events e ON e.id=c.event_id "
            "JOIN club_heads h ON h.id=e.club_head_id JOIN clubs cl ON cl.id=h.club_id "
            "WHERE c.cert_id=%s", (cid,))
    if not cert:
        state = "malformed" if not CERT_ID_RE.match(cid) or len(cid) != 15 else "invalid"
    else:
        state = "valid" if cert["status"] == "valid" else "withdrawn"
    return render_template("verify.html", state=state, cert=cert, cid=cid[:24])


# --------------------------------------------------------------------------
# Sign in / out
# --------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if g.head:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        if too_many(("login", request.remote_addr), 10, 600):
            flash("Too many tries. Wait a few minutes and try again.", "err")
            return render_template("login.html"), 429
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db.one("SELECT id, password_hash, is_active FROM club_heads WHERE email=%s", (email,))
        if user and user["is_active"] and check_password_hash(user["password_hash"], password):
            session.clear()
            session["head_id"] = user["id"]
            session.permanent = True
            return redirect(safe_next(request.args.get("next")) or url_for("dashboard"))
        flash("That email and password do not match an active account.", "err")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# --------------------------------------------------------------------------
# Dashboard and events
# --------------------------------------------------------------------------
@app.get("/dashboard")
@login_required
def dashboard():
    events = db.all(
        "SELECT e.*, (SELECT COUNT(*) FROM certificates c WHERE c.event_id=e.id) AS cert_count "
        "FROM events e WHERE e.club_head_id=%s ORDER BY e.event_date DESC, e.id DESC", (g.head["id"],))
    return render_template("dashboard.html", events=events, today=dt.date.today().isoformat(),
                           drive_connected=bool(g.head["google_refresh_token"]), drive_ready=drive.configured())


@app.post("/events/create")
@login_required
def create_event():
    name = re.sub(r"\s+", " ", request.form.get("name", "")).strip()
    try:
        date = dt.date.fromisoformat(request.form.get("event_date", ""))
    except ValueError:
        date = None
    if not (3 <= len(name) <= 160) or not date or not (2000 <= date.year <= 2099):
        flash("Give the event a name (at least 3 letters) and pick its date.", "err")
        return redirect(url_for("dashboard"))
    eid = db.run(
        "INSERT INTO events (club_head_id, name, event_date, text_participant, text_winner) VALUES (%s,%s,%s,%s,%s)",
        (g.head["id"], name, date, certgen.DEFAULT_TEXT_PARTICIPANT, certgen.DEFAULT_TEXT_WINNER))
    upload = request.files.get("image")
    if upload and upload.filename:
        if save_image_upload(upload, os.path.join(event_dir(eid), "cover.jpg")):
            db.run("UPDATE events SET image_file='cover.jpg' WHERE id=%s", (eid,))
        else:
            flash("The event was created, but that picture could not be read. You can add a cover later.", "err")
    flash("Event created. Follow the steps below to make the certificates.", "ok")
    return redirect(url_for("event_page", eid=eid))


@app.get("/events/<int:eid>")
@login_required
def event_page(eid):
    ev = own_event(eid)
    if ev["status"] == "generating":
        return redirect(url_for("progress", eid=eid))
    sheet = sheet_for(ev) if ev["status"] == "draft" else None
    ready = readiness(ev, sheet)
    certs = []
    if ev["status"] == "generated":
        certs = db.all("SELECT * FROM certificates WHERE event_id=%s ORDER BY student_name", (eid,))
    return render_template(
        "event.html", ev=ev, sheet=sheet, ready=ready, certs=certs, fonts=certgen.FONTS, qr_choices=QR_CHOICES,
        drive_connected=bool(g.head["google_refresh_token"]), drive_ready=drive.configured(),
        stamp=int(time.time()))


@app.post("/events/<int:eid>/delete")
@login_required
def delete_event(eid):
    ev = own_event(eid)
    if ev["status"] != "draft":
        flash("An event with certificates already made cannot be deleted, because those certificate IDs must keep working.", "err")
        return redirect(url_for("event_page", eid=eid))
    db.run("DELETE FROM events WHERE id=%s", (eid,))
    shutil.rmtree(os.path.join(Config.UPLOAD_DIR, f"event_{eid}"), ignore_errors=True)
    flash("Event deleted.", "ok")
    return redirect(url_for("dashboard"))


def require_draft(ev):
    if ev["status"] != "draft":
        flash("Certificates for this event are already made, so its settings are locked.", "err")
        return False
    return True


@app.post("/events/<int:eid>/sheet")
@login_required
def upload_sheet(eid):
    ev = own_event(eid)
    if not require_draft(ev):
        return redirect(url_for("event_page", eid=eid))
    f = request.files.get("sheet")
    ext = ext_of(f.filename) if f else ""
    if not f or ext not in (".csv", ".xlsx"):
        flash("Choose a .csv or .xlsx file.", "err")
        return redirect(url_for("event_page", eid=eid) + "#attendees")
    folder = event_dir(eid)
    for old in ("attendees.csv", "attendees.xlsx"):
        if os.path.exists(os.path.join(folder, old)):
            os.remove(os.path.join(folder, old))
    name = f"attendees{ext}"
    f.save(os.path.join(folder, name))
    db.run("UPDATE events SET sheet_file=%s WHERE id=%s", (name, eid))
    result = certgen.parse_sheet(os.path.join(folder, name))
    if result["ok"]:
        flash(f"Sheet read: {len(result['rows'])} people.", "ok")
    else:
        flash("The sheet was saved, but it has problems. Fix them below and upload it again.", "err")
    return redirect(url_for("event_page", eid=eid) + "#attendees")


@app.post("/events/<int:eid>/blueprint")
@login_required
def upload_blueprint(eid):
    ev = own_event(eid)
    if not require_draft(ev):
        return redirect(url_for("event_page", eid=eid))
    f = request.files.get("blueprint")
    ext = ext_of(f.filename) if f else ""
    if not f or ext not in (".png", ".jpg", ".jpeg", ".pdf"):
        flash("Choose a PNG, JPG or PDF file.", "err")
        return redirect(url_for("event_page", eid=eid) + "#design")
    folder = event_dir(eid)
    original = os.path.join(folder, f"blueprint_original{ext}")
    f.save(original)
    try:
        certgen.prepare_blueprint(original, base_png(eid), os.path.join(folder, "base_web.jpg"))
    except Exception as exc:
        flash(f"That design could not be opened: {exc}", "err")
        return redirect(url_for("event_page", eid=eid) + "#design")
    db.run("UPDATE events SET blueprint_file=%s, base_ready=1, area_x=NULL, area_y=NULL, area_w=NULL, area_h=NULL WHERE id=%s",
           (secure_name(f.filename), eid))
    flash("Design uploaded. Now mark where the text goes.", "ok")
    return redirect(url_for("event_page", eid=eid) + "#placement")


def secure_name(name):
    return re.sub(r"[^\w.\- ]", "", name or "design")[:200]


@app.post("/events/<int:eid>/layout")
@login_required
def save_layout(eid):
    ev = own_event(eid)
    if not require_draft(ev):
        return redirect(url_for("event_page", eid=eid))
    back = url_for("event_page", eid=eid) + "#placement"
    try:
        x, y, w, h = (float(request.form[k]) for k in ("area_x", "area_y", "area_w", "area_h"))
    except (KeyError, ValueError):
        flash("Draw the box on the design where the text should go.", "err")
        return redirect(back)
    if not (0 <= x < 1 and 0 <= y < 1 and w >= 0.1 and h >= 0.04 and x + w <= 1.001 and y + h <= 1.001):
        flash("The box is too small or goes outside the design. Draw it again.", "err")
        return redirect(back)
    tp = request.form.get("text_participant", "").strip()
    tw = request.form.get("text_winner", "").strip()
    for label, text in (("participants", tp), ("winners", tw)):
        if not text or len(text) > 600 or "{name}" not in text:
            flash(f"The text for {label} must include {{name}} and be under 600 characters.", "err")
            return redirect(back)
    font_key = request.form.get("font_key", "serif")
    color = request.form.get("text_color", "#1B1B1B")
    qr = request.form.get("qr_position", "under_id")
    if font_key not in certgen.FONTS or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color) or qr not in QR_CHOICES:
        flash("One of the style choices is not valid.", "err")
        return redirect(back)
    db.run(
        "UPDATE events SET area_x=%s, area_y=%s, area_w=%s, area_h=%s, text_participant=%s, text_winner=%s, "
        "font_key=%s, text_color=%s, qr_position=%s WHERE id=%s",
        (x, y, w, h, tp, tw, font_key, color.upper(), qr, eid))
    flash("Placement and text saved.", "ok")
    return redirect(back)


@app.post("/events/<int:eid>/drive-folder")
@login_required
def save_drive_folder(eid):
    ev = own_event(eid)
    if not require_draft(ev):
        return redirect(url_for("event_page", eid=eid))
    back = url_for("event_page", eid=eid) + "#drive"
    url = request.form.get("drive_folder_url", "").strip()
    if not url:
        db.run("UPDATE events SET drive_folder_url=NULL, drive_folder_id=NULL WHERE id=%s", (eid,))
        flash("Drive folder removed. Certificates will only be available as a download.", "ok")
        return redirect(back)
    folder_id = drive.folder_id_from_url(url)
    if not folder_id:
        flash("That does not look like a Google Drive folder link. Open the folder in Drive and copy the address from the browser.", "err")
        return redirect(back)
    token = g.head["google_refresh_token"]
    if token and drive.configured():
        try:
            folder_name = drive.check_folder(drive.service(token), folder_id)
        except ValueError as exc:
            flash(str(exc), "err")
            return redirect(back)
        except Exception:
            flash("Could not reach Google Drive just now. Try again in a minute.", "err")
            return redirect(back)
        flash(f"Folder '{folder_name}' found. Certificates will be saved there.", "ok")
    else:
        flash("Folder link saved. Connect Google Drive so the site can put files into it.", "ok")
    db.run("UPDATE events SET drive_folder_url=%s, drive_folder_id=%s WHERE id=%s", (url[:500], folder_id, eid))
    return redirect(back)


# --------------------------------------------------------------------------
# Google Drive sign-in
# --------------------------------------------------------------------------
@app.get("/drive/connect")
@login_required
def drive_connect():
    if not drive.configured():
        flash("Google Drive is not set up on this website yet. Certificates can still be downloaded as a ZIP.", "err")
        return redirect(url_for("dashboard"))
    flow = drive.make_flow(Config.PUBLIC_URL + url_for("drive_callback"))
    auth_url, state = flow.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="true")
    session["drive_state"] = state
    session["drive_verifier"] = getattr(flow, "code_verifier", None)
    return redirect(auth_url)


@app.get("/drive/callback")
@login_required
def drive_callback():
    state = session.pop("drive_state", None)
    verifier = session.pop("drive_verifier", None)
    if not state or request.args.get("state") != state or request.args.get("error"):
        flash("Google sign-in was cancelled or did not match. Try again.", "err")
        return redirect(url_for("dashboard"))
    try:
        flow = drive.make_flow(Config.PUBLIC_URL + url_for("drive_callback"), state=state)
        if verifier:
            flow.code_verifier = verifier
        flow.fetch_token(authorization_response=Config.PUBLIC_URL + request.full_path.rstrip("?"))
        token = flow.credentials.refresh_token
    except Exception:
        flash("Google sign-in failed. Try again.", "err")
        return redirect(url_for("dashboard"))
    if not token:
        flash("Google did not give long-term access. Remove this app from your Google account's connected apps and try again.", "err")
        return redirect(url_for("dashboard"))
    db.run("UPDATE club_heads SET google_refresh_token=%s WHERE id=%s", (token, g.head["id"]))
    flash("Google Drive connected.", "ok")
    return redirect(url_for("dashboard"))


@app.post("/drive/disconnect")
@login_required
def drive_disconnect():
    db.run("UPDATE club_heads SET google_refresh_token=NULL WHERE id=%s", (g.head["id"],))
    flash("Google Drive disconnected.", "ok")
    return redirect(url_for("dashboard"))


# --------------------------------------------------------------------------
# Preview, generate, progress
# --------------------------------------------------------------------------
@app.get("/events/<int:eid>/preview")
@login_required
def preview(eid):
    ev = own_event(eid)
    if ev["status"] != "draft":
        return redirect(url_for("event_page", eid=eid))
    sheet = sheet_for(ev)
    ready = readiness(ev, sheet)
    if not ready["all"]:
        flash("Finish the steps on the left first: attendees, design and text placement.", "err")
        return redirect(url_for("event_page", eid=eid))
    s = settings_for(ev, g.head)
    base = Image.open(base_png(eid))
    base.load()
    size, fits = certgen.common_font_size(s, sheet["rows"], base.size)
    pdir = os.path.join(event_dir(eid), "previews")
    shutil.rmtree(pdir, ignore_errors=True)
    os.makedirs(pdir)
    items, paths = [], []
    sample_id = f"{Config.COLLEGE_CODE}{g.head['club_code']}{ev['event_date'].year % 100:02d}xxxxxxxx"
    for i, row in enumerate(certgen.pick_samples(sheet["rows"])):
        img, report = certgen.render_certificate(
            base, s, row, sample_id, size, f"{Config.PUBLIC_URL}/v/{sample_id}")
        web = img.copy()
        web.thumbnail((1600, 1600))
        path = os.path.join(pdir, f"p{i}.jpg")
        web.save(path, "JPEG", quality=86)
        paths.append(path)
        items.append({"row": row, "n": i, "checks": certgen.checks_for(report)})
    if not fits:
        for it in items:
            it["checks"].insert(0, {"label": "Longest names fit at a readable size", "ok": False,
                                    "detail": "Even the smallest allowed size is too big for the longest name. Make the box bigger."})
    ai = ai_review.review(paths, Config.ANTHROPIC_API_KEY, Config.ANTHROPIC_MODEL)
    if ai:
        for it, verdict in zip(items, ai):
            it["ai"] = verdict
    all_ok = all(c["ok"] for it in items for c in it["checks"])
    return render_template("preview.html", ev=ev, items=items, all_ok=all_ok, total=len(sheet["rows"]),
                           ai_on=bool(ai), drive_target=bool(ev["drive_folder_id"] and g.head["google_refresh_token"]),
                           stamp=int(time.time()))


@app.get("/events/<int:eid>/media/<what>")
@login_required
def media(eid, what):
    ev = own_event(eid)
    folder = event_dir(eid)
    if what == "cover" and ev["image_file"]:
        return send_file(os.path.join(folder, "cover.jpg"), mimetype="image/jpeg")
    if what == "base" and ev["base_ready"]:
        return send_file(os.path.join(folder, "base_web.jpg"), mimetype="image/jpeg")
    m = re.fullmatch(r"preview-(\d)", what)
    if m:
        path = os.path.join(folder, "previews", f"p{m.group(1)}.jpg")
        if os.path.exists(path):
            return send_file(path, mimetype="image/jpeg", max_age=0)
    abort(404)


@app.post("/events/<int:eid>/generate")
@login_required
def generate(eid):
    ev = own_event(eid)
    if ev["status"] != "draft":
        return redirect(url_for("event_page", eid=eid))
    sheet = sheet_for(ev)
    if not readiness(ev, sheet)["all"]:
        flash("Something is missing. Check the steps again.", "err")
        return redirect(url_for("event_page", eid=eid))
    db.run("UPDATE events SET status='generating' WHERE id=%s", (eid,))
    JOBS[eid] = {"status": "running", "done": 0, "total": len(sheet["rows"]), "failed": 0,
                 "drive_error": None, "error": None}
    threading.Thread(target=generation_worker, args=(dict(app.config), eid), daemon=True).start()
    return redirect(url_for("progress", eid=eid))


def cleanup_partial(conn, eid):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM certificates WHERE event_id=%s", (eid,))
        cur.execute("UPDATE events SET status='draft' WHERE id=%s", (eid,))
    shutil.rmtree(os.path.join(Config.GENERATED_DIR, f"event_{eid}"), ignore_errors=True)


def generation_worker(cfg, eid):
    job = JOBS[eid]
    conn = db.connect_plain(cfg)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT e.*, h.google_refresh_token, c.name AS club_name, c.code AS club_code "
                "FROM events e JOIN club_heads h ON h.id=e.club_head_id JOIN clubs c ON c.id=h.club_id "
                "WHERE e.id=%s", (eid,))
            ev = cur.fetchone()
            cur.execute("SELECT cert_id FROM certificates")
            taken = {r["cert_id"].lower() for r in cur.fetchall()}
        sheet = certgen.parse_sheet(os.path.join(cfg["UPLOAD_DIR"], f"event_{eid}", ev["sheet_file"]))
        base = Image.open(os.path.join(cfg["UPLOAD_DIR"], f"event_{eid}", "base.png"))
        base.load()
        s = settings_for(ev, ev)
        size, _ = certgen.common_font_size(s, sheet["rows"], base.size)
        out_dir = os.path.join(cfg["GENERATED_DIR"], f"event_{eid}")
        os.makedirs(out_dir, exist_ok=True)

        svc = None
        if ev["google_refresh_token"] and ev["drive_folder_id"] and drive.configured():
            try:
                svc = drive.service(ev["google_refresh_token"])
            except Exception:
                job["drive_error"] = "Could not sign in to Google Drive. The certificates are saved here and can be downloaded."
        used_names = set()
        year2 = ev["event_date"].year % 100

        for row in sheet["rows"]:
            cert_id = certgen.make_cert_id(cfg["COLLEGE_CODE"], ev["club_code"], year2, taken)
            try:
                img, _report = certgen.render_certificate(
                    base, s, row, cert_id, size, f"{cfg['PUBLIC_URL']}/v/{cert_id}")
                filename = certgen.safe_pdf_name(row["name"], used_names)
                path = os.path.join(out_dir, filename)
                certgen.save_pdf(img, path)
                file_id = link = None
                if svc:
                    try:
                        file_id, link = drive.upload_pdf(svc, ev["drive_folder_id"], path, filename)
                    except Exception:
                        job["failed"] += 1
                        job["drive_error"] = "Some files could not be uploaded to Drive. They are saved here and can be downloaded."
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO certificates (event_id, cert_id, student_name, usn, email, kind, position, "
                        "pdf_file, drive_file_id, drive_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (eid, cert_id, row["name"], row["usn"], row["email"] or None, row["kind"],
                         row["position"], filename, file_id, link))
            except Exception:
                traceback.print_exc()
                job["failed"] += 1
            job["done"] += 1

        if job["failed"] and job["done"] == job["failed"]:
            raise RuntimeError("No certificate could be made.")
        with conn.cursor() as cur:
            cur.execute("UPDATE events SET status='generated' WHERE id=%s", (eid,))
        job["status"] = "done"
    except Exception as exc:
        traceback.print_exc()
        job["status"] = "error"
        job["error"] = "Something went wrong while making the certificates. Nothing was kept, so you can try again."
        try:
            cleanup_partial(conn, eid)
        except Exception:
            traceback.print_exc()
    finally:
        conn.close()


@app.get("/events/<int:eid>/progress")
@login_required
def progress(eid):
    ev = own_event(eid)
    if ev["status"] == "generated":
        return redirect(url_for("event_page", eid=eid))
    return render_template("progress.html", ev=ev)


@app.get("/events/<int:eid>/progress.json")
@login_required
def progress_json(eid):
    ev = own_event(eid)
    job = JOBS.get(eid)
    if ev["status"] == "generated":
        return jsonify(status="done", done=job["done"] if job else 0, total=job["total"] if job else 0)
    if ev["status"] == "draft" and not job:
        return jsonify(status="lost")
    if not job:
        return jsonify(status="lost")
    return jsonify(status=job["status"], done=job["done"], total=job["total"], failed=job["failed"],
                   error=job["error"], drive_error=job.get("drive_error"))


@app.post("/events/<int:eid>/reset")
@login_required
def reset_generation(eid):
    ev = own_event(eid)
    job = JOBS.get(eid)
    if ev["status"] == "generating" and not (job and job["status"] == "running"):
        conn = db.get_db()
        cleanup_partial(conn, eid)
        JOBS.pop(eid, None)
        flash("Reset. You can try making the certificates again.", "ok")
    return redirect(url_for("event_page", eid=eid))


# --------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------
def event_slug(ev):
    return re.sub(r"[^A-Za-z0-9]+", "-", ev["name"]).strip("-").lower() or "event"


@app.get("/events/<int:eid>/pdf/<int:cid>")
@login_required
def certificate_pdf(eid, cid):
    own_event(eid)
    c = db.one("SELECT * FROM certificates WHERE id=%s AND event_id=%s", (cid, eid))
    path = os.path.join(Config.GENERATED_DIR, f"event_{eid}", c["pdf_file"]) if c else None
    if not c or not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype="application/pdf", download_name=c["pdf_file"])


@app.get("/events/<int:eid>/download.zip")
@login_required
def download_zip(eid):
    ev = own_event(eid)
    certs = db.all("SELECT pdf_file FROM certificates WHERE event_id=%s", (eid,))
    if ev["status"] != "generated" or not certs:
        abort(404)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
        for c in certs:
            p = os.path.join(Config.GENERATED_DIR, f"event_{eid}", c["pdf_file"])
            if os.path.exists(p):
                z.write(p, c["pdf_file"])
    tmp.close()

    @after_this_request
    def remove(resp):
        try:
            os.remove(tmp.name)
        except OSError:
            pass
        return resp

    return send_file(tmp.name, mimetype="application/zip", as_attachment=True,
                     download_name=f"{event_slug(ev)}-certificates.zip")


@app.get("/events/<int:eid>/results.csv")
@login_required
def results_csv(eid):
    ev = own_event(eid)
    certs = db.all("SELECT * FROM certificates WHERE event_id=%s ORDER BY student_name", (eid,))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Name", "USN", "Email", "Type", "Position", "Certificate ID", "File", "Drive link"])
    for c in certs:
        w.writerow([c["student_name"], c["usn"], c["email"] or "", c["kind"], c["position"] or "",
                    c["cert_id"], c["pdf_file"], c["drive_url"] or ""])
    data = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    return send_file(data, mimetype="text/csv", as_attachment=True, download_name=f"{event_slug(ev)}-results.csv")


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, title="Page not found",
                           message="That page does not exist, or it belongs to another club."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, title="Please try again",
                           message=getattr(e, "description", "That request did not work.")), 400


@app.errorhandler(413)
def too_large(_e):
    return render_template("error.html", code=413, title="File too big",
                           message="Uploads can be up to 25 MB."), 413


@app.errorhandler(500)
def server_error(_e):
    return render_template("error.html", code=500, title="Something broke",
                           message="Something went wrong on our side. Try again in a moment."), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

