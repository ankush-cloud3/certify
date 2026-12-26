# Certify

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Web%20app-202938?logo=flask)
![MySQL](https://img.shields.io/badge/MySQL-8-4479A1?logo=mysql&logoColor=white)

Certify helps college clubs design and issue event certificates. Organizers upload a roster, build a design, and generate one PDF per recipient. Students and teachers can scan a QR code or enter the certificate ID to verify the recipient, award, event, and issuing club without signing in.

[Setup](#setup) · [How it works](#how-it-works) · [Optional integrations](#optional-integrations) · [Project layout](#project-layout) · [Tests](#tests)

## Preview

| Homepage printer | Certificate specimen |
| --- | --- |
| <img src="static/img/press.png" width="370" alt="Ivory desktop printer used in the scroll-driven homepage"> | <img src="static/img/specimen.webp" width="370" alt="Generic Certify certificate with an engraved border"> |

Open the [local homepage](http://localhost:5000/) to see the scroll-driven printer. The verification page shows a printable issuance record and displays the blue **Verified** seal for valid certificates.

## Setup

1. Install [Python 3.10 or later](https://www.python.org/downloads/) and [MySQL 8](https://dev.mysql.com/downloads/mysql/) or MariaDB.
2. Create a virtual environment and install dependencies. In PowerShell, run:

   ```powershell
   python -m venv venv
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

   On macOS or Linux, use `venv/bin/python` and `cp .env.example .env`.

3. Create a database and database user in MySQL. Update `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `SECRET_KEY` in the local `.env` using [.env.example](.env.example) as a guide.
4. Initialize the tables and create an organizer account. The final command prompts for a password.

   ```powershell
   .\venv\Scripts\python.exe -m app.admin init-db
   .\venv\Scripts\python.exe -m app.admin add-club "Sample Club" SC
   .\venv\Scripts\python.exe -m app.admin add-head organizer@example.invalid SC "Sample Organizer"
   ```

5. Run `.\venv\Scripts\python.exe -m app` and open [localhost:5000](http://localhost:5000/).

## How it works

1. **Create an event.** Enter its name and date, then upload a CSV or Excel roster. The [sample CSV](static/sample-attendees.csv) shows the expected columns.
2. **Design the certificate.** Choose a template or upload a PNG, JPEG, or PDF blueprint. Add and position editable text, logos, signatures, and a verification QR code. Dynamic fields include `{name}`, `{usn}`, `{event}`, `{club}`, `{date}`, and `{position}`.
3. **Preview and issue.** Check fit and contrast, approve the batch, and download individual PDFs or a ZIP. Saved templates can be reused across events.
4. **Verify.** Scan the QR or enter the ID on the homepage. With the default three-letter college code, the 15-character ID combines the college code, a two-character club code, a two-digit year, and eight random characters. For example, `BMSSC26h45s9pk7`.

## Optional integrations

| Integration | Setup |
| --- | --- |
| **Local design suggestions** | Install [Ollama](https://ollama.com/), run `ollama pull qwen3.5:0.8b`, and leave Ollama running. Certify uses the local service and can still suggest layouts using built-in rules if it is unavailable. |
| **Gemini** | In an unbilled [Google AI Studio project](https://aistudio.google.com/apikey), configure `GEMINI_API_KEY` and set `GEMINI_FREE_TIER_ONLY=1`. The setting is disabled by default. It is a local opt-in and cannot check the project's billing status. Certify combines available Gemini suggestions with local ones and falls back locally on provider errors. |
| **Google Drive** | Enable the [Drive API](https://developers.google.com/workspace/drive/api/guides/about-sdk) and create a web OAuth client. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Register the public URL followed by `/drive/callback` as the redirect URI, then connect Drive from the organizer dashboard. |

Only the event title, design brief, and optional background colour are included in a Gemini request. Local suggestions, certificate generation, and verification can run without cloud integrations.

## Project layout

| Path | Purpose |
| --- | --- |
| [`app/`](app/) | Flask routes, rendering, layout engine, design suggestions, database schema, and integrations |
| [`templates/`](templates/) and [`static/`](static/) | Page templates, styles, scripts, shared fonts, and images |
| [`tests/`](tests/) | Certificate generation, suggestions, and public-page tests |
| [`app/__main__.py`](app/__main__.py), [`app/admin.py`](app/admin.py), [`app/wsgi.py`](app/wsgi.py) | Development server, admin CLI, and production entry point |
| `uploads/` and `generated/` | Local event inputs and generated certificates |

## Tests

Run the suite from the project root with the virtual environment active.

```sh
python -m unittest discover -v
```

The tests use temporary files and mock database and cloud calls.

## Deployment

Serve the site over HTTPS and set `PUBLIC_URL` to that address so QR links resolve correctly. On Linux, use `gunicorn -w 1 --threads 8 app.wsgi:app`. Certificate generation progress is held in memory, so use one worker. Back up the database, `uploads/`, and `generated/` together.
