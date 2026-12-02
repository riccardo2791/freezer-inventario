"""Parser locale in italiano: funziona senza internet e senza chiave API.

Riconosce frasi tipo:
  "ho messo due vaschette di ragù da mezzo chilo e un chilo di piselli"
  "ieri ho tolto le cosce di pollo"
  "ho usato 300 grammi di merluzzo"
"""
import datetime as dt
import re

CATS = [
    {"k": "carne", "n": "Carne", "m": 6},
    {"k": "pesce", "n": "Pesce", "m": 4},
    {"k": "verdure", "n": "Verdure", "m": 10},
    {"k": "frutta", "n": "Frutta", "m": 10},
    {"k": "pronti", "n": "Piatti pronti", "m": 3},
    {"k": "pane", "n": "Pane e impasti", "m": 3},
    {"k": "latticini", "n": "Latticini e formaggi", "m": 4},
    {"k": "dolci", "n": "Dolci e gelati", "m": 3},
    {"k": "altro", "n": "Altro", "m": 6},
]

KEYWORDS = {
    "pane": "pasta sfoglia,pasta brisè,pasta brisé,pasta frolla,pasta per pizza,impasto,pane,panini,panino,focaccia,piadine,piadina,brioche,cornetti,croissant,baguette,pancarrè,grissini",
    "pesce": "frutti di mare,bastoncini di pesce,pesce,merluzzo,salmone,tonno,gamberi,gamberetti,mazzancolle,calamari,polpo,seppie,totani,cozze,vongole,orata,branzino,spigola,sogliola,platessa,baccalà,nasello,halibut,sgombro,alici,acciughe,sarde,trota,pesce spada,surimi,scampi",
    "verdure": "verdure,verdura,piselli,spinaci,fagiolini,carote,zucchine,broccoli,cavolfiore,minestrone,peperoni,melanzane,funghi,porcini,carciofi,bietole,biete,cime di rapa,mais,patate,friarielli,cavolo,cavolini,porri,cipolle,cipolla,erbe,basilico,prezzemolo,fave,edamame,asparagi,zucca,soffritto",
    "frutta": "frutti di bosco,frutta,fragole,mirtilli,lamponi,more,banane,mango,pesche,ciliegie,ananas,mele,pere,albicocche,uva",
    "pronti": "ragù,sugo,sughi,lasagne,lasagna,pizza,pizzette,cannelloni,ravioli,tortellini,agnolotti,gnocchi,risotto,zuppa,brodo,parmigiana,crocchette,polpettone,pesto,minestra,besciamella,arancini,pasta al forno,avanzi,spezzatino,stufato,vellutata,pasta",
    "carne": "carne,pollo,manzo,maiale,vitello,tacchino,hamburger,salsiccia,salsicce,cosce,coscia,petto,petti,macinato,macinata,bistecca,bistecche,arrosto,polpette,agnello,coniglio,braciole,fettine,wurstel,cotolette,costine,filetto,anatra,faraona,lonza,scaloppine,ossobuco,bollito",
    "latticini": "formaggio,formaggi,mozzarella,burro,parmigiano,ricotta,panna,latte,grana,pecorino,scamorza,stracchino",
    "dolci": "gelato,gelati,torta,dolce,dolci,biscotti,ghiaccioli,semifreddo,tiramisù,crostata,muffin,cheesecake,sorbetto,cornetto gelato",
}
KW = sorted(((w, c) for c, ws in KEYWORDS.items() for w in ws.split(",")), key=lambda x: -len(x[0]))

NUM = {"un": 1, "uno": 1, "una": 1, "un'": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6,
       "sette": 7, "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "quindici": 15,
       "venti": 20, "trenta": 30, "cinquanta": 50, "cento": 100, "duecento": 200, "trecento": 300,
       "quattrocento": 400, "cinquecento": 500, "mezzo": 0.5, "mezza": 0.5, "paio": 2}
