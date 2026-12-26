"""Everything about making certificates, with no website code in it.

  parse_sheet()          reads the attendee sheet (CSV or Excel) and finds mistakes
  prepare_blueprint()    turns an uploaded PNG / JPG / PDF design into a standard picture
  common_font_size()     finds ONE text size that fits the longest name, so all certificates match
  render_certificate()   writes the text, certificate ID and square code on the design
  checks_for()           turns the measurements into plain "looks right / needs a look" checks
  make_cert_id(), safe_pdf_name(), save_pdf()
"""
import csv
import io
import os
import re
import secrets
from functools import lru_cache

import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps

Image.MAX_IMAGE_PIXELS = 80_000_000

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(BASE_DIR, "static", "fonts")
TARGET_LONG_SIDE = 3508  # A4 at 300 dpi
MAX_ROWS = 1500

# Letters and digits that are hard to mix up (no 0, o, 1, l, i).
ID_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"

FONTS = {
    "serif": {
        "label": "Classic serif",
        "regular": "CrimsonText-Regular.ttf",
        "strong": "CrimsonText-Bold.ttf",
        "name": "CrimsonText-Bold.ttf",
        "name_scale": 1.0,
    },
    "sans": {
        "label": "Clean sans-serif",
        "regular": "Lato-Regular.ttf",
        "strong": "Lato-Bold.ttf",
        "name": "Lato-Bold.ttf",
        "name_scale": 1.0,
    },
    "elegant": {
        "label": "Serif with a script name",
        "regular": "CrimsonText-Regular.ttf",
        "strong": "CrimsonText-Bold.ttf",
        "name": "GreatVibes-Regular.ttf",
        "name_scale": 1.35,
    },
}
ID_FONT = "IBMPlexMono-Medium.ttf"
LABEL_FONT = "Lato-Regular.ttf"

PLACEHOLDER = re.compile(r"\{(name|usn|event|club|date|position)\}")
STYLE_OF = {"name": "name", "usn": "strong", "position": "strong"}

DEFAULT_TEXT_PARTICIPANT = (
    "This is to certify that {name} (USN: {usn}) has actively participated in "
    "{event}, organised by {club} on {date}."
)
DEFAULT_TEXT_WINNER = (
    "This is to certify that {name} (USN: {usn}) has secured {position} place in "
    "{event}, organised by {club} on {date}."
)


@lru_cache(maxsize=256)
def _font(file, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, file), max(6, int(round(size))))


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def long_date(d):
    return f"{d.day} {d.strftime('%B %Y')}"


# --------------------------------------------------------------------------
# Certificate IDs and file names
# --------------------------------------------------------------------------
def make_cert_id(college_code, club_code, year2, taken):
    """BMS + PT + 26 + 8 random characters. `taken` is a set of lower-case IDs already used."""
    while True:
        rnd = "".join(secrets.choice(ID_ALPHABET) for _ in range(8))
        cid = f"{college_code}{club_code}{year2:02d}{rnd}"
        if cid.lower() not in taken:
            taken.add(cid.lower())
            return cid


def safe_pdf_name(name, used):
    """'Rahul Sharma' -> 'Rahul Sharma.pdf'. A repeated name becomes 'Rahul Sharma (2).pdf'."""
    base = re.sub(r"[^\w\s.\-'()]", "", name, flags=re.UNICODE)
    base = re.sub(r"\s+", " ", base).strip().strip(".")[:80] or "certificate"
    candidate, n = base, 1
    while candidate.lower() in used:
        n += 1
        candidate = f"{base} ({n})"
    used.add(candidate.lower())
    return candidate + ".pdf"


# --------------------------------------------------------------------------
# Attendee sheet
# --------------------------------------------------------------------------
def _norm(h):
    return re.sub(r"\s+", " ", re.sub(r"[_\-/.]+", " ", str(h or "").strip().lower())).strip()


