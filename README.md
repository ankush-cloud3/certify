# Certify

Club heads upload an attendee sheet and an approved certificate design. The site makes one PDF per person (named after them) with a unique certificate ID and a QR code, and anyone can check an ID on the home page without signing in.

Certificate ID: `BMS` + 2-letter club code + 2-digit year + 8 random characters, for example `BMSPT26h45s9pk7`.

## Run it on your laptop

1. Install Python 3.10+ and MySQL 8 (or MariaDB).
2. In MySQL, create the database and user:
   ```sql
   CREATE DATABASE certify CHARACTER SET utf8mb4;
   CREATE USER 'certify'@'localhost' IDENTIFIED BY 'certify_pass';
   GRANT ALL ON certify.* TO 'certify'@'localhost';
   ```
3. In this folder:
   ```
   python -m venv venv
   venv\Scripts\activate          (Mac/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   copy .env.example .env         (Mac/Linux: cp .env.example .env)
   ```
   Open `.env` and set `SECRET_KEY` to a long random string. Change the DB password if you changed it above.
4. Create the tables, a club and a club head:
   ```
   python manage.py init-db
   python manage.py add-club "PROTOCOL" PT
   python manage.py add-head head@bmsce.ac.in PT "Head Name"
   ```
   The 2-letter club code is fixed here, once, and is refused if another club already has it. Other `manage.py` commands: `list`, `reset-password`, `deactivate`, `activate`.
5. Start it: `python app.py`, then open http://localhost:5000

## Using it

1. Sign in, create an event.
2. Upload the attendee sheet (Name, USN, Email, Type, Position). Duplicate or empty USNs are flagged. A sample is on the event page.
3. Upload an approved PNG, JPG or PDF. The designer scans for edges and suggests positions, type and colours. Select a layer on the certificate or in the list. Drag its outline to move it and its lower-right handle to resize. Text sizes are relative to a 1,000-unit long edge and shrink per recipient. Use {name}, {usn}, {event}, {club}, {date} and {position}. A blank winner override inherits the main text. Save before previewing. Export a template to reuse the layers on a different blueprint. Template files include any uploaded logos and signatures, so keep them private.
4. Optional: paste a Google Drive folder link.
5. Preview three samples, approve, and the certificates are made. Download the ZIP or share the Drive folder.

## Certificate designer

Install the updated requirements in the existing virtual environment. No database migration or AI key is required. Back up the uploads directory with the database. Each saved design lives in its event folder as layout.json. Existing single-box drafts keep their original rendering until saved in the new editor. Replacing a blueprint clears the saved layout.

Automatic placement is a suggestion. Smooth artwork, gradients and textured backgrounds can fool edge detection. Check the proof, including any rotated layers and QR codes, before issuing certificates. The editor previews the selected recipient. Batch preview checks text fit across all rows and shows detailed layout warnings for samples. Local tests use temporary event files and mocked database calls. Run them with python -m unittest -v.

## Google Drive (optional)

Create an OAuth client (type: Web application) in Google Cloud Console, enable the Drive API, and add `PUBLIC_URL/drive/callback` as a redirect URI. Put the client ID and secret in `.env`. Each club head clicks "Connect Google Drive" once on the dashboard. The site asks for full Drive access because it must write into a folder you already own. While the Google app is in testing mode, add club heads as test users.

## Local design suggestions

Design with local AI and Suggest with local AI use the installed qwen3.5:0.8b model via Ollama on 127.0.0.1:11434. Local mode uses no cloud credentials. Only the event title and brief go to the local model. The renderer handles colour matching, artwork and attendee data. The last 48 model responses are cached per process. If Ollama is unavailable the editor labels its rule-based suggestions. Signed previews expire after 24 hours.

## Putting it online

Use HTTPS and set `PUBLIC_URL=https://your-domain`. Run with one worker so progress tracking stays in memory:
`gunicorn -w 1 --threads 8 wsgi:app`. Back up the database and the `generated/` folder. Never share `.env`.

## What the site does not do in v1

It cannot prove the principal approved the design or that the listed people attended. That is the club head's responsibility. A teacher must compare the name on the paper with the name shown on the check page.


## Optional Gemini provider

Local mode is the default. For Gemini use a Google AI Studio project with billing disabled. The app cannot determine the billing status of a key. Add the following variables to the server environment or local .env and restart Flask. Leave the flag at 0 until you have confirmed the project is unbilled.

```
GEMINI_API_KEY=
GEMINI_FREE_TIER_ONLY=0
```

Set the flag to 1 only for an unbilled project. Restart Flask with normal outbound HTTPS access. Suggest a design and Suggest formatting automatically combine local recommendations with Gemini when enabled. Only the event title, brief and optional background colour are sent. Successful Gemini results are cached per process. A provider error returns local suggestions and pauses new Gemini requests for one minute. Anthropic is disabled because its API is metered.