UNITS = [
    (r"chil[oi]|chilogramm[oi]|kg", "kg", 1), (r"grammi|gr|g", "g", 1), (r"ett[oi]", "g", 100),
    (r"vaschett[ae]|contenitor[ei]|barattol[oi]", "vaschette", 1), (r"bust[ae]|sacchett[oi]", "buste", 1),
    (r"porzion[ei]", "porzioni", 1), (r"confezion[ei]|pacc(?:o|hi)|scatol[ae]", "confezioni", 1),
    (r"pezz[oi]|pz", "pz", 1), (r"fett[ae]", "pz", 1), (r"vasett[oi]", "vaschette", 1),
]
VERB_IN = r"mess[oaie]|aggiunt[oaie]|congelat[oaie]|inserit[oaie]|surgelat[oaie]|metto|aggiungo|congelo|riposto|riposti|comprat[oaie]"
VERB_OUT = r"tolt[oaie]|pres[oaie]|usat[oaie]|utilizzat[oaie]|finit[oaie]|buttat[oaie]|scongelat[oaie]|consumat[oaie]|mangiat[oaie]|tolgo|prendo|uso|scongelo|tirat[oaie] fuori"
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
ARTICLES = r"(?:il|lo|la|i|gli|le|l'|dei|degli|delle|del|della|dello|anche|altr[oaie]|ancora|un po' di|un po di)\s+"
STOP = {"di", "da", "del", "della", "dei", "delle", "degli", "con", "al", "alla", "e", "in", "per"}


def cat_for(name):
    n = " " + name.lower() + " "
    for w, c in KW:
        if re.search(r"(?<![a-zà-ù])" + re.escape(w) + r"(?![a-zà-ù])", n):
            return c
    return "altro"


def find_date(s, today):
    s2 = s
    d = None
    if re.search(r"l'altro ieri|altroieri", s):
        d, s2 = today - dt.timedelta(days=2), re.sub(r"l'altro ieri|altroieri", " ", s)
    elif re.search(r"\bieri\b", s):
        d, s2 = today - dt.timedelta(days=1), re.sub(r"\bieri\b", " ", s)
    elif re.search(r"\boggi\b|stamattina|stasera|stamani", s):
        d, s2 = today, re.sub(r"\boggi\b|stamattina|stasera|stamani", " ", s)
    else:
        for i, g in enumerate(GIORNI):
            alt = g + "|" + g.replace("ì", "i")
            m = re.search(r"\b(?:(?:lo|la|il)\s+)?(?:scors[oa]\s+)?(?:" + alt + r")\b(?:\s+scors[oa])?", s)
            if m:
                back = (today.weekday() - i) % 7 or 7
                d, s2 = today - dt.timedelta(days=back), s[:m.start()] + " " + s[m.end():]
                break
    return d, s2


def parse_qty(seg):
    """Ritorna (qty, unit, nome, nota) per un pezzo di frase."""
    s = seg.strip()
    note = ""
    # peso per pezzo: "da mezzo chilo", "da 500 g"
    m = re.search(r"\bda\s+((?:\d+(?:[.,]\d+)?|\w+)\s*(?:" + "|".join(u for u, _, _ in UNITS) + r")\b(?:\s+l'un[oa])?)", s)
    if m:
        note = "da " + m.group(1)
        s = (s[:m.start()] + s[m.end():]).strip()
    qty = None
    unit = None
    # "un chilo e mezzo" -> "un e mezzo chilo"
    s = re.sub(r"^(\S+)\s+(\S+)\s+e\s+mezz[oa]\b", r"\1 e mezzo \2", s)
    m = re.match(r"(\d+(?:[.,]\d+)?|un paio di|un'|[a-zà-ù]+)\s*", s)
    if m:
        tok = m.group(1)
        if re.fullmatch(r"\d+(?:[.,]\d+)?", tok):
            qty = float(tok.replace(",", "."))
            s = s[m.end():]
            m2 = re.match(r"e\s+mezz[oa]\s+", s)
            if m2:
                qty += 0.5
                s = s[m2.end():]
        elif tok == "un paio di":
            qty, s = 2, s[m.end():]
        elif tok in NUM:
            qty, s = float(NUM[tok]), s[m.end():]
            m2 = re.match(r"e\s+mezz[oa]\s+", s)
            if m2:
                qty += 0.5
                s = s[m2.end():]
    if qty is not None:
        for pat, u, mult in UNITS:
            m = re.match(r"(?:" + pat + r")\b\.?\s*", s)
            if m:
                unit, qty, s = u, qty * mult, s[m.end():]
                break
    s = re.sub(r"^(?:di|d'|del|della|dei|delle|degli|dello)\s*", "", s.strip())
    while True:
        s2 = re.sub("^" + ARTICLES, "", s)
        if s2 == s:
            break
        s = s2
    s = re.sub(r"\s+", " ", s).strip(" ,.")
    return qty, unit, s, note