HEADERS = {
    "name": {"name", "student name", "full name", "participant name", "student", "participant"},
    "usn": {"usn", "university seat number", "reg no", "registration number", "roll no", "roll number"},
    "email": {"email", "email id", "email address", "college email", "college email id", "mail id"},
    "kind": {"type", "category", "role", "participant winner", "participant or winner", "award", "status"},
    "position": {"position", "rank", "place", "winner position", "pos"},
}
WORD_POS = {"first": 1, "second": 2, "third": 3}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _read_table(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        rows = [list(r) for r in wb.active.iter_rows(values_only=True)]
        wb.close()
        return rows
    with open(path, "rb") as source:
        raw = source.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    first = text.splitlines()[0] if text.splitlines() else ""
    delim = max([",", ";", "\t"], key=first.count)
    return [row for row in csv.reader(io.StringIO(text), delimiter=delim)]


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return re.sub(r"\s+", " ", str(v)).strip()


def _parse_position(v):
    s = _cell(v).lower()
    if not s:
        return None, False
    if s in WORD_POS:
        return WORD_POS[s], False
    m = re.fullmatch(r"(\d)(?:st|nd|rd|th)?", s)
    if m and 1 <= int(m.group(1)) <= 3:
        return int(m.group(1)), False
    return None, True


def parse_sheet(path):
    """Returns {rows, errors, warnings, n_participants, n_winners, ok}. Rows are plain dicts."""
    result = {"rows": [], "errors": [], "warnings": [], "n_participants": 0, "n_winners": 0, "ok": False}
    try:
        table = _read_table(path)
    except Exception as exc:  # unreadable file
        result["errors"].append(f"The file could not be read ({exc.__class__.__name__}). Save it as .xlsx or .csv and try again.")
        return result

    table = [r for r in table if any(_cell(c) for c in r)]
    if not table:
        result["errors"].append("The sheet is empty.")
        return result

    header = [_norm(c) for c in table[0]]
    col = {}
    for key, names in HEADERS.items():
        for i, h in enumerate(header):
            if h in names and key not in col:
                col[key] = i
    for needed, label in (("name", "Name"), ("usn", "USN")):
        if needed not in col:
            result["errors"].append(f"There is no '{label}' column in the first row of the sheet.")
    if result["errors"]:
        return result

    body = table[1:]
    if len(body) > MAX_ROWS:
        result["errors"].append(f"The sheet has {len(body)} people. The limit is {MAX_ROWS} per event.")
        return result
    if not body:
        result["errors"].append("The sheet has a header row but nobody under it.")
        return result

    def get(row, key):
        i = col.get(key)
        return _cell(row[i]) if i is not None and i < len(row) else ""

    seen_usn = {}
    for offset, row in enumerate(body, start=2):
        name, usn = get(row, "name"), re.sub(r"\s+", "", get(row, "usn")).upper()
        email, kind_raw = get(row, "email"), get(row, "kind").lower()
        pos, pos_bad = _parse_position(row[col["position"]] if "position" in col and col["position"] < len(row) else "")
        problems = False

        if not name:
            result["errors"].append(f"Row {offset}: the name is empty.")
            problems = True
        if not usn:
            result["errors"].append(f"Row {offset}: the USN is empty.")
            problems = True
        elif usn in seen_usn:
            result["errors"].append(f"Row {offset}: the USN {usn} is already used in row {seen_usn[usn]}.")
            problems = True
        else:
            seen_usn[usn] = offset

        if "win" in kind_raw:
            kind = "winner"
        elif not kind_raw or "particip" in kind_raw or "attend" in kind_raw:
            kind = "participant"
        else:
            kind = "participant"
            result["warnings"].append(f"Row {offset}: '{kind_raw}' is not 'Participant' or 'Winner', so it is treated as a participant.")

        if kind == "winner" and not pos:
            result["errors"].append(f"Row {offset}: {name or 'this person'} is a winner but the position is missing or not 1, 2 or 3.")
            problems = True
        if kind == "participant":
            if pos or pos_bad:
                if pos:
                    result["warnings"].append(f"Row {offset}: {name} has a position but is not marked as a winner. The position is ignored.")
            pos = None

        if email and not EMAIL_RE.match(email):
            result["warnings"].append(f"Row {offset}: '{email}' does not look like an email address.")

        if not problems or True:
            result["rows"].append({"line": offset, "name": name, "usn": usn, "email": email, "kind": kind, "position": pos})
        if kind == "winner":
            result["n_winners"] += 1
        else:
            result["n_participants"] += 1

    result["ok"] = not result["errors"]
    return result


# --------------------------------------------------------------------------
# Blueprint (the certificate design)
# --------------------------------------------------------------------------
def prepare_blueprint(src, out_png, out_web):
    """Accepts PNG, JPG or PDF. Writes a full-size PNG (for certificates) and a small JPG (for the page)."""
    if src.lower().endswith(".pdf"):
        import fitz  # PyMuPDF
        doc = fitz.open(src)
        if doc.page_count < 1:
            raise ValueError("The PDF has no pages.")
        page = doc[0]
        zoom = TARGET_LONG_SIDE / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        doc.close()
    else:
        img = Image.open(src)
        img.load()
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, "white")
            bg.paste(rgba, mask=rgba.split()[3])
            img = bg
        else:
            img = img.convert("RGB")
    if min(img.size) < 300:
        raise ValueError("The design picture is too small. Use a bigger one.")
    scale = TARGET_LONG_SIDE / max(img.size)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    img.save(out_png, "PNG", optimize=True)
    web = img.copy()
    web.thumbnail((1600, 1600), Image.LANCZOS)
    web.save(out_web, "JPEG", quality=86)
    return img.size


