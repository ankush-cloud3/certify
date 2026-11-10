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
3. Upload the approved design (PNG, JPG or PDF) and draw the text box on it. Write the participant and winner texts using `{name} {usn} {event} {club} {date} {position}`.
4. Optional: paste a Google Drive folder link.
5. Preview three samples, approve, and the certificates are made. Download the ZIP or share the Drive folder.

## Google Drive (optional)

Create an OAuth client (type: Web application) in Google Cloud Console, enable the Drive API, and add `PUBLIC_URL/drive/callback` as a redirect URI. Put the client ID and secret in `.env`. Each club head clicks "Connect Google Drive" once on the dashboard. The site asks for full Drive access because it must write into a folder you already own. While the Google app is in testing mode, add club heads as test users.

## AI look at the samples (optional)

Set `ANTHROPIC_API_KEY` in `.env`. The three sample certificates are sent to the model, which only returns a warning such as "name is too close to the edge". It never edits a certificate. Without a key, the built-in measurements (inside the box, centred, readable size, no overlap) still run.

## Putting it online

Use HTTPS and set `PUBLIC_URL=https://your-domain`. Run with one worker so progress tracking stays in memory:
`gunicorn -w 1 --threads 8 wsgi:app`. Back up the database and the `generated/` folder. Never share `.env`.

## What the site does not do in v1

It cannot prove the principal approved the design or that the listed people attended. That is the club head's responsibility. A teacher must compare the name on the paper with the name shown on the check page.