def similar(a, b):
    ta = {w[:5] for w in re.findall(r"[a-zà-ù]+", a.lower()) if w not in STOP and len(w) > 2}
    tb = {w[:5] for w in re.findall(r"[a-zà-ù]+", b.lower()) if w not in STOP and len(w) > 2}
    return len(ta & tb)


def convert(qty, unit, to_unit):
    if qty is None or unit is None or unit == to_unit:
        return qty
    if unit == "g" and to_unit == "kg":
        return qty / 1000
    if unit == "kg" and to_unit == "g":
        return qty * 1000
    return qty


def parse_text(text, items, today=None):
    today = today or dt.date.today()
    t = text.lower().replace("’", "'")
    doubts = []
    actions = []
    mode = None
    used = {}
    for clause in re.split(r"[.;\n!?]+|\b(?:e\s+)?poi\b", t):
        if not clause.strip():
            continue
        d, clause = find_date(clause, today)
        date = (d or today).isoformat()
        # spezza dove compare un verbo, per gestire "ho messo X e ho tolto Y"
        parts = re.split(r"\b((?:ho|abbiamo|hai|ha)\s+)?(" + VERB_IN + "|" + VERB_OUT + r")\b", clause)
        # parts: [prima, aux, verbo, dopo, aux, verbo, dopo...]
        chunks = []
        if parts[0].strip(" ,e"):
            chunks.append((mode, parts[0]))
        for i in range(1, len(parts), 3):
            verb = parts[i + 1]
            mode = "out" if re.fullmatch(VERB_OUT, verb) else "in"
            chunks.append((mode, parts[i + 2] if i + 2 < len(parts) else ""))
        for cmode, chunk in chunks:
            for seg in re.split(r"(?<!\d),|,(?!\d)|\s+ed?\s+(?!mezz)(?=\S)", chunk):
                seg = re.sub(r"\b(?:nel|dal|in|dentro|fuori dal)\s+(?:freezer|congelatore|surgelatore)\b", " ", seg)
                seg = re.sub(r"^\s*(?:e|ed|ho|abbiamo|anche)\s+", "", seg)
                seg = re.sub(r"\s+(?:e|ed)\s*$", "", seg).strip(" ,")
                if not seg or len(seg) < 2:
                    continue
                qty, unit, name, note = parse_qty(seg)
                if not name:
                    continue
                if cmode is None:
                    doubts.append(f"non ho capito se «{seg}» entra o esce: l'ho messo come entrata")
                    cmode = "in"
                if cmode == "in":
                    actions.append({"type": "in", "name": name[:1].upper() + name[1:], "cat": cat_for(name),
                                    "qty": qty or 1, "unit": unit or "pz", "date": date, "item": None, "note": note})
                else:
                    best, score = None, 0
                    for it in items:
                        sc = similar(name, it["name"])
                        left = it["qty"] - used.get(it["id"], 0)
                        if left <= 0:
                            continue
                        if sc > score or (sc == score and sc > 0 and it["in_date"] < best["in_date"]):
                            best, score = it, sc
                    if not best:
                        doubts.append(f"«{name}» non è nel freezer")
                        actions.append({"type": "out", "name": name, "cat": cat_for(name), "qty": qty,
                                        "unit": unit or "pz", "date": date, "item": None, "note": ""})
                        continue
                    q = convert(qty, unit, best["unit"])
                    if q is None:
                        q = best["qty"] - used.get(best["id"], 0)
                    used[best["id"]] = used.get(best["id"], 0) + q
                    actions.append({"type": "out", "name": best["name"], "cat": best["cat"], "qty": q,
                                    "unit": best["unit"], "date": date, "item": best["id"], "note": ""})
    return {"actions": actions, "doubts": "; ".join(doubts), "engine": "locale"}
