<div align="center">

# 🎓 Certify

### Design once. Issue to everyone. Verify in seconds.

Event certificates made for college clubs.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Web%20app-202938?logo=flask)
![MySQL](https://img.shields.io/badge/MySQL-8-4479A1?logo=mysql&logoColor=white)

[Why](#-why-certify) · [How it works](#-how-it-works) · [Features](#-features) · [Quick start](#-quick-start) · [Integrations](#-optional-integrations) · [Deployment](#-deployment)

<img width="900" alt="Certify home page" src="https://github.com/user-attachments/assets/c172f7a1-ea2f-47e2-9a43-0ef9f5fb0569" />

</div>

---

## 💡 Why Certify?

After a club event, students often need their certificates quickly, for example to claim attendance for missed classes. Preparing them one by one is slow and mistakes slip in easily.

Certify turns one attendee list and one design into a personalised PDF for every recipient, each with its own ID that anyone can check.

---

## 🔄 How it works

### 1️⃣ Create an event

Add a name, date and cover picture. All your events sit together on one dashboard.

<p align="center">
  <img width="48%" alt="Organizer dashboard" src="docs/images/dashboard.png" />&nbsp;&nbsp;<img width="30%" alt="Create event form" src="docs/images/create.png" />
</p>

### 2️⃣ Upload the attendee list

<img align="right" width="360" alt="Sample attendee list" src="docs/images/sample_attendees.png" />

Use a CSV or Excel file. The [sample CSV](static/sample-attendees.csv) shows the expected columns.

<br clear="both" />

### 3️⃣ Design and issue

Pick a template or upload your own design. Add fields that change for each person: `{name}`, `{usn}`, `{event}`, `{club}`, `{date}` and `{position}`. Preview, approve and generate.

<p align="center">
  <img width="48%" alt="Certificate template library" src="docs/images/design.png" />&nbsp;&nbsp;<img width="48%" alt="Issued certificates" src="docs/images/event.png" />
</p>

### 4️⃣ Share the certificates

<img align="right" width="360" alt="Illustration of certificate PDFs in a folder" src="docs/images/certificates_folder.png" />

Download single PDFs or a ZIP, or save them to Google Drive.

<sub>Folder picture is an illustration.</sub>

<br clear="both" />

### 5️⃣ Verify

<img align="right" width="360" alt="Verified certificate record" src="docs/images/result.png" />

Scan the QR code or enter the ID. The result shows the recipient, award, event and issuing club, with a blue **Verified** seal for valid certificates.

<br clear="both" />

### 🔑 Anatomy of a certificate ID

<p align="center"><img width="600" alt="Certificate lookup and ID breakdown" src="docs/images/verify.png" /></p>

Example: `XXXPT26h45s9pk7` (15 characters with a three-letter college code)

| `XXX` | `PT` | `26` | `h45s9pk7` |
| :---: | :---: | :---: | :---: |
| College code | Club code | Year | Unique to the student |

The random part never uses `0`, `o`, `1`, `l` or `i`, so IDs are easy to type.

---

## ✨ Features

| | Feature | What you get |
| --- | --- | --- |
| 📋 | **Bulk issue** | One PDF per person from a single list |
| 🎨 | **Flexible design** | Use a template or upload a PNG, JPEG or PDF design |
| 🖱️ | **Place anything** | Position text, logos, signatures and a QR code |
| 🔍 | **Preview first** | Check fit and contrast before approving |
| ♻️ | **Reusable templates** | Use a saved design for the next event |
| ✅ | **Public verification** | No sign-in needed |
| 📦 | **Easy download** | Single PDFs or everything as a ZIP |

---

## 🚀 Quick start

**You need:** [Python 3.10+](https://www.python.org/downloads/) and [MySQL 8](https://dev.mysql.com/downloads/mysql/) or MariaDB.

**1. Install** (Windows PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

> On macOS or Linux, use `venv/bin/python` in place of `.\venv\Scripts\python.exe`, and `cp .env.example .env`.

**2. Configure.** Create a MySQL database and user. Then set `DB_NAME`, `DB_USER`, `DB_PASSWORD` and `SECRET_KEY` in `.env`, using [.env.example](.env.example) as a guide.

**3. Set up tables and an organizer account.** The last command asks for a password.

```powershell
.\venv\Scripts\python.exe -m app.admin init-db
.\venv\Scripts\python.exe -m app.admin add-club "Sample Club" SC
.\venv\Scripts\python.exe -m app.admin add-head organizer@example.invalid SC "Sample Organizer"
```

**4. Run**

```powershell
.\venv\Scripts\python.exe -m app
```

Open [localhost:5000](http://localhost:5000/) 🎉

---

## 🔌 Optional integrations

Certificate generation and verification work without any cloud service.

<details>
<summary><b>🖥️ Local design suggestions (Ollama)</b></summary>

Install [Ollama](https://ollama.com/), run `ollama pull qwen3.5:0.8b` and leave Ollama running. If it is unavailable, Certify still suggests layouts using built-in rules.
</details>

<details>
<summary><b>✨ Gemini suggestions</b></summary>

In an unbilled [Google AI Studio project](https://aistudio.google.com/apikey), set `GEMINI_API_KEY` and `GEMINI_FREE_TIER_ONLY=1`. Gemini is disabled by default. This setting is a local opt-in and cannot check the project's billing status.

Certify combines Gemini suggestions with local ones and falls back to local ones on errors. Only the event title, design brief and optional background colour are sent to Gemini.
</details>

<details>
<summary><b>📁 Google Drive</b></summary>

Enable the [Drive API](https://developers.google.com/workspace/drive/api/guides/about-sdk) and create a web OAuth client. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Register your public URL followed by `/drive/callback` as the redirect URI, then connect Drive from the organizer dashboard.
</details>

---

## 🗂️ Project layout

| Path | Purpose |
| --- | --- |
| [`app/`](app/) | Flask routes, rendering, layout engine, design suggestions, database schema and integrations |
| [`templates/`](templates/), [`static/`](static/) | Page templates, styles, scripts, fonts and images |
| [`tests/`](tests/) | Tests for generation, suggestions and public pages |
| [`app/__main__.py`](app/__main__.py) | Development server |
| [`app/admin.py`](app/admin.py) | Admin command line tool |
| [`app/wsgi.py`](app/wsgi.py) | Production entry point |
| `uploads/`, `generated/` | Event inputs and generated certificates |

---

## 🧪 Tests

With the virtual environment active, run from the project root:

```sh
python -m unittest discover -v
```

The tests use temporary files and mock the database and cloud calls.

---

## 🌐 Deployment

- Serve the site over HTTPS and set `PUBLIC_URL` to that address so QR links work.
- On Linux, run `gunicorn -w 1 --threads 8 app.wsgi:app`. Use **one worker**, because generation progress is held in memory.
- Back up the database, `uploads/` and `generated/` together.
