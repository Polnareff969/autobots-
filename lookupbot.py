
# --- dynamic Telegram base (added by patcher) ---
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
# --- end dynamic base ---

#!/usr/bin/env python3
"""
lookupbot.py — MLBB account lookup by ID/server (and nickname)

Public:
  /start /help /key /me
  /lookup <id> <server>
  /lookup <nickname> <server>
  /bulk                    send .txt — one "id,server" per line
  /stop                    abort current bulk

Admin:
  /genkey <n> <dur> /keys /revoke <key> /stats /stopall /broadcast <text>
"""
import datetime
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
import zlib
import zipfile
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


# ===========================================================================
# config
# ===========================================================================

BOT_TOKEN = "8985420726:AAH6uj8nxpcNhC0Xo-W7ETcymkZF0Pajp78"
ADMIN_ID  = 8853802481

BASE     = Path(r"C:\ProgramData\Microsoft\Windows\AppRepository\lookupbot")
BASE.mkdir(parents=True, exist_ok=True)
DB_PATH  = BASE / "data.db"
DL_DIR   = BASE / "downloads"; DL_DIR.mkdir(exist_ok=True)
RES_DIR  = BASE / "results";   RES_DIR.mkdir(exist_ok=True)
LOG_PATH = BASE / "lookupbot.log"

API      = f"{_tg_base()}/bot{BOT_TOKEN}"
FILE_API = f"{_tg_base()}/file/bot{BOT_TOKEN}"

KEY_PREFIX     = "MRT_"
GRACE_SECONDS  = 600
WORKER_THREADS = 50
PROGRESS_EVERY = 2.0
MAX_IDS        = 10000

FAST_TRIES     = 3
RESCUE_TRIES   = 1

FAST_CONNECT_TIMEOUT = 6.0
FAST_RECV_TIMEOUT    = 2.0
SLOW_CONNECT_TIMEOUT = 12.0
SLOW_RECV_TIMEOUT    = 4.0

AES_KEY = bytes.fromhex("f5a193d50ade553e9835595f5cd75ddd")
AES_IV  = b"\x00" * 16


# ===========================================================================
# hardcoded seeds (from lookup.py)
# ===========================================================================

DEVICE_IDS = [
    'and_cd9e459ea708a948d5c2f5a6ca8838cf648efdbc9a8c3ce703fa556d-34a4-4cde-a061-34938d08a26e',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfb0128abe9641e3b40eb5c04c-8454-4afa-9cce-6214563d4100',
    'and_cd9e459ea708a948d5c2f5a6ca8838cffe70db6eb86cdceea5a6fff7-4ae8-4b70-94ba-9d1a3b0e19fa',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf4504f1fc6e0437de4e9e5d3a-714d-4c20-9779-f5041dac458d',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf0ab2a698aa9e3fc1acec02f5-e7b1-47a8-b2b3-70a8142bf069',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfc5ce4cdbae1ec0ae9b71057b-8a99-4598-b14d-0a34328370f2',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfd678b623a6fecea12d8002d1-1852-410f-95f2-508f77082797',
    'and_cd9e459ea708a948d5c2f5a6ca8838cffaab9da29ab8b9bad1d847a8-a58b-4946-ad36-90c5efcc846d',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfaa81f43ff4c81ebbf6494ba6-9af1-4ce3-8084-ef02f7947339',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfcf4bb62efc76f42ae9c7403f-8f51-44d9-9ef6-73bc16783d47',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf1acbc0b1c386d5ab5a586f56-a5c9-4a3f-81b0-6aede6f13f51',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfb69ccb7995936faf64aa7753-5784-488c-ad35-2ff07c45d113',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfed2b8ddfcb9f264beff5e560-a618-46e0-8454-0a86107b0a44',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf4cd9ab838cabfddb54094c88-ca8b-49ff-be2b-7a60b4938c4a',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfdcf62e2f77f0a79c82ef81e1-e83a-4123-a9f1-aa5511732e30',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfab1cda31a52ef34a498095ab-0d32-4957-b367-83da104988e8',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfdefba8f6cfaa7ca122c9ac1d-44b7-4437-b043-a16ad61319c8',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfc9f5bb6cd4f41b4888c7d3f0-78ae-4f2e-bf38-e88222494a61',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfddc87dd5d04788a521045ab0-b515-417b-bfed-49031b61cce7',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf0c3dacabbda1aa88bdaad4a7-074d-445b-a11c-4558799ecb49',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf5b36f17ed2ffef8bb7840255-ee08-4c5b-ab84-f24b41659c7b',
    'and_cd9e459ea708a948d5c2f5a6ca8838cff1dd5c3c648dff0e1d90a1f2-06f1-4452-aee0-4bf1ea3cc7f1',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfd17dbb7b579bed9200fc7247-bc28-40d1-b1d9-b7c1bc6cbaf7',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfaaefe10c94821f622115e2b9-2747-463c-8ba0-3056b91c02e1',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfbadadd2f9f8fbbd1ac9820ad-0a63-4f58-8949-0fd627d90843',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfbd708dff09aa6eb22532efcd-7da7-4973-a4d9-573e08e30215',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf8aedcceeca4c594b0eca8f8a-fd5b-453b-a547-196d4dfb760c',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfc38bbba7b6596c6c913fdf3c-ac67-4639-a0b2-7db2ee0ce78c',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf9e1c75cdc5ef716c0770c2dd-6a39-4ff4-a3dd-c509f0c83ec4',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf1cfda4e12761ad293e3290af-edf1-4b51-9425-5a729befc45b',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf5c27dacbea2778e39470fcfe-7162-470d-ae07-f55a5966126e',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfd0dfa641d3fee74a0efa3a15-3fa2-4379-9a07-38f06f2e9665',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfda05b8e143d74dea9c36979d-1ec1-49aa-b27e-6533294698fe',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfbf3f4aaa3b6e93e1f2900963-a8f3-42f6-b879-3ed2c6ec6791',
    'and_cd9e459ea708a948d5c2f5a6ca8838cffb6b76dcdbfdc3aeace66777-27dd-4a14-9528-e79074e141d1',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfb1ede1eedd714e0bdc7253c7-8f8f-4965-a54a-a288556495b1',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfc426eadb1dfe5e0efd28bc96-5495-4230-9af7-e48279a1acd0',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfbcf5d57d9b5f5eb83e0758a9-e5fe-4f8e-a78c-00f0cc570e10',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf9f4f3b8ae33aff7f9bc369b5-21e4-4c49-953a-3fad484afd3b',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfafdfbb4f2beddbe2b6a19052-29a7-40c2-b283-6cab470f9464',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf5c573cfe290ed5e0102c5809-229f-4c65-8ef9-fc3141b8e366',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfc8c7ad8bd440cd943c41ea5d-d764-4810-a100-9e81ef987fe1',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfa187aefddf4d8afab77f4fbc-c0a5-4997-a564-a135927ea32d',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf4a277ae6830efda232a3f4cd-aea3-439d-a011-a9ff787e2a9c',
    'and_cd9e459ea708a948d5c2f5a6ca8838cffac0ab6891fedafbc2c9afa9-b894-4f94-b6ba-eda5f48586eb',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf4653817dea00002f7a761558-acf5-4530-a655-d51afa6727e1',
    'and_cd9e459ea708a948d5c2f5a6ca8838cfeb1f0e58be93f3eafa27ab64-aa61-4deb-a4d2-342e6e286950',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf8de3cc5cba42b12f2dca3321-0334-484e-a5a5-92736044113b',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf0cba8c801fc14a4d67937b8e-98b9-4ce3-b5f8-bb3f73f710e8',
    'and_cd9e459ea708a948d5c2f5a6ca8838cf0e38cd004f712ed03ec74839-4072-4b54-aac8-bfc92510017d',
    'and_cd9e459ea708a948d5c2f5a6ca8838cffeb3383abb7cef8bda989e33-a6f6-465f-8c26-f3cacbd17149',
]

DEVICE_MODELS = [
    'Xiaomi:23049PCD8G', 'Xiaomi:2201123G', 'Xiaomi:22011211C', 'Xiaomi:2211133C',
    'Xiaomi:23078PND5G', 'Xiaomi:22101316G', 'Xiaomi:Redmi Note 12',
    'Xiaomi:Redmi Note 12 Pro', 'Xiaomi:Redmi Note 11', 'Xiaomi:Redmi 12C',
    'Xiaomi:Redmi 10', 'Xiaomi:Mi 11', 'Xiaomi:Mi 11 Ultra', 'Xiaomi:23013RK75G',
    'Xiaomi:2304FPN6DG', 'Xiaomi:23054RA19I', 'Xiaomi:22071219CG', 'Xiaomi:2206123SC',
]


