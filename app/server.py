"""Freezer di casa - inventario condiviso del freezer.

Server minimale: solo libreria standard di Python + SQLite.
Variabili d'ambiente:
  USERS              "riccardo:password1,lavinia:password2" (vuoto = nessun login)
  ANTHROPIC_API_KEY  facoltativa: se presente le frasi sono interpretate da Claude,
                     altrimenti si usa il parser locale (regole + parole chiave)
  ANTHROPIC_MODEL    modello Claude (default claude-haiku-5-5)
  DATA_DIR           cartella del database (default /data)
  PORT               porta (default 8080)
"""
import base64
import datetime as dt
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from parser_it import CATS, parse_text

DATA = Path(os.environ.get("DATA_DIR", "/data"))
DATA.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA / "freezer.db"
STATIC = Path(__file__).parent / "static"
PORT = int(os.environ.get("PORT", "8080"))
USERS = {}
for pair in os.environ.get("USERS", "").split(","):
    if ":" in pair:
        u, p = pair.split(":", 1)
        USERS[u.strip()] = p.strip()
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
LOCK = threading.Lock()
CAT_KEYS = {c["k"] for c in CATS}
PUBLIC_FILES = {
    "/manifest.webmanifest": "application/manifest+json",
    "/icon.svg": "image/svg+xml",
    "/icon-192.png": "image/png",
    "/icon-512.png": "image/png",
    "/icon-maskable-512.png": "image/png",
    "/apple-touch-icon.png": "image/png",
    "/favicon-32.png": "image/png",
    "/favicon.ico": "image/png",
}


