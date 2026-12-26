"""Tiny MySQL helpers. One connection per web request; the certificate worker opens its own."""
import pymysql
from flask import g
from pymysql.cursors import DictCursor

from app.config import Config


def _connect(cfg):
    return pymysql.connect(
        host=cfg["DB_HOST"], port=cfg["DB_PORT"], user=cfg["DB_USER"], password=cfg["DB_PASSWORD"],
        database=cfg["DB_NAME"], charset="utf8mb4", cursorclass=DictCursor, autocommit=True)


def connect_plain(cfg):
    """A standalone connection for background threads (cfg is dict(app.config))."""
    return _connect(cfg)


def get_db():
    if "db" not in g:
        g.db = _connect({k: getattr(Config, k) for k in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")})
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def one(sql, args=()):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def all(sql, args=()):  # noqa: A001 - short on purpose
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return list(cur.fetchall())


def run(sql, args=()):
    """Runs an INSERT/UPDATE/DELETE and returns the new row id (if any)."""
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.lastrowid