# --------------------------------------------------------------------------
# Text layout
# --------------------------------------------------------------------------
def _pieces(template, values):
    out, pos = [], 0
    for m in PLACEHOLDER.finditer(template):
        if m.start() > pos:
            out.append((template[pos:m.start()], "regular"))
        key = m.group(1)
        out.append((str(values.get(key, "")), STYLE_OF.get(key, "regular")))
        pos = m.end()
    if pos < len(template):
        out.append((template[pos:], "regular"))
    return out


def _words(pieces):
    """Split into words. A word is a list of (text, style) runs, so '{name},' stays glued together."""
    words, cur = [], []
    for text, style in pieces:
        for part in re.split(r"(\n|[ \t]+)", text):
            if part == "":
                continue
            if part == "\n":
                if cur:
                    words.append(cur)
                    cur = []
                words.append("NL")
            elif part.isspace():
                if cur:
                    words.append(cur)
                    cur = []
            else:
                cur.append((part, style))
    if cur:
        words.append(cur)
    return words


def _fonts_for(settings, size):
    f = FONTS[settings["font_key"]]
    return {
        "regular": _font(f["regular"], size),
        "strong": _font(f["strong"], size),
        "name": _font(f["name"], size * f["name_scale"]),
    }


def _layout(words, fonts, max_width, size, name_scale):
    space = fonts["regular"].getlength(" ")
    lines, cur, cur_w, overflow = [], [], 0.0, False

    def width(word):
        return sum(fonts[st].getlength(t) for t, st in word)

    for w in words:
        if w == "NL":
            lines.append((cur, cur_w))
            cur, cur_w = [], 0.0
            continue
        ww = width(w)
        if ww > max_width:
            overflow = True
        if cur and cur_w + space + ww > max_width:
            lines.append((cur, cur_w))
            cur, cur_w = [w], ww
        else:
            cur_w = ww if not cur else cur_w + space + ww
            cur.append(w)
    if cur or not lines:
        lines.append((cur, cur_w))

    metrics = []
    for words_in_line, _ in lines:
        styles = {st for w in words_in_line for _, st in w} or {"regular"}
        scale = name_scale if "name" in styles else 1.0
        metrics.append(size * 1.38 * scale)
    return lines, metrics, space, overflow


def _values(settings, row):
    return {
        "name": row["name"],
        "usn": row["usn"],
        "event": settings["event_name"],
        "club": settings["club_name"],
        "date": long_date(settings["event_date"]),
        "position": ordinal(row["position"]) if row.get("position") else "",
    }


def _template(settings, row):
    return settings["text_winner"] if row["kind"] == "winner" else settings["text_participant"]


def _area_px(settings, size_wh):
    W, H = size_wh
    return (settings["area_x"] * W, settings["area_y"] * H, settings["area_w"] * W, settings["area_h"] * H)


