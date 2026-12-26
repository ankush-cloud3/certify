"""Google Drive: each club head connects their own Google account once; the site then uploads
the finished PDFs into the folder whose link they pasted."""
import re

from app.config import Config

SCOPES = ["https://www.googleapis.com/auth/drive"]


def configured():
    return bool(Config.GOOGLE_CLIENT_ID and Config.GOOGLE_CLIENT_SECRET)


def _client_config(redirect_uri):
    return {"web": {
        "client_id": Config.GOOGLE_CLIENT_ID, "client_secret": Config.GOOGLE_CLIENT_SECRET,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": [redirect_uri]}}


def make_flow(redirect_uri, state=None):
    from google_auth_oauthlib.flow import Flow
    return Flow.from_client_config(_client_config(redirect_uri), scopes=SCOPES, state=state, redirect_uri=redirect_uri)


def service(refresh_token):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=refresh_token, token_uri="https://oauth2.googleapis.com/token",
                        client_id=Config.GOOGLE_CLIENT_ID, client_secret=Config.GOOGLE_CLIENT_SECRET, scopes=SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def folder_id_from_url(url):
    m = re.search(r"/folders/([A-Za-z0-9_-]{10,})", url) or re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", url)
    return m.group(1) if m else None


def check_folder(svc, folder_id):
    from googleapiclient.errors import HttpError
    try:
        f = svc.files().get(fileId=folder_id, fields="id,name,mimeType,capabilities(canAddChildren)",
                            supportsAllDrives=True).execute()
    except HttpError as exc:
        if exc.resp.status in (403, 404):
            raise ValueError("That folder was not found in your Google Drive, or your account cannot open it.")
        raise
    if f.get("mimeType") != "application/vnd.google-apps.folder":
        raise ValueError("That link is a file, not a folder. Open the folder itself and copy its address.")
    if not f.get("capabilities", {}).get("canAddChildren", False):
        raise ValueError("Your Google account can only view this folder. Choose a folder where you can add files.")
    return f["name"]


def upload_pdf(svc, folder_id, path, filename):
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(path, mimetype="application/pdf", resumable=False)
    f = svc.files().create(body={"name": filename, "parents": [folder_id]}, media_body=media,
                           fields="id,webViewLink", supportsAllDrives=True).execute()
    return f["id"], f.get("webViewLink")