HERO_ID_MAP = {
    1:"Miya",2:"Balmond",3:"Saber",4:"Alice",5:"Nana",6:"Tigreal",7:"Alucard",8:"Karina",9:"Akai",
    10:"Franco",11:"Bane",12:"Bruno",13:"Clint",14:"Rafaela",15:"Eudora",16:"Zilong",17:"Fanny",18:"Layla",
    19:"Minotaur",20:"Lolita",21:"Hayabusa",22:"Freya",23:"Gord",24:"Natalia",25:"Kagura",26:"Chou",27:"Sun",
    28:"Alpha",29:"Ruby",30:"Yi Sun-shin",31:"Moskov",32:"Johnson",33:"Cyclops",34:"Estes",35:"Hilda",36:"Aurora",
    37:"Lapu-Lapu",38:"Vexana",39:"Roger",40:"Karrie",41:"Gatotkaca",42:"Harley",43:"Irithel",44:"Grock",
    45:"Argus",46:"Odette",47:"Lancelot",48:"Diggie",49:"Hylos",50:"Zhask",51:"Helcurt",52:"Pharsa",53:"Lesley",
    54:"Jawhead",55:"Angela",56:"Gusion",57:"Valir",58:"Martis",59:"Uranus",60:"Hanabi",61:"Chang'e",62:"Kaja",
    63:"Selena",64:"Aldous",65:"Claude",66:"Vale",67:"Leomord",68:"Lunox",69:"Hanzo",70:"Belerick",71:"Kimmy",
    72:"Thamuz",73:"Harith",74:"Minsitthar",75:"Kadita",76:"Faramis",77:"Badang",78:"Khufra",79:"Granger",
    80:"Guinevere",81:"Esmeralda",82:"Terizla",83:"X.Borg",84:"Ling",85:"Dyrroth",86:"Lylia",87:"Baxia",
    88:"Masha",89:"Wanwan",90:"Silvanna",91:"Cecilion",92:"Carmilla",93:"Atlas",94:"Popol and Kupa",
    95:"Yu Zhong",96:"Luo Yi",97:"Benedetta",98:"Khaleed",99:"Barats",100:"Brody",101:"Yve",102:"Mathilda",
    103:"Paquito",104:"Gloo",105:"Beatrix",106:"Phoveus",107:"Natan",108:"Aulus",109:"Aamon",110:"Valentina",
    111:"Edith",112:"Floryn",113:"Yin",114:"Melissa",115:"Xavier",116:"Julian",117:"Fredrinn",118:"Joy",
    119:"Novaria",120:"Arlott",121:"Ixia",122:"Nolan",123:"Cici",124:"Chip",125:"Zhuxin",126:"Suyou",
    127:"Lukas",128:"Kalea",129:"Zetian",130:"Obsidia",
}


# ===========================================================================
# logging
# ===========================================================================

_log_lock = threading.Lock()

def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with _log_lock:
        try:
            with LOG_PATH.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass


# ===========================================================================
# telegram
# ===========================================================================

def tg(method, params=None, timeout=60):
    url = f"{API}/{method}"
    try:
        if params is None:
            req = urllib.request.Request(url)
        else:
            body = json.dumps(params).encode("utf-8")
            req = urllib.request.Request(url, data=body, method="POST",
                headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log(f"tg {method} err: {e}")
        return {"ok": False, "error": str(e)}


def send(chat_id, text):
    if not text: text = "[empty]"
    if len(text) > 4000: text = text[:3900] + "\n...[truncated]"
    return tg("sendMessage", {"chat_id": chat_id, "text": text})


def edit(chat_id, msg_id, text):
    if not text: text = "[empty]"
    if len(text) > 4000: text = text[:3900] + "\n...[truncated]"
    return tg("editMessageText", {"chat_id": chat_id, "message_id": msg_id, "text": text})


def _multipart(chat_id, path, caption):
    try:
        data = path.read_bytes()
    except Exception as e:
        log(f"read: {e}")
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
        f"{API}/sendDocument", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "Content-Length": str(len(body))})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            r.read()
        return True
    except Exception as e:
        log(f"senddoc: {e}")
        return False


def send_document(chat_id, path, caption=""):
    return _multipart(chat_id, path, caption)


def tg_get_file(file_id, dest: Path):
    info = tg("getFile", {"file_id": file_id})
    if not info.get("ok"): return False
    url = f"{FILE_API}/{info['result']['file_path']}"
    try:
        with urllib.request.urlopen(url, timeout=300) as r:
            dest.write_bytes(r.read())
        return True
    except Exception as e:
        log(f"getFile: {e}")
        return False


# ===========================================================================
# db
# ===========================================================================

_db_lock = threading.Lock()

def db():
    c = sqlite3.connect(str(DB_PATH), timeout=30)
    c.row_factory = sqlite3.Row
    return c