def common_font_size(settings, rows, size_wh):
    """The biggest text size at which the longest names still fit. Used for EVERY certificate."""
    W, H = size_wh
    ax, ay, aw, ah = _area_px(settings, size_wh)
    name_scale = FONTS[settings["font_key"]]["name_scale"]
    by_len = {"participant": [], "winner": []}
    for r in rows:
        by_len[r["kind"]].append(r)
    candidates = []
    for kind in by_len:
        longest = sorted(by_len[kind], key=lambda r: len(r["name"]) + len(r["usn"]), reverse=True)[:3]
        candidates.extend(longest)
    if not candidates:
        return None, False
    max_size = min(ah * 0.5, W * 0.05)
    min_size = W * 0.012
    size = max_size
    while size >= min_size:
        ok = True
        for r in candidates:
            words = _words(_pieces(_template(settings, r), _values(settings, r)))
            lines, metrics, _, overflow = _layout(words, _fonts_for(settings, size), aw, size, name_scale)
            if overflow or sum(metrics) > ah:
                ok = False
                break
        if ok:
            return int(size), True
        size -= max(1.0, size * 0.03)
    return int(min_size), False


# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------
def _qr_image(url):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=0)
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


def _rect_hit(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def render_certificate(base, settings, row, cert_id, size, verify_url):
    """Returns (RGB image, report dict)."""
    if settings.get("layers"):
        from app.certificate_layout import compose
        return compose(base, settings, row, cert_id, verify_url)
    img = base.copy().convert("RGB")
    W, H = img.size
    ax, ay, aw, ah = _area_px(settings, img.size)
    name_scale = FONTS[settings["font_key"]]["name_scale"]

    words = _words(_pieces(_template(settings, row), _values(settings, row)))
    fonts = _fonts_for(settings, size)
    lines, metrics, space, overflow = _layout(words, fonts, aw, size, name_scale)
    total_h = sum(metrics)

    layer = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(layer)
    y = ay + (ah - total_h) / 2
    for (line_words, line_w), lh in zip(lines, metrics):
        used = {st for w in line_words for _, st in w} or {"regular"}
        asc = max(fonts[s].getmetrics()[0] for s in used)
        desc = max(fonts[s].getmetrics()[1] for s in used)
        baseline = y + (lh - (asc + desc)) / 2 + asc
        x = ax + (aw - line_w) / 2
        for wi, word in enumerate(line_words):
            if wi:
                x += space
            for text, style in word:
                d.text((x, baseline), text, font=fonts[style], fill=255, anchor="ls")
                x += fonts[style].getlength(text)
        y += lh
    bbox = layer.getbbox()
    img.paste(settings["text_color"], mask=layer)

    # ---- certificate ID box (top right) ----
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    id_size = max(16, W * 0.0128)
    lab_size = id_size * 0.66
    f_id, f_lab = _font(ID_FONT, id_size), _font(LABEL_FONT, lab_size)
    pad = id_size * 0.55
    id_w = f_id.getlength(cert_id)
    lab_w = f_lab.getlength("Certificate ID")
    box_w = max(id_w, lab_w) + pad * 2
    box_h = lab_size * 1.25 + id_size * 1.25 + pad * 1.3
    bx1, by0 = W - W * 0.03, H * 0.03
    bx0 = bx1 - box_w
    id_box = (bx0, by0, bx1, by0 + box_h)
    od.rounded_rectangle(id_box, radius=pad * 0.5, fill=(255, 255, 255, 222))
    od.text((bx1 - pad, by0 + pad * 0.7), "Certificate ID", font=f_lab, fill=(70, 80, 76, 255), anchor="ra")
    od.text((bx1 - pad, by0 + pad * 0.7 + lab_size * 1.25), cert_id, font=f_id, fill=(20, 34, 30, 255), anchor="ra")

    # ---- QR code ----
    qr_box = None
    pos = settings.get("qr_position", "under_id")
    if pos != "off":
        qs = W * 0.07
        cap_size = W * 0.0085
        f_cap = _font(LABEL_FONT, cap_size)
        qpad = qs * 0.1
        card_w = qs + qpad * 2
        card_h = qs + qpad * 2 + cap_size * 1.7
        if pos == "bottom_left":
            qx0, qy0 = W * 0.03, H - H * 0.035 - card_h
        elif pos == "bottom_right":
            qx0, qy0 = W - W * 0.03 - card_w, H - H * 0.035 - card_h
        else:  # under_id
            qx0, qy0 = bx1 - card_w, id_box[3] + H * 0.008
        qr_box = (qx0, qy0, qx0 + card_w, qy0 + card_h)
        od.rounded_rectangle(qr_box, radius=qpad * 0.8, fill=(255, 255, 255, 235))
        qr_img = _qr_image(verify_url).resize((int(qs), int(qs)), Image.NEAREST).convert("RGBA")
        overlay.paste(qr_img, (int(qx0 + qpad), int(qy0 + qpad)))
        od.text((qx0 + card_w / 2, qy0 + qpad * 1.6 + qs + cap_size * 0.2), "Scan to verify",
                font=f_cap, fill=(70, 80, 76, 255), anchor="ma")
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    area = (ax, ay, ax + aw, ay + ah)
    report = {
        "size": size, "image_w": W, "lines": len(lines), "overflow": overflow, "bbox": bbox, "area": area,
        "id_hits_text": _rect_hit(area, id_box),
        "qr_hits_text": bool(qr_box and _rect_hit(area, qr_box)),
    }
    return img, report


def checks_for(report):
    """Plain-language checks from the measurements of one rendered certificate."""
    if "checks" in report:
        return report["checks"]
    checks = []
    bbox, (ax0, ay0, ax1, ay1) = report["bbox"], report["area"]
    aw, ah = ax1 - ax0, ay1 - ay0
    if bbox is None:
        return [{"label": "The text was drawn", "ok": False, "detail": "Nothing was drawn. Check the text and the marked box."}]
    inside = bbox[0] >= ax0 - 2 and bbox[1] >= ay0 - 2 and bbox[2] <= ax1 + 2 and bbox[3] <= ay1 + 2
    checks.append({
        "label": "Text stays inside the marked box",
        "ok": inside and not report["overflow"],
        "detail": "Everything fits." if inside and not report["overflow"] else "Some text goes outside the box. Make the box bigger.",
    })
    off = ((bbox[0] + bbox[2]) / 2 - (ax0 + aw / 2)) / aw * 100
    checks.append({
        "label": "Text is centred",
        "ok": abs(off) <= 1.5,
        "detail": f"{abs(off):.1f}% away from the middle of the box." if abs(off) > 0.05 else "Exactly in the middle.",
    })
    pt = report["size"] / (report["image_w"] / 11.69) * 72
    checks.append({
        "label": "Text is easy to read",
        "ok": pt >= 12,
        "detail": f"About {pt:.0f} pt when printed on A4." + ("" if pt >= 12 else " That is small. Make the box bigger or shorten the text."),
    })
    checks.append({
        "label": "Same size on every certificate",
        "ok": True,
        "detail": "One text size is used for all of them, chosen so the longest name fits.",
    })
    checks.append({
        "label": "Not too many lines",
        "ok": report["lines"] <= 7,
        "detail": f"{report['lines']} line{'s' if report['lines'] != 1 else ''}.",
    })
    hit = report["id_hits_text"] or report["qr_hits_text"]
    checks.append({
        "label": "Certificate ID and square code are clear of the text",
        "ok": not hit,
        "detail": "No overlap." if not hit else "The ID or square code touches your text box. Move the box or change the square code position.",
    })
    return checks


def save_pdf(img, path):
    img.save(path, "PDF", resolution=300.0, quality=97, subsampling=0)


def pick_samples(rows):
    """Shortest name, longest name, and one winner (if any), without repeats."""
    if not rows:
        return []
    by_len = sorted(rows, key=lambda r: len(r["name"]))
    picks = [by_len[0], by_len[-1]]
    winner = next((r for r in rows if r["kind"] == "winner"), None)
    if winner:
        picks.append(winner)
    out, seen = [], set()
    for r in picks:
        if r["usn"] not in seen:
            seen.add(r["usn"])
            out.append(r)
    return out

