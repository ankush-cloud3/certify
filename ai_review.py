"""Optional second opinion on the 3 sample certificates. It only WARNS. It never edits anything."""
import base64
import json
import re

PROMPT = (
    "You are checking a certificate that was made by software. The recipient text in the middle was added by code "
    "on top of a finished design. Look only at layout quality: is the added text centred in its space, readable, "
    "in a size and font that match the design, and clear of logos, signatures, the certificate ID box and the QR code? "
    "Do not judge the design itself. Reply with ONLY JSON: "
    '{"ok": true|false, "note": "one short plain sentence"}.'
)


def review(paths, api_key, model):
    """Returns a list of {'ok': bool, 'note': str}, one per path, or None when the check is off or fails."""
    if not api_key or not paths:
        return None
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key, timeout=40)
        out = []
        for p in paths:
            with open(p, "rb") as fh:
                data = base64.standard_b64encode(fh.read()).decode()
            msg = client.messages.create(
                model=model, max_tokens=200,
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
                    {"type": "text", "text": PROMPT}]}])
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            m = re.search(r"\{.*\}", text, re.S)
            parsed = json.loads(m.group(0)) if m else {}
            out.append({"ok": bool(parsed.get("ok", True)), "note": str(parsed.get("note", ""))[:240]})
        return out
    except Exception:
        return None