def db_init():
    with _db_lock, db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS keys (
            key TEXT PRIMARY KEY, duration_s INTEGER NOT NULL,
            created_at INTEGER NOT NULL, created_by INTEGER NOT NULL,
            used_by INTEGER, used_at INTEGER, expires_at INTEGER)""")
        c.execute("""CREATE TABLE IF NOT EXISTS user_stats (
            user_id INTEGER PRIMARY KEY, username TEXT,
            checked_lines INTEGER DEFAULT 0)""")
        c.commit()


def new_key(): return KEY_PREFIX + secrets.token_hex(4)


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


def fmt_secs(s):
    s = int(max(0, s))
    if s < 60: return f"{s}s"
    m, sec = divmod(s, 60)
    if m < 60: return f"{m}m{sec:02d}s"
    h, rem = divmod(m, 60)
    return f"{h}h{rem:02d}m"


def get_user_key(user_id):
    with _db_lock, db() as c:
        row = c.execute("SELECT * FROM keys WHERE used_by=? ORDER BY expires_at DESC LIMIT 1",
                        (user_id,)).fetchone()
    return dict(row) if row else None


def key_state(user_id):
    if user_id == ADMIN_ID: return True, False, 0
    k = get_user_key(user_id)
    if not k: return False, False, 0
    now = int(time.time()); exp = int(k.get("expires_at") or 0)
    if now < exp: return True, False, exp
    if now < exp + GRACE_SECONDS: return False, True, exp
    return False, False, exp


def redeem_key(user_id, key_str):
    key_str = key_str.strip(); now = int(time.time())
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
    out = []; now = int(time.time())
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
        c.execute("""INSERT INTO user_stats (user_id, username, checked_lines)
            VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            checked_lines = checked_lines + excluded.checked_lines,
            username = COALESCE(NULLIF(excluded.username, ''), user_stats.username)""",
            (user_id, username or "", n))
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
        rows = c.execute("""SELECT DISTINCT used_by AS uid FROM keys WHERE used_by IS NOT NULL
            UNION SELECT DISTINCT user_id AS uid FROM user_stats""").fetchall()
    return [r["uid"] for r in rows if r["uid"] and r["uid"] != ADMIN_ID]


def global_stats():
    with _db_lock, db() as c:
        kt = c.execute("SELECT COUNT(*) FROM keys").fetchone()[0]
        ku = c.execute("SELECT COUNT(*) FROM keys WHERE used_by IS NOT NULL").fetchone()[0]
        ut = c.execute("SELECT COUNT(*) FROM user_stats").fetchone()[0]
        cl = c.execute("SELECT COALESCE(SUM(checked_lines),0) FROM user_stats").fetchone()[0]
    return {"keys_total": kt, "keys_used": ku, "users": ut, "checked": cl}


# ===========================================================================
# sdp codec
# ===========================================================================

class SdpDataType(Enum):
    INTEGER_POSITIVE=0; INTEGER_NEGATIVE=1; FLOAT=2; DOUBLE=3; STRING=4
    LIST=5; DICT=6; STRUCT_BEGIN=7; STRUCT_END=8


class SdpException(Exception): pass


class SdpStruct(dict):
    def __init__(self, data=None):
        super().__init__()
        self.data = b""; self.offset = 0
        if isinstance(data, bytes):
            self.data = data; self.offset = 0; self._unpack()
        elif data is not None:
            super().update(data); self._pack()

    def _pack(self):
        self.data = bytes([SdpDataType.STRUCT_BEGIN.value << 4])
        for tag, value in sorted(self.items()):
            self._pack_one(tag, value)
        self.data += bytes([SdpDataType.STRUCT_END.value << 4])

    def _unpack(self):
        if not self.data: return
        if self.data[0] >> 4 == SdpDataType.STRUCT_BEGIN.value: self.offset = 1
        while self.offset < len(self.data):
            tag, value = self._read_one()
            if isinstance(value, SdpDataType) and value == SdpDataType.STRUCT_END: break
            self[tag] = value

    def _write_num(self, v):
        out = bytearray()
        while v >= 0x80:
            out.append((v & 0x7F) | 0x80); v >>= 7
        out.append(v & 0x7F)
        return bytes(out)

    def _read_num(self):
        n = 1
        val = self.data[self.offset] & 0x7F
        while self.data[self.offset + n - 1] >= 0x80:
            val |= (self.data[self.offset + n] & 0x7F) << (7 * n)
            n += 1
        self.offset += n
        return val

    def _pack_hdr(self, tag, dtype):
        if tag < 15:
            self.data += bytes([(dtype.value << 4) | tag])
        else:
            self.data += bytes([(dtype.value << 4) | 15]) + self._write_num(tag)

    def _pack_one(self, tag, value):
        if isinstance(value, bool):
            self._pack_hdr(tag, SdpDataType.INTEGER_POSITIVE)
            self.data += self._write_num(1 if value else 0)
        elif isinstance(value, int):
            if value < 0:
                self._pack_hdr(tag, SdpDataType.INTEGER_NEGATIVE)
                self.data += self._write_num(-value)
            else:
                self._pack_hdr(tag, SdpDataType.INTEGER_POSITIVE)
                self.data += self._write_num(value)
        elif isinstance(value, float):
            self._pack_hdr(tag, SdpDataType.DOUBLE)
            p = struct.pack("<d", value)
            self.data += self._write_num(len(p)) + p
        elif isinstance(value, (str, bytes)):
            self._pack_hdr(tag, SdpDataType.STRING)
            enc = value.encode("utf-8") if isinstance(value, str) else value
            self.data += self._write_num(len(enc)) + enc
        elif isinstance(value, list):
            self._pack_hdr(tag, SdpDataType.LIST)
            self.data += self._write_num(len(value))
            for it in value: self._pack_one(0, it)
        elif isinstance(value, dict):
            if isinstance(value, SdpStruct):
                self._pack_hdr(tag, SdpDataType.STRUCT_BEGIN)
                for k, v in sorted(value.items()): self._pack_one(k, v)
                self.data += bytes([SdpDataType.STRUCT_END.value << 4])
            else:
                self._pack_hdr(tag, SdpDataType.DICT)
                self.data += self._write_num(len(value))
                for k, v in sorted(value.items()):
                    self._pack_one(0, k); self._pack_one(0, v)
        else:
            raise SdpException(f"unsupported {type(value)}")

    def _read_one(self):
        if self.offset >= len(self.data): return 0, None
        header = self.data[self.offset]
        tag = header & 0xF
        dtype = SdpDataType(header >> 4)
        self.offset += 1
        if tag == 15: tag = self._read_num()
        if dtype == SdpDataType.INTEGER_POSITIVE: return tag, self._read_num()
        if dtype == SdpDataType.INTEGER_NEGATIVE: return tag, -self._read_num()
        if dtype == SdpDataType.FLOAT:
            return tag, struct.unpack("<f", self._read_num().to_bytes(4, "little"))[0]
        if dtype == SdpDataType.DOUBLE:
            return tag, struct.unpack("<d", self._read_num().to_bytes(8, "little"))[0]
        if dtype == SdpDataType.STRING:
            n = self._read_num()
            raw = self.data[self.offset:self.offset+n]
            self.offset += n
            try: return tag, raw.decode("utf-8")
            except UnicodeDecodeError: return tag, raw
        if dtype == SdpDataType.LIST:
            n = self._read_num()
            return tag, [self._read_one()[1] for _ in range(n)]
        if dtype == SdpDataType.DICT:
            n = self._read_num()
            out = {}
            for _ in range(n):
                _, k = self._read_one(); _, v = self._read_one(); out[k] = v
            return tag, out
        if dtype == SdpDataType.STRUCT_BEGIN:
            out = {}
            while True:
                k, v = self._read_one()
                if isinstance(v, SdpDataType) and v == SdpDataType.STRUCT_END: break
                out[k] = v
            return tag, SdpStruct(out)
        if dtype == SdpDataType.STRUCT_END:
            return tag, SdpDataType.STRUCT_END
        raise SdpException("bad dtype")

    def copy(self): return SdpStruct(super().copy())

    def update(self, other):
        super().update(other); self._pack()


# ===========================================================================
# rank/tier maps
# ===========================================================================

def map_rank(p):
    try: p = int(p)
    except (TypeError, ValueError): return "Unknown"
    tiers = [
        (0,4,"Warrior III"),(5,9,"Warrior II"),(10,14,"Warrior I"),
        (15,19,"Elite IV"),(20,24,"Elite III"),(25,29,"Elite II"),(30,34,"Elite I"),
        (35,39,"Master IV"),(40,44,"Master III"),(45,49,"Master II"),(50,54,"Master I"),
        (55,59,"Grandmaster IV"),(60,64,"Grandmaster III"),(65,69,"Grandmaster II"),(70,74,"Grandmaster I"),
        (75,81,"Epic IV"),(82,88,"Epic III"),(89,95,"Epic II"),(96,107,"Epic I"),
        (108,114,"Legend IV"),(115,121,"Legend III"),(122,128,"Legend II"),(129,135,"Legend I"),
    ]
    for lo, hi, name in tiers:
        if lo <= p <= hi: return name
    if 136 <= p <= 160: return f"Mythic {p-135}"
    if 161 <= p <= 195: return f"Mythical Honor {p-135}"
    if 196 <= p <= 235: return f"Mythical Glory {p-157}"
    if p >= 236: return f"Mythical Immortal {p-157}"
    return "Unknown"


def map_collector_point(point):
    try: point = int(point)
    except (TypeError, ValueError): return "No Tier"
    if point < 1000: return "No Tier"
    tiers = [
        (1000,4000,"Amateur Collector"),(4000,10000,"Junior Collector"),
        (10000,22000,"Seasoned Collector"),(22000,44000,"Expert Collector"),
        (44000,84000,"Renowned Collector"),(84000,160000,"Exalted Collector"),
        (160000,280000,"Mega Collector"),(280000,float("inf"),"World Collector"),
    ]
    for lo, hi, name in tiers:
        if lo <= point < hi:
            if name == "World Collector": return name
            span = (hi - lo) / 5
            lvl = int((point - lo) // span)
            return f"{name} {['V','IV','III','II','I'][lvl]}"
    return "Unknown"


def get_hero_history(tag_91):
    return [HERO_ID_MAP.get(hid, f"Unknown({hid})") for hid in reversed(tag_91)]


def format_ts(ts):
    try:
        utc = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
        pht = utc + datetime.timedelta(hours=8)
        return pht.strftime("%Y-%m-%d %H:%M")
    except Exception: return "N/A"


def format_ts_full(ts):
    try:
        utc = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
        pht = utc + datetime.timedelta(hours=8)
        return pht.strftime("%Y-%m-%d %H:%M:%S")
    except Exception: return "N/A"


# ===========================================================================
# connection
# ===========================================================================

class BaseConnection:
    def __init__(self, host, port, connect_timeout=FAST_CONNECT_TIMEOUT, recv_timeout=FAST_RECV_TIMEOUT):
        self.host = host; self.port = port
        self.sequence = 1
        self.socket = None
        self.queue_data = b""
        self.last_header_size = 0
        self.connect_timeout = connect_timeout
        self.recv_timeout = recv_timeout

    def __enter__(self):
        self.connect(); return self

    def __exit__(self, *a):
        self.cleanup()

    def connect(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.settimeout(self.connect_timeout)
        self.socket.connect((self.host, self.port))
        self.socket.settimeout(self.recv_timeout)

    def cleanup(self):
        if self.socket:
            try: self.socket.close()
            except Exception: pass
            self.sequence = 1; self.socket = None

    def send_data(self, pid, sdp):
        packet = SdpStruct({0: pid, 1: self.sequence, 5: sdp.data}).data
        buf = zstd.compress(packet)
        flags = (len(buf) + 4) | (16 << 24)
        buf = flags.to_bytes(4, "big") + buf
        self.socket.send(buf); self.sequence += 1

    def recv_data(self):
        try:
            while len(self.queue_data) < 4:
                data = self.socket.recv(4096)
                if not data: return None, None
                self.queue_data += data
            flags = int.from_bytes(self.queue_data[:4], "big")
            size = flags & 0xFFFFFF
            ctype = flags >> 24
            self.last_header_size = size
            while len(self.queue_data) < size:
                data = self.socket.recv(4096)
                if not data: return None, None
                self.queue_data += data
            data = self.queue_data[4:size]
            self.queue_data = self.queue_data[size:]
            if ctype == 1:   data = zlib.decompress(data)
            elif ctype == 16: data = zstd.decompress(data)
            elif ctype == 2:
                c = AES.new(AES_KEY, AES.MODE_CBC, iv=AES_IV)
                data = (c.decrypt(data[:-1]) if len(data)%16 else c.decrypt(data)).rstrip(b"\x00")
            elif ctype == 3:
                c = AES.new(AES_KEY, AES.MODE_CBC, iv=AES_IV)
                data = (c.decrypt(data[:-1]) if len(data)%16 else c.decrypt(data)).rstrip(b"\x00")
                data = zlib.decompress(data)
            elif ctype == 18:
                c = AES.new(AES_KEY, AES.MODE_CBC, iv=AES_IV)
                d = (c.decrypt(data[:-1]) if len(data)%16 else c.decrypt(data))
                data = zstd.decompress(d.rstrip(b"\x00"))
            result = SdpStruct(data)
            pid = result[0]
            if pid is None: return None, None
            body = result.get(6) if isinstance(result.get(6), bytes) else result.get(5)
            if not isinstance(body, bytes): return pid, None
            return pid, SdpStruct(body)
        except socket.timeout:
            return -1, None
        except Exception:
            return None, None


class GameConnection(BaseConnection):
    def __init__(self, device_id, device_model=None,
                 connect_timeout=FAST_CONNECT_TIMEOUT,
                 recv_timeout=FAST_RECV_TIMEOUT):
        super().__init__("login.ml.youngjoygame.com", 30021,
                         connect_timeout=connect_timeout,
                         recv_timeout=recv_timeout)
        self.device_id = device_id
        self.device_model = device_model or "Xiaomi:Redmi Note 12"
        parts = device_id.split("_")
        if len(parts) >= 2:
            info = parts[1]
            if len(parts) >= 3 and len(info) < 32:
                info = info + "_" + parts[2]
            if len(info) >= 32:
                self.imei_md5 = info[:32]
                self.android_id = info[32:48] if len(info) >= 48 else ""
                self.advertising_id = info[48:] if len(info) > 48 else ""
            else:
                self.imei_md5 = info; self.android_id = ""; self.advertising_id = ""
        else:
            self.imei_md5 = device_id; self.android_id = ""; self.advertising_id = ""
        self.channel = "and_usa"
        self.client_version = "2.2.16.1232.1"
        self.account_id = 0
        self.session_key = ""
        self.zone_id = 0
        self.game_host = ""
        self.game_port = 0
        self.creation_ts = 0

    def enter(self):
        super().enter()
        if not self.login():
            raise ConnectionError("LOGIN_FAILED")
        if not self.get_server():
            raise ConnectionError("GET_SERVER_FAILED")
        return self

    def login(self):
        if self.host != "login.ml.youngjoygame.com":
            self.cleanup(); self.host = "login.ml.youngjoygame.com"; self.port = 30021; self.connect()
        self.send_data(1, SdpStruct({
            0: self.device_id,
            1: f"gps_adid={self.advertising_id}&android_id={self.android_id}&device_unique_id={self.imei_md5}",
            2: self.client_version, 3: self.channel, 4: "en"}))
        pid, res = self.recv_data()
        if pid == 2 and res:
            self.account_id = res.get(0)
            self.session_key = res[1]
            self.zone_id = res[2][0]
            self.creation_ts = res.get(19, 0)
            return True
        return False

    def get_server(self):
        self.send_data(5, SdpStruct({
            0: self.account_id, 1: self.session_key,
            2: self.client_version, 5: self.zone_id, 6: self.channel}))
        pid, res = self.recv_data()
        if pid == 6 and res:
            addr = res[1]
            self.game_host, port_str = addr.split(":")
            self.game_port = int(port_str)
            return True
        return False

    def enter_game(self):
        if not self.session_key:
            if not self.login(): return False
            if not self.get_server(): return False
        self.cleanup()
        self.host = self.game_host; self.port = self.game_port
        self.connect()
        self.send_data(10001, SdpStruct({
            0: self.account_id, 1: self.session_key, 2: self.zone_id,
            4: self.client_version, 13: self.channel, 15: self.device_id}))
        self.send_data(10101, SdpStruct({0: 0, 2: 2}))
        while True:
            pid, _ = self.recv_data()
            if pid is None or pid == -1: return False
            if pid == 10002: return True

    def lookup(self, value, kind="id", server_filter=None):
        if kind == "id":
            try: payload = SdpStruct({1: int(value)})
            except (TypeError, ValueError): return None
        else:
            payload = SdpStruct({0: str(value).strip()})
        self.send_data(11153, payload)
        miss = 0
        while True:
            pid, res = self.recv_data()
            if pid is None or pid == -1: return None
            if pid == 11154:
                if kind == "nickname" and server_filter is not None:
                    if not res or not res.get(0): return None
                    for pl in res[0]:
                        if isinstance(pl, dict) and pl.get(1) == server_filter:
                            return {0: [pl]}
                    return None
                return res
            if pid == 20001:
                miss += 1
                if self.last_header_size < 100 and miss >= 2: return None

    def get_skin_role_info(self, role_id, zone_id, max_retries=3):
        for _ in range(max_retries):
            try:
                self.send_data(10143, SdpStruct({0: int(role_id), 1: int(zone_id)}))
                tos = 0
                while tos < 3:
                    pid, res = self.recv_data()
                    if pid is None: break
                    elif pid == -1: tos += 1
                    elif pid == 10144: return res
                    elif pid == 20001: continue
                    else: continue
            except Exception: pass
        return None

    def get_v2l_status(self, role_id, zone_id, max_retries=2):
        for _ in range(max_retries):
            try:
                self.send_data(10208, SdpStruct({0: int(role_id), 1: int(zone_id)}))
                tos = 0
                while tos < 2:
                    pid, res = self.recv_data()
                    if pid is None: break
                    elif pid == -1: tos += 1
                    elif pid == 10208:
                        if res: return {"_source": 10208, "_data": dict(res)}
                    elif pid == 20001: continue
                    else: continue
                self.send_data(10145, SdpStruct({0: int(role_id), 1: int(zone_id)}))
                tos = 0
                while tos < 2:
                    pid, res = self.recv_data()
                    if pid is None: break
                    elif pid == -1: tos += 1
                    elif pid in (10146, 10160):
                        if res: return {"_source": pid, "_data": dict(res)}
                    elif pid == 20001: continue
                    else: continue
            except Exception: pass
        return None


# ===========================================================================
# extraction
# ===========================================================================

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


def extract_player_data(result, role_info=None, creation_ts=0, v2l_data=None):
    if not result or not result[0] or len(result[0]) == 0: return None
    try:
        p = result[0][0]
        nickname = p.get(2, "Unknown")
        player_id = p.get(0, "Unknown")
        server = p.get(1, "Unknown")
        level = p.get(3, "Unknown")
        skin_ct = p.get(83, "Unknown")
        hero_count = p.get(4, 0)
        matches = p.get(17, 0)
        rating_score = p.get(9, 0)
        if role_info:
            hero_count = role_info.get(9, hero_count)
            matches = role_info.get(22, matches)
        loc = "NOT FOUND"
        ld = p.get(71)
        if ld and isinstance(ld, list) and len(ld) >= 2:
            loc = ", ".join(str(x) for x in ld)
        last_login = format_ts(p.get(5, 0))
        last_country = p.get(87, "Unknown")
        create_country = p.get(97, "Unknown")
        sq_icon = p.get(31, "")
        sq_name = str(p.get(30, "")).replace("`", "").strip()
        squad = f"{sq_icon} {sq_name}".strip() if sq_name else "—"
        squad_id = 0
        if role_info and isinstance(role_info, dict): squad_id = role_info.get(34, 0)
        if not squad_id: squad_id = p.get(34, p.get(28, 0))
        squad_id_disp = f"Squad ID: {squad_id}" if squad_id else "N/A"

        high_rank = map_rank(p.get(95)) if p.get(95) is not None else "Unknown"
        cur_rank = map_rank(p.get(8)) if p.get(8) is not None else "Unknown"
        ach = p.get(7, 0)
        t136 = p.get(136, {})
        cp = t136.get(9, 0) if isinstance(t136, dict) else 0
        ctier = map_collector_point(cp)
        t91 = p.get(91, [])
        history = get_hero_history(t91) if t91 else ["Private / Not Available"]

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

        followers = 0
        if role_info and isinstance(role_info, dict): followers = role_info.get(23, 0)
        if not followers: followers = p.get(15, 0)
        popularity = p.get(14, 0)
        bio = p.get(24, "").strip() if isinstance(p.get(24), str) else ""

        likes = 0
        if role_info and isinstance(role_info, dict): likes = role_info.get(24, 0)
        if not likes: likes = p.get(61, 0)

        credits = "N/A"; csv = 0
        if role_info and isinstance(role_info, dict): csv = role_info.get(20, 0)
        if csv and isinstance(csv, int) and csv > 0: credits = f"{csv}/110"
        else:
            cfb = p.get(80, 0)
            if cfb and isinstance(cfb, int) and cfb > 0: credits = f"{cfb}/110"

        restriction = "None"
        t117 = (role_info.get(117) if role_info and isinstance(role_info, dict) else None) or p.get(117)
        if t117 is not None:
            raw = t117.get(0, 0) if isinstance(t117, dict) else (int(t117) if isinstance(t117, int) else 0)
            pct = round(((int(raw)+1)/7)*100, 1)
            risk = "Low Risk" if pct < 30 else ("Medium Risk" if pct < 60 else "High Risk")
            icon = "✅" if pct < 30 else ("⚠️" if pct < 60 else "🚨")
            restriction = f"{pct}% {icon} ({risk})"

        t135 = p.get(135, {})
        aff_lvl = t135.get(1, 0) if isinstance(t135, dict) else 0
        AFF = {0:"None",1:"Bronze",2:"Silver",3:"Gold",4:"Platinum",5:"Diamond"}
        aff_tier = AFF.get(aff_lvl, f"Level {aff_lvl}") if aff_lvl else "None"
        aff_names = []
        if role_info and isinstance(role_info, dict):
            t82 = role_info.get(82, [])
            if isinstance(t82, list):
                for e in t82:
                    if isinstance(e, dict):
                        n = e.get(2, "")
                        if n and isinstance(n, str): aff_names.append(n)
        affinity = ", ".join(aff_names) if aff_names else aff_tier

        ls_ts = p.get(176, 0)
        ls_date = format_ts(ls_ts) if ls_ts else "N/A"
        ls_id = p.get(175, 0)
        ls_id_str = str(ls_id) if ls_id else "N/A"

        SL_TAGS = [21, 47, 50]; sl_exp = 0
        for t in SL_TAGS:
            if sl_exp: break
            if role_info and isinstance(role_info, dict):
                v = role_info.get(t, 0) or 0
                if isinstance(v, int) and v > 1700000000: sl_exp = v
        for t in SL_TAGS:
            if sl_exp: break
            v = p.get(t, 0) or 0
            if isinstance(v, int) and v > 1700000000: sl_exp = v
        if sl_exp:
            sl_user = "Yes ⭐" if sl_exp > time.time() else "No"
            sl_exp_fmt = format_ts(sl_exp)
        else:
            sl_user = "No"; sl_exp_fmt = "N/A"
        sl_months = p.get(60, 0)

        tickets = 0
        if role_info and isinstance(role_info, dict): tickets = role_info.get(49, 0)
        if not tickets: tickets = p.get(49, 0)
        total_wins = p.get(18, 0)

        MIN_TS = 1451577600
        fb = p.get(6, 0)
        if creation_ts and creation_ts >= MIN_TS: create_date = format_ts_full(creation_ts)
        elif fb and fb >= MIN_TS: create_date = format_ts_full(fb)
        else: create_date = "N/A"
        age_ts = creation_ts if (creation_ts and creation_ts >= MIN_TS) else (fb if (fb and fb >= MIN_TS) else 0)
        age = "N/A"
        if age_ts:
            now = datetime.datetime.now(datetime.timezone.utc)
            start = datetime.datetime.fromtimestamp(age_ts, datetime.timezone.utc)
            d = (now - start).days
            y, m, r = d//365, (d%365)//30, d%30
            age = f"{y}y {m}m {r}d" if y else (f"{m}m {r}d" if m else f"{d}d")

        t45 = p.get(45, {})
        if isinstance(t45, dict) and t45:
            ent = []
            for e in t45.values():
                if isinstance(e, dict):
                    hid = e.get(0, 0); hts = e.get(1, 0)
                    ent.append((hts, HERO_ID_MAP.get(hid, f"Unknown({hid})")))
            ent.sort(key=lambda x: x[0], reverse=True)
            last_heroes = ", ".join(h for _, h in ent) if ent else "N/A"
        else:
            hb = p.get(175, 0)
            last_heroes = format_ts(hb) if hb else "N/A"

        mcl = 0
        if role_info and isinstance(role_info, dict): mcl = role_info.get(46, 0)
        if not mcl: mcl = p.get(104, p.get(103, 0))

        wc = 0
        if role_info and isinstance(role_info, dict): wc = role_info.get(22, 0)
        tb = 0
        if role_info and isinstance(role_info, dict): tb = role_info.get(77, 0)
        if not tb: tb = p.get(17, 0)
        wfr = wc if wc else total_wins
        if tb > 0 and wfr > 0:
            wr = (wfr/tb)*100
            win_rate = f"{min(wr,100):.1f}% (approx)" if wr > 100 else f"{wr:.1f}%"
        else: win_rate = "N/A"

        squad_motto = "N/A"
        if role_info and isinstance(role_info, dict):
            mm = role_info.get(24, "")
            if mm and isinstance(mm, str): squad_motto = mm

        diamonds = 0; bp = 0
        if role_info and isinstance(role_info, dict):
            cur = role_info.get(111)
            if isinstance(cur, dict):
                diamonds = int(cur.get(0, 0) or 0); bp = int(cur.get(1, 0) or 0)
            elif isinstance(cur, int):
                diamonds = int(cur or 0)
        if not bp: bp = int(p.get(83, 0) or 0)

        dia_ts = p.get(42, 0)
        last_dia = format_ts(dia_ts) if (dia_ts and isinstance(dia_ts, int) and dia_ts > 1000000000) else "N/A"

        sl_count = 0
        if role_info and isinstance(role_info, dict): sl_count = role_info.get(60, 0)

        emblem = "N/A"
        if role_info and isinstance(role_info, dict):
            t101 = role_info.get(101, {})
            if isinstance(t101, dict) and t101:
                EM = {1:"Fighter",2:"Assassin",3:"Mage",4:"Marksman",5:"Support",6:"Tank",7:"Common"}
                parts = [f"{EM.get(eid, f'E{eid}')}:Lv{t101[eid]}" for eid in sorted(t101.keys())]
                emblem = ", ".join(parts) if parts else "N/A"

        skin_cts = {"Supreme Skins":0,"Grand Skins":0,"Exquisite Skins":0,
                    "Deluxe Skins":0,"Exceptional Skins":0,"Common Skins":0}
        t118 = (role_info.get(118) if role_info and isinstance(role_info, dict) else None) or p.get(118)
        if t118:
            parsed = parse_skin_counts(t118)
            if parsed: skin_cts.update(parsed)

        return {
            "nickname": nickname, "player_id": player_id, "server": server, "level": level,
            "skin_count": skin_ct, "hero_count": hero_count, "matches": matches,
            "rating_score": rating_score, "location": loc,
            "last_login": last_login, "last_login_country": last_country,
            "create_account_country": create_country,
            "high_rank": high_rank, "current_rank": cur_rank,
            "achievement_points": ach, "collector_point": cp, "collector_tier": ctier,
            "hero_history": history, "squad": squad, "squad_id": squad_id_disp,
            "skin_breakdown": skin_cts, "affinity": affinity, "likes": likes,
            "credits_score": credits, "followers": followers, "popularity": popularity,
            "bio": bio or None, "latest_skin_date": ls_date,
            "latest_skin_id": ls_id_str if ls_id_str != "N/A" else None,
            "starlight_user": sl_user, "starlight_expiry": sl_exp_fmt,
            "starlight_months": sl_months if sl_months else None,
            "tickets": tickets if tickets else None,
            "total_wins": total_wins if total_wins else None,
            "restriction_flags": restriction, "last_heroes_purchase": last_heroes,
            "mcl_champion_wins": mcl, "v2l_status": v2l, "creation_date": create_date,
            "account_age": age, "win_count": wc, "total_battles": tb, "win_rate": win_rate,
            "battle_points": bp if bp else None, "diamonds": diamonds if diamonds else None,
            "last_diamond_purchase": last_dia if last_dia != "N/A" else None,
            "squad_motto": squad_motto if squad_motto != "N/A" else None,
            "starlight_count": sl_count if sl_count else None,
            "emblem_levels": emblem if emblem != "N/A" else None,
        }
    except Exception:
        return None


# ===========================================================================
# single lookup — two-tier retry
# ===========================================================================

def _lookup_one_attempt(search, server, connect_timeout, recv_timeout):
    """One login/resolve/lookup pass. Returns dict with 'status'."""
    try:
        try:
            pid = int(search); kind = "id"; sval = pid
            sf = None
        except (ValueError, TypeError):
            kind = "nickname"; sval = str(search).strip()
            if not server:
                return {"status": "error", "error": "server required for nickname lookup"}
            try: sf = int(server)
            except (ValueError, TypeError):
                return {"status": "error", "error": "server must be numeric"}
        if kind == "id" and server:
            try: sf = int(server)
            except (ValueError, TypeError): sf = None
        elif kind == "id":
            sf = None

        devices = DEVICE_IDS.copy()
        if not devices:
            return {"status": "error", "error": "no seed devices"}

        result = None
        creation_ts = 0
        v2l_data = None
        role_info = None
        last_err = None

        # try up to 5 seed devices within a single attempt
        for _ in range(5):
            if not devices: break
            dev = random.choice(devices)
            model = random.choice(DEVICE_MODELS)
            try:
                with GameConnection(device_id=dev, device_model=model,
                                    connect_timeout=connect_timeout,
                                    recv_timeout=recv_timeout) as conn:
                    if not conn.enter_game():
                        last_err = "enter_game failed"
                        if dev in devices: devices.remove(dev)
                        continue
                    result = conn.lookup(sval, kind, sf)
                    creation_ts = conn.creation_ts
                    if result is None:
                        last_err = "lookup none"
                        continue
                    rid = result[0][0].get(0, sval) if (result and result[0]) else sval
                    zid = result[0][0].get(1, 0) if (result and result[0]) else 0
                    try:
                        sri = conn.get_skin_role_info(rid, zid)
                        if sri and isinstance(sri, dict):
                            role_info = dict(sri)
                    except Exception: pass
                    try:
                        v2l_data = conn.get_v2l_status(rid, zid)
                    except Exception: pass
                    break
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
                if dev in devices: devices.remove(dev)
                continue

        if not result:
            return {"status": "error", "error": last_err or "not found"}
        pd = extract_player_data(result, role_info=role_info,
                                 creation_ts=creation_ts, v2l_data=v2l_data)
        if not pd:
            return {"status": "error", "error": "extract failed"}
        return {"status": "success", "player_data": pd}
    except Exception as e:
        return {"status": "error", "error": f"crit: {type(e).__name__}: {e}"}


def lookup_player_data(search, server=None):
    """Two-tier: fast attempts first, then one slow rescue."""
    last = None
    for _ in range(FAST_TRIES):
        r = _lookup_one_attempt(search, server, FAST_CONNECT_TIMEOUT, FAST_RECV_TIMEOUT)
        if r.get("status") == "success":
            return r
        last = r

    for _ in range(RESCUE_TRIES):
        r = _lookup_one_attempt(search, server, SLOW_CONNECT_TIMEOUT, SLOW_RECV_TIMEOUT)
        if r.get("status") == "success":
            return r
        last = r

    return last or {"status": "error", "error": "all retries exhausted"}


# ===========================================================================
# output formatting
# ===========================================================================

def build_block(pd, n):
    sb = pd.get("skin_breakdown", {}) or {}
    W = 25
    SEP = "=" * 70
    lines = [
        SEP,
        f"  VALID HIT #{n}",
        SEP,
        f"  {'NAME:':<{W}} {pd.get('nickname', 'N/A')}",
        f"  {'LEVEL:':<{W}} {pd.get('level', 'N/A')}",
        f"  {'UID:':<{W}} {pd.get('player_id', 'N/A')}",
        f"  {'Zone:':<{W}} {pd.get('server', 'N/A')}",
        f"  {'Country:':<{W}} {pd.get('create_account_country', 'N/A')}",
        f"  {'Creation Date:':<{W}} {pd.get('creation_date', 'N/A')}",
        f"  {'Account Age:':<{W}} {pd.get('account_age', 'N/A')}",
        f"  {'Last Login:':<{W}} {pd.get('last_login', 'N/A')}",
        f"  {'Location:':<{W}} {pd.get('location', 'N/A')}",
        "",
        f"  {'CURRENT RANK:':<{W}} {pd.get('current_rank', 'N/A')}",
        f"  {'HIGHEST RANK:':<{W}} {pd.get('high_rank', 'N/A')}",
        f"  {'Win Rate:':<{W}} {pd.get('win_rate', 'N/A')}",
        f"  {'Total Battles:':<{W}} {pd.get('total_battles', 0)}",
        f"  {'MCL Champion Wins:':<{W}} {pd.get('mcl_champion_wins', 0)}",
        f"  {'Achievement Points:':<{W}} {pd.get('achievement_points', 0)}",
        f"  {'Rating Score:':<{W}} {pd.get('rating_score', 0)}",
        "",
        f"  {'Hero Count:':<{W}} {pd.get('hero_count', 0)}",
        f"  {'Skin Count:':<{W}} {pd.get('skin_count', 0)}",
        f"  {'Supreme Skins:':<{W}} {sb.get('Supreme Skins', 0)}",
        f"  {'Grand Skins:':<{W}} {sb.get('Grand Skins', 0)}",
        f"  {'Exquisite Skins:':<{W}} {sb.get('Exquisite Skins', 0)}",
        f"  {'Deluxe Skins:':<{W}} {sb.get('Deluxe Skins', 0)}",
        f"  {'Exceptional Skins:':<{W}} {sb.get('Exceptional Skins', 0)}",
        f"  {'Common Skins:':<{W}} {sb.get('Common Skins', 0)}",
        "",
        f"  {'Collector Point:':<{W}} {pd.get('collector_point', 0)}",
        f"  {'Collector Tier:':<{W}} {pd.get('collector_tier', 'N/A')}",
        f"  {'Diamonds:':<{W}} {pd.get('diamonds', 0) or 0}",
        f"  {'Battle Points:':<{W}} {pd.get('battle_points', 0) or 0}",
        f"  {'Tickets:':<{W}} {pd.get('tickets', 0) or 0}",
        "",
        f"  {'Squad:':<{W}} {pd.get('squad', '—')}",
        f"  {'Squad ID:':<{W}} {pd.get('squad_id', 'N/A')}",
        f"  {'Followers:':<{W}} {pd.get('followers', 0)}",
        f"  {'Likes:':<{W}} {pd.get('likes', 0)}",
        f"  {'Popularity:':<{W}} {pd.get('popularity', 0)}",
        f"  {'Affinity:':<{W}} {pd.get('affinity', 'N/A')}",
        f"  {'Credits Score:':<{W}} {pd.get('credits_score', 'N/A')}",
        "",
        f"  {'V2L Status:':<{W}} {pd.get('v2l_status', 'N/A')}",
        f"  {'Starlight User:':<{W}} {pd.get('starlight_user', 'N/A')}",
        f"  {'Starlight Expiry:':<{W}} {pd.get('starlight_expiry', 'N/A')}",
        f"  {'Restriction Flags:':<{W}} {pd.get('restriction_flags', 'None')}",
        f"  {'Latest Skin ID:':<{W}} {pd.get('latest_skin_id', 'N/A')}",
        f"  {'Latest Skin Date:':<{W}} {pd.get('latest_skin_date', 'N/A')}",
        f"  {'Last Diamond Buy:':<{W}} {pd.get('last_diamond_purchase', 'N/A')}",
        f"  {'Emblems:':<{W}} {pd.get('emblem_levels', 'N/A')}",
        f"  {'Last Heroes Bought:':<{W}} {pd.get('last_heroes_purchase', 'N/A')}",
    ]
    hh = pd.get("hero_history") or []
    if hh:
        lines.append("")
        lines.append(f"  Hero History: {', '.join(hh)}")
    lines.append(SEP)
    lines.append("")
    return "\n".join(lines)


# ===========================================================================
# jobs
# ===========================================================================

USER_STATES = {}
STATE_LOCK = threading.Lock()
ACTIVE_JOBS = {}
JOBS_LOCK = threading.Lock()


def set_state(uid, s):
    with STATE_LOCK:
        if s is None: USER_STATES.pop(uid, None)
        else: USER_STATES[uid] = s


def get_state(uid):
    with STATE_LOCK: return USER_STATES.get(uid)


def _zip_dir(src: Path, dest: Path):
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(src.iterdir()):
            if f.is_file(): z.write(f, f.name)


class Job:
    def __init__(self, uid, uname, cid, targets, mode):
        self.user_id = uid; self.username = uname; self.chat_id = cid
        self.targets = targets; self.mode = mode
        self.stop = threading.Event()
        self.start_ts = time.time()
        self.total = len(targets)
        self.done = 0; self.hits = 0; self.fails = 0
        self.msg_id = None; self.lock = threading.Lock()
        self.hit_list = []; self.fail_list = []
        self.out_dir = RES_DIR / f"{uid}_{int(self.start_ts)}"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._t = None; self._pt = None

    def start(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        try:
            r = tg("sendMessage", {"chat_id": self.chat_id, "text": self._progress()})
            if r.get("ok"): self.msg_id = r["result"]["message_id"]
        except Exception: pass
        self._pt = threading.Thread(target=self._loop, daemon=True)
        self._pt.start()

        try:
            with ThreadPoolExecutor(max_workers=WORKER_THREADS) as ex:
                futs = {}
                for t in self.targets:
                    if self.stop.is_set(): break
                    futs[ex.submit(self._one, t)] = t
                for f in as_completed(futs):
                    if self.stop.is_set(): continue
                    try: r = f.result()
                    except Exception as e: r = {"status": "error", "target": futs[f], "error": type(e).__name__}
                    self._collect(r)
        finally:
            self.stop.set()
            if self._pt: self._pt.join(timeout=2)
            self._final()

    def _one(self, t):
        pid, srv = t
        r = lookup_player_data(pid, srv)
        r["target"] = t
        return r

    def _collect(self, r):
        with self.lock:
            self.done += 1
            if r.get("status") == "success":
                self.hits += 1; self.hit_list.append(r)
            else:
                self.fails += 1; self.fail_list.append(r)

    def _progress(self):
        el = time.time() - self.start_ts
        with self.lock:
            d, h, f = self.done, self.hits, self.fails
        rate = d / el if el > 0 else 0
        eta = (self.total - d) / rate if rate > 0 else 0
        return (f"{d}/{self.total}\n🟢 HITS: {h}\n🔴 FAILED: {f}\n"
                f"ETA: {fmt_secs(eta)}\nElapsed: {fmt_secs(el)}")

    def _loop(self):
        while not self.stop.is_set():
            try:
                if self.msg_id: edit(self.chat_id, self.msg_id, self._progress())
            except Exception: pass
            self.stop.wait(PROGRESS_EVERY)

    def _final(self):
        user_dir = self.out_dir / "user"; user_dir.mkdir(exist_ok=True)
        valid_f = user_dir / "valid.txt"
        summary_f = user_dir / "summary.txt"
        failed_f = user_dir / "failed.txt"
        with valid_f.open("w", encoding="utf-8") as f:
            for i, r in enumerate(self.hit_list, 1):
                f.write(build_block(r["player_data"], i) + "\n")
        with summary_f.open("w", encoding="utf-8") as f:
            for r in self.hit_list:
                pd = r["player_data"]; t = r["target"]
                f.write(f"{t[0]},{t[1]} | {pd.get('nickname','?')} | {pd.get('current_rank','?')} | "
                        f"lv{pd.get('level','?')} | {pd.get('collector_tier','?')} | "
                        f"skins {pd.get('skin_count','?')} | v2l {pd.get('v2l_status','?')}\n")
        with failed_f.open("w", encoding="utf-8") as f:
            for r in self.fail_list:
                t = r["target"]
                f.write(f"{t[0]},{t[1]} | {r.get('error','failed')}\n")
        zip_path = self.out_dir / "results.zip"
        _zip_dir(user_dir, zip_path)

        self._emit_final(
            f"✅ Done — {self.total} lookups\n🟢 HITS: {self.hits}\n🔴 FAILED: {self.fails}"
        )
        send_document(self.chat_id, zip_path, caption=f"lookup · {self.total} targets · {self.hits} hits")
        bump_checked(self.user_id, self.username, self.total)

        with JOBS_LOCK:
            ACTIVE_JOBS.pop(self.user_id, None)

    def _emit_final(self, text):
        if self.msg_id: edit(self.chat_id, self.msg_id, text)
        else: send(self.chat_id, text)


# ===========================================================================
# help
# ===========================================================================

HELP_PUBLIC = (
    "commands:\n"
    "/key <key>              redeem an access key\n"
    "/lookup <id> <server>   lookup by account id\n"
    "/lookup <name> <server> lookup by nickname\n"
    "/bulk                    send the .txt after (id,server per line)\n"
    "/stop                    stop current lookup job\n"
    "/me                      your info\n"
    "/help                    this message"
)

HELP_ADMIN = (
    "\nadmin:\n"
    "/genkey <n> <duration>   e.g. /genkey 5 1h\n"
    "/keys                    last 25 keys with owner\n"
    "/revoke <key>            delete a key\n"
    "/stats                   usage stats\n"
    "/stopall                 stop all jobs\n"
    "/broadcast <text>        message all users"
)


# ===========================================================================
# commands
# ===========================================================================

def cmd_start(cid, uid, un):
    if uid == ADMIN_ID:
        send(cid, "admin ready.\n" + HELP_PUBLIC + HELP_ADMIN); return
    k = get_user_key(uid)
    if k and k.get("expires_at", 0) > time.time():
        send(cid, f"key active until {format_ts(k['expires_at'])}\n\n" + HELP_PUBLIC)
    else:
        send(cid, "welcome 🇮🇱🧃\n\nneed a key.\nredeem:\n  /key MRT_xxxxxxxx")


def cmd_help(cid, uid):
    send(cid, HELP_PUBLIC + (HELP_ADMIN if uid == ADMIN_ID else ""))


def cmd_key(cid, uid, un, arg):
    if not arg: send(cid, "Usage: /key <your_key>"); return
    if not arg.startswith(KEY_PREFIX): send(cid, "invalid key format"); return
    ok, exp_or_err, dur = redeem_key(uid, arg)
    if not ok: send(cid, f"❌ {exp_or_err}"); return
    send(cid, f"Thank you for using my bot, you just redeemed a {fmt_dur(dur)} key for this bot 🇮🇱🧃")
    log(f"[redeem] {uid} {arg} {fmt_dur(dur)}")


def cmd_me(cid, uid, un):
    k = get_user_key(uid); st = get_stats(uid)
    key_str = k["key"] if k else "—"
    now = int(time.time()); exp = int(k.get("expires_at") or 0) if k else 0
    if exp and now < exp: rem = fmt_secs(exp - now)
    elif exp and now < exp + GRACE_SECONDS: rem = "grace"
    else: rem = "expired"
    send(cid, f"Key: {key_str}\nRemaining: {rem}\nName: {un or '-'}\nUser ID: {uid}\n"
              f"Lookups: {st.get('checked_lines', 0):,}")


def _require_key(cid, uid):
    v, g, _ = key_state(uid)
    if v or g: return True
    send(cid, "❌ no active key. use /key <MRT_xxx> first."); return False


def cmd_lookup(cid, uid, arg):
    if not _require_key(cid, uid): return
    parts = (arg or "").strip().split()
    if not parts:
        send(cid, "Usage: /lookup <id> <server>  or  /lookup <nickname> <server>"); return
    search = parts[0]
    server = parts[1] if len(parts) > 1 else None
    send(cid, "looking up...")
    r = lookup_player_data(search, server)
    if r.get("status") != "success":
        send(cid, f"❌ {r.get('error', 'failed')}"); return
    send(cid, build_block(r["player_data"], 1))
    bump_checked(uid, "", 1)


def cmd_bulk(cid, uid):
    if not _require_key(cid, uid): return
    set_state(uid, "bulk")
    send(cid, f"Send your .txt — one 'id,server' per line. Max {MAX_IDS:,}.")


def cmd_stop(cid, uid):
    with JOBS_LOCK: j = ACTIVE_JOBS.get(uid)
    if not j: send(cid, "no active job"); return
    j.stop.set(); send(cid, "stopping...")


def cmd_genkey(cid, uid, args):
    if uid != ADMIN_ID: return
    p = (args or "").strip().split()
    if len(p) < 2: send(cid, "Usage: /genkey <count> <duration>"); return
    try: n = int(p[0])
    except ValueError: send(cid, "bad count"); return
    if n < 1 or n > 100: send(cid, "count 1-100"); return
    d = parse_duration(p[1])
    if not d: send(cid, "duration: 30m / 1h / 6h / 1d / 7d / 30d"); return
    ks = generate_keys(n, d, uid)
    send(cid, f"generated {n} × {fmt_dur(d)}:\n\n" + "\n".join(ks))


def cmd_keys(cid, uid):
    if uid != ADMIN_ID: return
    rows = list_keys(25)
    if not rows: send(cid, "no keys"); return
    now = int(time.time()); lines = []
    for r in rows:
        owner = r["used_by"]; exp = r["expires_at"] or 0
        if owner is None: status = "unused"
        else:
            un = get_username(owner); us = f" @{un}" if un else ""
            status = f"active {fmt_secs(exp-now)} · u{owner}{us}" if now < exp else f"expired · u{owner}{us}"
        lines.append(f"{r['key']}  |  {fmt_dur(r['duration_s']):>4}  |  {status}")
    send(cid, "\n".join(lines))


def cmd_revoke(cid, uid, k):
    if uid != ADMIN_ID: return
    if not k: send(cid, "Usage: /revoke <key>"); return
    send(cid, f"revoked {k}" if revoke_key(k.strip()) else "not found")


def cmd_stats(cid, uid):
    if uid != ADMIN_ID: return
    s = global_stats()
    with JOBS_LOCK: running = len(ACTIVE_JOBS)
    send(cid, f"stats\nkeys {s['keys_total']} · used {s['keys_used']}\nusers {s['users']}\n"
              f"lookups {s['checked']:,}\njobs {running}")


def cmd_stopall(cid, uid):
    if uid != ADMIN_ID: return
    with JOBS_LOCK: js = list(ACTIVE_JOBS.values())
    for j in js: j.stop.set()
    send(cid, f"stopping {len(js)} job(s)")


def cmd_broadcast(cid, uid, txt):
    if uid != ADMIN_ID: return
    txt = (txt or "").strip()
    if not txt: send(cid, "Usage: /broadcast <message>"); return
    uids = all_user_ids()
    if not uids: send(cid, "no users"); return
    send(cid, f"broadcasting to {len(uids)}...")
    ok = 0; fail = 0
    for u in uids:
        if send(u, txt).get("ok"): ok += 1
        else: fail += 1
        time.sleep(0.05)
    send(cid, f"done. ok {ok} fail {fail}")


# ===========================================================================
# document handling
# ===========================================================================

def parse_bulk_file(path: Path):
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
    except Exception: return []
    seen, out = set(), []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"): continue
        m = re.match(r"^(\d+)[,:\s]+(\d+)$", line)
        if not m: continue
        tup = (m.group(1), m.group(2))
        if tup not in seen:
            seen.add(tup); out.append(tup)
    return out


def handle_document(msg):
    cid = msg["chat"]["id"]; uid = msg["from"]["id"]
    un = msg["from"].get("username") or msg["from"].get("first_name") or ""
    doc = msg["document"]
    st = get_state(uid)
    if not st:
        send(cid, "Send /bulk first."); return
    set_state(uid, None)
    if not _require_key(cid, uid): return
    fname = doc.get("file_name", "input.txt")
    fsize = doc.get("file_size", 0)
    if fsize > 20 * 1024 * 1024:
        send(cid, "❌ file too large (max 20 MB)"); return
    dl = DL_DIR / f"{uid}_{int(time.time())}_{re.sub(r'[^A-Za-z0-9._-]','_',fname)}"
    send(cid, f"⏬ downloading {fname}...")
    if not tg_get_file(doc["file_id"], dl):
        send(cid, "❌ download failed"); return
    try:
        targets = parse_bulk_file(dl)
        if not targets:
            send(cid, "❌ no valid 'id,server' lines found"); return
        capped = False
        if len(targets) > MAX_IDS: targets = targets[:MAX_IDS]; capped = True
        with JOBS_LOCK:
            if uid in ACTIVE_JOBS:
                send(cid, "you already have a job running. /stop first."); return
        job = Job(uid, un, cid, targets, "lookup")
        with JOBS_LOCK: ACTIVE_JOBS[uid] = job
        job.start()
        msg = f"starting · {len(targets)} targets queued"
        if capped: msg += f"\n⚠️ capped at {MAX_IDS:,}"
        send(cid, msg)
    finally:
        try: dl.unlink()
        except Exception: pass


# ===========================================================================
# dispatch
# ===========================================================================

def dispatch(msg):
    cid = (msg.get("chat") or {}).get("id")
    usr = msg.get("from") or {}
    uid = usr.get("id")
    un = usr.get("username") or usr.get("first_name") or ""
    if not cid or not uid: return
    if msg.get("document"):
        try: handle_document(msg)
        except Exception as e: log(f"doc err: {e}"); send(cid, f"error: {type(e).__name__}")
        return
    text = (msg.get("text") or "").strip()
    if not text: return
    log(f"recv {uid} @{un}: {text[:80]}")
    try:
        if text.startswith("/start"): cmd_start(cid, uid, un)
        elif text.startswith("/help"): cmd_help(cid, uid)
        elif text.startswith("/key"):
            p = text.split(None, 1); cmd_key(cid, uid, un, p[1] if len(p) > 1 else "")
        elif text.startswith("/me"): cmd_me(cid, uid, un)
        elif text.startswith("/lookup"):
            p = text.split(None, 1); cmd_lookup(cid, uid, p[1] if len(p) > 1 else "")
        elif text.startswith("/bulk"): cmd_bulk(cid, uid)
        elif text.startswith("/stopall"): cmd_stopall(cid, uid)
        elif text.startswith("/stop"): cmd_stop(cid, uid)
        elif text.startswith("/broadcast"):
            p = text.split(None, 1); cmd_broadcast(cid, uid, p[1] if len(p) > 1 else "")
        elif text.startswith("/genkey"):
            p = text.split(None, 1); cmd_genkey(cid, uid, p[1] if len(p) > 1 else "")
        elif text.startswith("/keys"): cmd_keys(cid, uid)
        elif text.startswith("/revoke"):
            p = text.split(None, 1); cmd_revoke(cid, uid, p[1] if len(p) > 1 else "")
        elif text.startswith("/stats"): cmd_stats(cid, uid)
        else:
            send(cid, "unknown cmd\n" + HELP_PUBLIC + (HELP_ADMIN if uid == ADMIN_ID else ""))
    except Exception as e:
        import traceback
        log(f"dispatch err: {traceback.format_exc()}")
        send(cid, f"error: {type(e).__name__}: {e}")


# ===========================================================================
# main
# ===========================================================================

def main():
    if zstd is None: log("FATAL: zstandard missing"); return
    if AES is None: log("FATAL: pycryptodome missing"); return
    db_init()
    log(f"lookupbot starting pid={os.getpid()}")
    try: send(ADMIN_ID, f"[lookupbot up] pid={os.getpid()}")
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
                except Exception as e: log(f"poll err: {e}")
        except urllib.error.HTTPError as e:
            log(f"http {e.code}"); time.sleep(5)
        except urllib.error.URLError as e:
            log(f"url {e.reason}"); time.sleep(5)
        except Exception as e:
            log(f"poll err {type(e).__name__}: {e}"); time.sleep(5)


if __name__ == "__main__":
    main()
