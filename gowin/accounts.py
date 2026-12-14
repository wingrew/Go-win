"""Local account store. Results are keyed by (match, account), including draws."""

from contextlib import contextmanager, closing
from hashlib import pbkdf2_hmac
import hmac
import os
from pathlib import Path
import re
import sqlite3
from .board import GameError


class Accounts:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("GOWIN_DB") or Path.home() / ".gowin" / "players.sqlite3")

    @contextmanager
    def connect(self):
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=10)) as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, digest BLOB);
                    CREATE TABLE IF NOT EXISTS results(match TEXT, name TEXT, won INTEGER,
                                                       PRIMARY KEY(match, name));
                    CREATE TABLE IF NOT EXISTS recordings(match TEXT PRIMARY KEY, game TEXT, body BLOB);
                    CREATE TABLE IF NOT EXISTS owners(match TEXT, name TEXT, PRIMARY KEY(match, name));
                """)
                with db:
                    yield db
        except (OSError, sqlite3.Error) as error:
            raise GameError("无法访问本地账号库。") from error

    def authenticate(self, name, password, register=False):
        if not isinstance(name, str) or not re.fullmatch(r"[\w.-]{1,32}", name):
            raise GameError("用户名限 1–32 个文字、数字、点、下划线或连字符。")
        if not isinstance(password, str) or not 1 <= len(password) <= 256:
            raise GameError("请输入 1–256 字符的密码。")
        with self.connect() as db:
            if register:
                salt = os.urandom(16)
                digest = pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
                try:
                    db.execute("INSERT INTO users VALUES(?,?,?)", (name, salt, digest))
                except sqlite3.IntegrityError as e:
                    raise GameError("用户名已注册。") from e
                return
            row = db.execute("SELECT salt,digest FROM users WHERE name=?", (name,)).fetchone()
            if row is None or not hmac.compare_digest(row[1], pbkdf2_hmac("sha256", password.encode(), row[0], 200_000)):
                raise GameError("用户名或密码错误。")

    def stats(self, name):
        with self.connect() as db:
            return db.execute("SELECT COUNT(*), COALESCE(SUM(won),0) FROM results WHERE name=?", (name,)).fetchone()

    def result(self, match):
        with self.connect() as db:
            for side, player in enumerate(match.players, 1):
                if not player.name:
                    continue
                if match.game.outcome is None:
                    db.execute("DELETE FROM results WHERE match=? AND name=?", (match.key, player.name))
                else:
                    db.execute("INSERT OR REPLACE INTO results VALUES(?,?,?)",
                               (match.key, player.name, int(match.game.outcome.winner == side)))

    def remember(self, match, payload):
        with self.connect() as db:
            owners = {row[0] for row in db.execute("SELECT name FROM owners WHERE match=?", (match.key,))}
            expected = {p.name for p in match.players if p.name}
            if owners and expected != owners:
                raise GameError("该录像编号已关联其他对局账号。")
            db.execute("INSERT OR REPLACE INTO recordings VALUES(?,?,?)",
                       (match.key, match.game.rules.label, payload))
            db.execute("DELETE FROM owners WHERE match=?", (match.key,))
            db.executemany("INSERT INTO owners VALUES(?,?)",
                           [(match.key, p.name) for p in match.players if p.name])

    def library(self, names):
        with self.connect() as db:
            return [dict(id=k, label=label) for k,label in db.execute("""
                SELECT r.match,r.game FROM recordings r WHERE EXISTS
                  (SELECT 1 FROM owners o WHERE o.match=r.match AND o.name IN (?,?))
                ORDER BY r.rowid DESC
            """, names)]

    def recording(self, key, names):
        if not isinstance(key, str):
            raise GameError("无效的录像编号。")
        with self.connect() as db:
            row = db.execute("""SELECT body FROM recordings r WHERE match=? AND EXISTS
                (SELECT 1 FROM owners o WHERE o.match=r.match AND o.name IN (?,?))""",
                             (key, *names)).fetchone()
            if row is None:
                raise GameError("当前登录账号没有这份录像。")
            return row[0]