# ---------------------------------------------------------------- database
def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS items(
              id TEXT PRIMARY KEY, name TEXT NOT NULL, cat TEXT NOT NULL,
              qty REAL NOT NULL, unit TEXT NOT NULL, in_date TEXT NOT NULL,
              note TEXT DEFAULT '', by_user TEXT DEFAULT '', created REAL);
            CREATE TABLE IF NOT EXISTS moves(
              id TEXT PRIMARY KEY, kind TEXT NOT NULL, item TEXT, name TEXT,
              cat TEXT, qty REAL, unit TEXT, date TEXT, text TEXT DEFAULT '',
              by_user TEXT DEFAULT '', at REAL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """
        )


def today():
    return dt.date.today().isoformat()


def clean_item(a):
    name = str(a.get("name", "")).strip()[:80]
    if not name:
        raise ValueError("nome mancante")
    cat = a.get("cat") if a.get("cat") in CAT_KEYS else "altro"
    qty = float(a.get("qty") or 1)
    if qty <= 0:
        raise ValueError("quantità non valida")
    date = str(a.get("date") or a.get("inDate") or today())
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        date = today()
    return dict(name=name, cat=cat, qty=qty, unit=str(a.get("unit") or "pz")[:20],
                date=date, note=str(a.get("note") or "")[:120])


def add_item(con, a, user, text=""):
    a = clean_item(a)
    iid = uuid.uuid4().hex[:12]
    now = time.time()
    con.execute("INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?)",
                (iid, a["name"], a["cat"], a["qty"], a["unit"], a["date"], a["note"], user, now))
    con.execute("INSERT INTO moves VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex[:12], "in", iid, a["name"], a["cat"], a["qty"], a["unit"],
                 a["date"], text, user, now))
    return iid


def take_out(con, iid, qty, user, date=None, text=""):
    row = con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
    if not row:
        raise LookupError("articolo non trovato")
    take = row["qty"] if not qty else min(float(qty), row["qty"])
    left = round(row["qty"] - take, 3)
    if left <= 0:
        con.execute("DELETE FROM items WHERE id=?", (iid,))
    else:
        con.execute("UPDATE items SET qty=? WHERE id=?", (left, iid))
    con.execute("INSERT INTO moves VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex[:12], "out", iid, row["name"], row["cat"], take, row["unit"],
                 date or today(), text, user, time.time()))


def get_months(con):
    row = con.execute("SELECT value FROM settings WHERE key='months'").fetchone()
    try:
        return json.loads(row["value"]) if row else {}
    except ValueError:
        return {}


def cats(con):
    """Categorie con i mesi consigliati: valori salvati dall'utente, altrimenti predefiniti."""
    months = get_months(con)
    return [{**c, "d": c["m"], "m": months.get(c["k"], c["m"])} for c in CATS]


def state(user):
    with db() as con:
        items = [dict(r) for r in con.execute("SELECT * FROM items ORDER BY in_date")]
        moves = [dict(r) for r in con.execute("SELECT * FROM moves ORDER BY at DESC LIMIT 200")]
        categories = cats(con)
    return {"me": user, "items": items, "moves": moves, "cats": categories,
            "ai": bool(API_KEY), "today": today()}


# ---------------------------------------------------------------- interpretation
def interpret_claude(text, items):
    inv = [{"id": i["id"], "nome": i["name"], "categoria": i["cat"], "quantita": i["qty"],
            "unita": i["unit"], "ingresso": i["in_date"]} for i in items]
    d = dt.date.today()
    giorni = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
    prompt = f"""Sei l'assistente dell'inventario del freezer di una famiglia italiana. Oggi è {d.isoformat()} ({giorni[d.weekday()]}).
Trasforma la frase dell'utente in movimenti. Categorie ammesse (chiave): {', '.join(c['k'] + '=' + c['n'] for c in CATS)}.
Regole:
- "in" = messo nel freezer; "out" = tolto, usato o buttato.
- Per "out" scegli l'articolo dell'inventario più adatto (se ci sono più lotti, il più vecchio) e metti il suo id in item_id; qty nella SUA unità (converti g/kg se serve). "Tutto/finito/l'ultimo" o nessuna quantità = intera quantità. Se non esiste, item_id null.
- Per "in": nome breve con iniziale maiuscola, il peso per pezzo va nella nota (es. "vaschette da 500 g"), categoria più adatta, unità tra pz, g, kg, porzioni, vaschette, buste, confezioni.
- data YYYY-MM-DD: interpreta "ieri", "sabato", ecc.; se non detta usa oggi.
- Ambiguità in "dubbi" (italiano, breve), altrimenti stringa vuota.
Inventario attuale (JSON): {json.dumps(inv, ensure_ascii=False)}
Frase: \"\"\"{text}\"\"\"
Rispondi SOLO con JSON: {{"azioni":[{{"tipo":"in"|"out","nome":"...","categoria":"chiave","qty":numero,"unita":"...","data":"YYYY-MM-DD","item_id":"id o null","nota":"..."}}],"dubbi":"..."}}"""
    body = json.dumps({"model": MODEL, "max_tokens": 1500,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        out = json.loads(r.read())
    txt = "".join(b.get("text", "") for b in out.get("content", []))
    js = json.loads(txt[txt.index("{"): txt.rindex("}") + 1])
    ids = {i["id"] for i in items}
    acts = []
    for a in js.get("azioni", []):
        acts.append({"type": "out" if a.get("tipo") == "out" else "in",
                     "name": str(a.get("nome", ""))[:80],
                     "cat": a.get("categoria") if a.get("categoria") in CAT_KEYS else "altro",
                     "qty": float(a.get("qty") or 0) or None, "unit": str(a.get("unita") or "pz")[:20],
                     "date": a.get("data") or today(),
                     "item": a.get("item_id") if a.get("item_id") in ids else None,
                     "note": str(a.get("nota") or "")[:120]})
    return {"actions": acts, "doubts": js.get("dubbi", ""), "engine": "claude"}


def interpret(text):
    with db() as con:
        items = [dict(r) for r in con.execute("SELECT * FROM items ORDER BY in_date")]
    if API_KEY:
        try:
            return interpret_claude(text, items)
        except Exception as e:  # rete assente, chiave errata, risposta non valida
            res = parse_text(text, items)
            res["doubts"] = (res.get("doubts") or "") + f" (Claude non raggiungibile: {type(e).__name__}, uso il parser locale)"
            return res
    return parse_text(text, items)


# ---------------------------------------------------------------- http
class H(BaseHTTPRequestHandler):
    server_version = "freezer/1.0"

    def log_message(self, fmt, *args):
        print("%s %s" % (self.address_string(), fmt % args), flush=True)

    def user(self):
        if not USERS:
            return "casa"
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                u, p = base64.b64decode(h[6:]).decode().split(":", 1)
            except Exception:
                return None
            if u in USERS and hmac.compare_digest(USERS[u], p):
                return u
        return None

    def send(self, code, obj=None, ctype="application/json", raw=None, cache=False):
        data = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 100_000:
            raise ValueError("richiesta troppo grande")
        return json.loads(self.rfile.read(n) or b"{}")

    def route(self, method):
        path = self.path.split("?")[0]
        if path == "/healthz":
            return self.send(200, {"ok": True})
        # icone e manifest senza login: Android li scarica senza credenziali
        if method == "GET" and path in PUBLIC_FILES:
            f = STATIC / path.lstrip("/")
            return self.send(200, ctype=PUBLIC_FILES[path], raw=f.read_bytes(), cache=True)
        user = self.user()
        if user is None:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Freezer", charset="UTF-8"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if method == "GET" and path in ("/", "/index.html"):
            return self.send(200, ctype="text/html; charset=utf-8", raw=(STATIC / "index.html").read_bytes())
        if method == "GET" and path == "/api/state":
            return self.send(200, state(user))
        if method == "GET" and path == "/api/export":
            data = json.dumps(state(user), ensure_ascii=False, indent=1).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Disposition", f'attachment; filename="freezer-{today()}.json"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if method == "POST" and path == "/api/interpret":
            text = str(self.body().get("text", "")).strip()[:2000]
            if not text:
                return self.send(400, {"error": "testo vuoto"})
            return self.send(200, interpret(text))
        with LOCK, db() as con:
            if method == "POST" and path == "/api/apply":
                b = self.body()
                n = 0
                for a in b.get("actions", []):
                    if a.get("type") == "out":
                        if a.get("item"):
                            take_out(con, a["item"], a.get("qty"), user, a.get("date"), b.get("text", ""))
                            n += 1
                    else:
                        add_item(con, a, user, b.get("text", ""))
                        n += 1
                return self.send(200, {"applied": n})
            if method == "PUT" and path == "/api/settings":
                months = self.body().get("months", {})
                clean = {}
                for k, v in months.items():
                    if k not in CAT_KEYS:
                        continue
                    v = int(float(v))
                    if not 1 <= v <= 60:
                        raise ValueError("i mesi devono essere tra 1 e 60")
                    clean[k] = v
                con.execute("INSERT INTO settings(key,value) VALUES('months',?) "
                            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(clean),))
                return self.send(200, {"ok": True, "cats": cats(con)})
            if method == "POST" and path == "/api/items":
                return self.send(200, {"id": add_item(con, self.body(), user)})
            m = re.fullmatch(r"/api/items/([0-9a-f]{12})(/out)?", path)
            if m:
                iid = m.group(1)
                if method == "POST" and m.group(2):
                    take_out(con, iid, self.body().get("qty"), user)
                    return self.send(200, {"ok": True})
                if method == "PATCH":
                    b = self.body()
                    row = con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
                    if not row:
                        return self.send(404, {"error": "non trovato"})
                    a = clean_item({"name": b.get("name", row["name"]), "cat": b.get("cat", row["cat"]),
                                    "qty": b.get("qty", row["qty"]), "unit": b.get("unit", row["unit"]),
                                    "date": b.get("inDate", row["in_date"]), "note": b.get("note", row["note"])})
                    con.execute("UPDATE items SET name=?,cat=?,qty=?,unit=?,in_date=?,note=? WHERE id=?",
                                (a["name"], a["cat"], a["qty"], a["unit"], a["date"], a["note"], iid))
                    return self.send(200, {"ok": True})
                if method == "DELETE":
                    con.execute("DELETE FROM items WHERE id=?", (iid,))
                    return self.send(200, {"ok": True})
        return self.send(404, {"error": "non trovato"})

    def handle_method(self, method):
        try:
            self.route(method)
        except (ValueError, LookupError, json.JSONDecodeError) as e:
            self.send(400, {"error": str(e)})
        except Exception as e:
            print("ERRORE", repr(e), flush=True)
            self.send(500, {"error": "errore interno"})

    def do_GET(self): self.handle_method("GET")
    def do_POST(self): self.handle_method("POST")
    def do_PATCH(self): self.handle_method("PATCH")
    def do_DELETE(self): self.handle_method("DELETE")
    def do_PUT(self): self.handle_method("PUT")


if __name__ == "__main__":
    init_db()
    print(f"Freezer in ascolto su :{PORT} - utenti: {', '.join(USERS) or 'nessun login'} - "
          f"interprete: {'Claude ' + MODEL if API_KEY else 'parser locale'}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
