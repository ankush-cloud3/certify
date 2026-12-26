"""Admin tool for the website owner. Club heads cannot sign themselves up; you add them here.

  python -m app.admin init-db
  python -m app.admin add-club "Sample Club" SC
  python -m app.admin add-head organizer@example.invalid SC "Sample Organizer"        (asks for a password)
  python -m app.admin reset-password organizer@example.invalid
  python -m app.admin deactivate organizer@example.invalid   |  activate organizer@example.invalid
  python -m app.admin list
"""
import getpass
import os
import re
import sys

import pymysql
from werkzeug.security import generate_password_hash

from app.config import Config


def conn(with_db=True):
    return pymysql.connect(host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER, password=Config.DB_PASSWORD,
                           database=Config.DB_NAME if with_db else None, charset="utf8mb4",
                           cursorclass=pymysql.cursors.DictCursor, autocommit=True)


def init_db():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    sql = open(path, encoding="utf-8").read()
    c = conn()
    with c.cursor() as cur:
        for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
            cur.execute(stmt)
    print("Tables are ready.")


def ask_password(given=None):
    if given:
        return given
    while True:
        a, b = getpass.getpass("Password (min 8 characters): "), getpass.getpass("Again: ")
        if a == b and len(a) >= 8:
            return a
        print("They did not match or were too short. Try again.")


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd == "init-db":
        init_db()
    elif cmd == "add-club" and len(args) == 2:
        name, code = args[0].strip(), args[1].strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2}", code):
            print("The club code must be exactly 2 letters or digits, like PT.")
            return 1
        with conn().cursor() as cur:
            cur.execute("INSERT INTO clubs (name, code) VALUES (%s,%s)", (name, code))
        print(f"Club '{name}' added with code {code}.")
    elif cmd == "add-head" and len(args) >= 2:
        email, code = args[0].strip().lower(), args[1].strip().upper()
        full = args[2] if len(args) > 2 else None
        pw = ask_password(os.getenv("HEAD_PASSWORD"))
        with conn().cursor() as cur:
            cur.execute("SELECT id FROM clubs WHERE code=%s", (code,))
            club = cur.fetchone()
            if not club:
                print(f"No club has code {code}. Add the club first.")
                return 1
            cur.execute("INSERT INTO club_heads (club_id, email, full_name, password_hash) VALUES (%s,%s,%s,%s)",
                        (club["id"], email, full, generate_password_hash(pw)))
        print(f"Club head {email} added.")
    elif cmd == "reset-password" and len(args) == 1:
        pw = ask_password(os.getenv("HEAD_PASSWORD"))
        with conn().cursor() as cur:
            n = cur.execute("UPDATE club_heads SET password_hash=%s WHERE email=%s",
                            (generate_password_hash(pw), args[0].lower()))
        print("Password changed." if n else "No such account.")
    elif cmd in ("deactivate", "activate") and len(args) == 1:
        with conn().cursor() as cur:
            n = cur.execute("UPDATE club_heads SET is_active=%s WHERE email=%s", (1 if cmd == "activate" else 0, args[0].lower()))
        print("Done." if n else "No such account.")
    elif cmd == "list":
        with conn().cursor() as cur:
            cur.execute("SELECT c.code, c.name, h.email, h.is_active FROM clubs c LEFT JOIN club_heads h ON h.club_id=c.id ORDER BY c.code")
            for r in cur.fetchall():
                print(f"{r['code']}  {r['name']:<28} {r['email'] or '-':<34} {'active' if r['is_active'] else 'off' if r['email'] else ''}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
