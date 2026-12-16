"""Madz Smart Index - the brain behind Spotlight 2.0.

A tiny, private, fully-local file index (no baloo, no daemon that never sleeps):

* walks only the folders you choose (Documents, Desktop, Pictures, Downloads...)
* pulls text out of documents (txt/md/code, PDF, DOCX/ODT/PPTX/XLSX...)
* reads the words inside photos and screenshots with OCR (tesseract, English + Tamil)
* stores everything in one SQLite file with full-text search (FTS5, instant)
* adds local AI "meaning" vectors through the Ollama engine, so
  "bill for the laptop I bought" finds invoice_0423.pdf even without matching words

It runs as a low-priority systemd *user* timer (nice 19, idle I/O, CPU capped),
re-reads only files that changed, and skips the heavy parts (OCR, AI vectors)
while the laptop is on battery. Nothing ever leaves the computer.
"""
from __future__ import annotations

import array
import configparser
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Iterable

HOME = Path.home()
USER_CONF = HOME / ".config" / "madz" / "index.conf"
SYSTEM_CONF = Path("/etc/madz/index.conf")
DB_PATH = HOME / ".local" / "share" / "madz" / "index.db"

DEFAULTS = {
    "enabled": "yes",
    "folders": "~/Documents, ~/Desktop, ~/Pictures, ~/Downloads",
    "ocr": "yes",                    # read text inside photos / screenshots
    "ocr_langs": "eng+tam",          # tesseract languages
    "semantic": "yes",               # AI meaning search through the local engine
    "embed_model": "auto",           # auto = embeddinggemma (multilingual) or all-minilm on small PCs
    "max_file_mb": "25",
    "run_budget_s": "600",           # stop a pass after this long, continue next time
    "on_battery": "light",           # light = text only, no OCR/AI on battery; full; skip
}

TEXT_EXT = {
    ".txt", ".md", ".markdown", ".rst", ".org", ".tex", ".csv", ".tsv", ".log", ".json", ".yaml", ".yml",
    ".toml", ".ini", ".conf", ".cfg", ".xml", ".html", ".htm", ".css", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".sh", ".bash", ".zsh", ".c", ".h", ".cpp", ".hpp", ".cc", ".java", ".kt", ".go", ".rs", ".rb", ".php",
    ".swift", ".lua", ".sql", ".r", ".m", ".dart", ".vue", ".svelte", ".srt", ".vtt",
}
OFFICE_EXT = {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods", ".epub"}
PDF_EXT = {".pdf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
SKIP_DIRS = {"node_modules", "__pycache__", "venv", ".venv", "site-packages", "target", "build", "dist",
             ".git", ".cache", "Trash", ".Trash", "lost+found", "snap", ".local", ".var"}

CHUNK = 900          # characters per searchable chunk
MAX_CHUNKS = 40      # per file, keeps huge books from flooding the index
MAX_TEXT = CHUNK * MAX_CHUNKS


# --------------------------------------------------------------------------- config

def load_config() -> dict:
    cp = configparser.ConfigParser()
    cp.read([SYSTEM_CONF, USER_CONF])
    cfg = dict(DEFAULTS)
    if cp.has_section("index"):
        cfg.update({k: v for k, v in cp.items("index")})
    return cfg


def save_setting(key: str, value: str) -> None:
    cp = configparser.ConfigParser()
    cp.read(USER_CONF)
    if not cp.has_section("index"):
        cp.add_section("index")
    cp.set("index", key, value)
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    with open(USER_CONF, "w") as f:
        cp.write(f)


def yes(v: str) -> bool:
    return str(v).strip().lower() in ("yes", "on", "true", "1")


def folders(cfg: dict) -> list[Path]:
    out = []
    for raw in re.split(r"[,:\n]", cfg["folders"]):
        raw = raw.strip()
        if raw:
            p = Path(os.path.expanduser(raw))
            if p.is_dir():
                out.append(p)
    return out


def on_battery() -> bool:
    ps = Path("/sys/class/power_supply")
    try:
        mains = [d for d in ps.iterdir() if (d / "type").read_text().strip() == "Mains"]
        if not mains:
            return False  # desktop PC
        return not any((d / "online").read_text().strip() == "1" for d in mains)
    except OSError:
        return False


# --------------------------------------------------------------------------- database

def connect(path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, mtime REAL, size INTEGER, kind TEXT,
                                         indexed_at REAL, ocr INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, path TEXT, ord INTEGER, text TEXT,
                                          vec BLOB, model TEXT);
        CREATE INDEX IF NOT EXISTS chunks_path ON chunks(path);
        CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(name, text, tokenize='unicode61 remove_diacritics 2');
        CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    return db


def _drop_file(db: sqlite3.Connection, path: str) -> None:
    ids = [r[0] for r in db.execute("SELECT id FROM chunks WHERE path=?", (path,))]
    if ids:
        db.executemany("DELETE FROM fts WHERE rowid=?", [(i,) for i in ids])
        db.execute("DELETE FROM chunks WHERE path=?", (path,))
    db.execute("DELETE FROM files WHERE path=?", (path,))


# --------------------------------------------------------------------------- text extraction

def kind_of(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in TEXT_EXT:
        return "text"
    if ext in PDF_EXT:
        return "pdf"
    if ext in OFFICE_EXT:
        return "office"
    if ext in IMAGE_EXT:
        return "image"
    return None


def _strip_xml(raw: str) -> str:
    raw = re.sub(r"</(w:p|text:p|a:p|p|div|h\d|li|row|table:table-row)>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
        raw = raw.replace(a, b)
    return raw


def extract_office(path: Path) -> str:
    parts = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        wanted = [n for n in names if n in ("word/document.xml", "content.xml", "xl/sharedStrings.xml")
                  or re.match(r"ppt/slides/slide\d+\.xml$", n)
                  or (path.suffix.lower() == ".epub" and n.endswith((".xhtml", ".html")))]
        for n in sorted(wanted)[:60]:
            parts.append(_strip_xml(z.read(n)[:4_000_000].decode("utf-8", "ignore")))
            if sum(map(len, parts)) > MAX_TEXT * 2:
                break
    return "\n".join(parts)


def extract_pdf(path: Path) -> str:
    if not shutil.which("pdftotext"):
        return ""
    r = subprocess.run(["pdftotext", "-q", "-l", "40", "-enc", "UTF-8", str(path), "-"],
                       capture_output=True, timeout=60)
    return r.stdout.decode("utf-8", "ignore")


def extract_image(path: Path, langs: str = "eng+tam") -> str:
    """OCR the words inside a photo/screenshot. Missing language packs fall back to English."""
    if not shutil.which("tesseract"):
        return ""
    for lang in (langs, "eng"):
        try:
            r = subprocess.run(["nice", "-n", "19", "tesseract", str(path), "-", "-l", lang, "--psm", "3"],
                               capture_output=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if r.returncode == 0:
            txt = r.stdout.decode("utf-8", "ignore")
            # drop OCR noise: keep lines that have at least one real word
            lines = [ln.strip() for ln in txt.splitlines() if re.search(r"\w{3,}", ln)]
            return "\n".join(lines)
    return ""


def extract(path: Path, kind: str, cfg: dict | None = None) -> str:
    cfg = cfg or DEFAULTS
    try:
        if kind == "text":
            with open(path, "rb") as f:
                raw = f.read(MAX_TEXT * 2)
            if b"\x00" in raw[:4096]:
                return ""  # binary pretending to be text
            text = raw.decode("utf-8", "ignore")
            if path.suffix.lower() in (".html", ".htm", ".xml"):
                text = _strip_xml(text)
            return text
        if kind == "pdf":
            return extract_pdf(path)
        if kind == "office":
            return extract_office(path)
        if kind == "image":
            return extract_image(path, cfg.get("ocr_langs", "eng+tam"))
    except (OSError, zipfile.BadZipFile, subprocess.TimeoutExpired, KeyError, RuntimeError):
        return ""
    return ""


def chunks_of(text: str) -> list[str]:
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()[:MAX_TEXT]
    if not text:
        return []
    out, i = [], 0
    while i < len(text) and len(out) < MAX_CHUNKS:
        j = min(len(text), i + CHUNK)
        if j < len(text):  # end on a sentence / line / word boundary
            cut = max(text.rfind("\n", i + CHUNK // 2, j), text.rfind(". ", i + CHUNK // 2, j))
            if cut <= i:
                cut = text.rfind(" ", i + CHUNK // 2, j)
            j = cut + 1 if cut > i else j
        out.append(text[i:j].strip())
        i = j
    return [c for c in out if c]


def pretty_name(path: str) -> str:
    """'tax_invoice-2026_04.pdf' -> 'tax invoice 2026 04 pdf' so filenames are searchable words."""
    return re.sub(r"[_\-.]+", " ", os.path.basename(path))


# --------------------------------------------------------------------------- local AI vectors

def _ai():
    try:
        import madz_ai  # noqa: PLC0415
        return madz_ai
    except Exception:
        return None


def embed_model(cfg: dict) -> str:
    m = cfg.get("embed_model", "auto")
    if m and m != "auto":
        return m
    ai = _ai()
    ram = ai.ram_gb() if ai else 8
    # embeddinggemma: 300M params, 100+ languages (Tamil too), ~620 MB.
    # all-minilm: 23M params, ~46 MB, English - for small/old PCs.
    return "embeddinggemma" if ram >= 6 else "all-minilm"


def _ollama_url() -> str:
    ai = _ai()
    try:
        return ai.load_config()["ollama_url"] if ai else "http://127.0.0.1:11434"
    except Exception:
        return "http://127.0.0.1:11434"


def _prefix(model: str, kind: str) -> str:
    if "embeddinggemma" in model:
        return "task: search result | query: " if kind == "query" else "title: none | text: "
    if "nomic" in model:
        return "search_query: " if kind == "query" else "search_document: "
    return ""


def embed(texts: list[str], model: str, kind: str = "doc", timeout: float = 120) -> list[list[float]] | None:
    """Vectors from the local Ollama engine (/api/embed). None if the engine/model isn't there."""
    if not texts:
        return []
    payload = {"model": model, "input": [_prefix(model, kind) + t[:2000] for t in texts],
               "keep_alive": "5m", "truncate": True}
    req = urllib.request.Request(_ollama_url() + "/api/embed", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            vecs = json.load(r).get("embeddings")
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return vecs if vecs and len(vecs) == len(texts) else None


def _norm(v: Iterable[float]) -> array.array:
    a = array.array("f", v)
    n = math.sqrt(sum(x * x for x in a)) or 1.0
    return array.array("f", (x / n for x in a))


def ensure_embed_model(cfg: dict) -> str | None:
    """Make sure the small embedding model is installed (downloads once, ~46-620 MB)."""
    ai = _ai()
    model = embed_model(cfg)
    if not ai:
        return None
    acfg = ai.load_config()
    if not ai.ollama_up(acfg):
        return None
    have = ai.ollama_models(acfg)
    if any(h == model or h.startswith(model + ":") for h in have):
        return model
    if not yes(acfg.get("auto_download", "yes")):
        return None
    if Path("/run/live/medium").exists() and not Path("/var/lib/madz/firstboot-done").exists():
        return None  # live USB session: don't fill the RAM disk with a model just for search
    return model if ai.pull_model(acfg, model, progress=lambda *_: None) else None


# --------------------------------------------------------------------------- indexing

def walk(roots: list[Path], max_bytes: int) -> Iterable[tuple[Path, os.stat_result, str]]:
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS]
            for fn in filenames:
                if fn.startswith("."):
                    continue
                p = Path(dirpath) / fn
                k = kind_of(p)
                if not k:
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if 0 < st.st_size <= max_bytes:
                    yield p, st, k


def index_pass(cfg: dict | None = None, db: sqlite3.Connection | None = None,
               roots: list[Path] | None = None, log: Callable[[str], None] = lambda _m: None,
               embedder: Callable[[list[str], str, str], list | None] | None = None,
               force_full: bool = False) -> dict:
    """One incremental pass. Returns counters. Safe to stop at any time (commits as it goes)."""
    cfg = cfg or load_config()
    db = db or connect()
    roots = roots if roots is not None else folders(cfg)
    embedder = embedder or embed
    battery = on_battery() and not force_full
    mode = cfg.get("on_battery", "light")
    if battery and mode == "skip":
        log("on battery: skipping this pass")
        return {"skipped": 1}
    heavy_ok = not battery or mode == "full"
    do_ocr = yes(cfg["ocr"]) and heavy_ok
    budget = time.time() + float(cfg.get("run_budget_s", 600))
    max_bytes = int(float(cfg["max_file_mb"]) * 1024 * 1024)
    stats = {"seen": 0, "added": 0, "removed": 0, "ocr": 0, "vectors": 0}

    known = {r[0]: (r[1], r[2], r[3]) for r in db.execute("SELECT path, mtime, size, ocr FROM files")}
    seen = set()
    for p, st, k in walk(roots, max_bytes):
        sp = str(p)
        seen.add(sp)
        stats["seen"] += 1
        old = known.get(sp)
        needs_ocr = k == "image" and do_ocr
        if old and old[0] == st.st_mtime and old[1] == st.st_size and (not needs_ocr or old[2]):
            continue
        if time.time() > budget:
            log("time budget used: continuing next pass")
            break
        text = extract(p, k, cfg) if (k != "image" or needs_ocr) else ""
        _drop_file(db, sp)
        pieces = chunks_of(text) or [""]
        name = pretty_name(sp)
        for i, c in enumerate(pieces):
            cur = db.execute("INSERT INTO chunks(path, ord, text) VALUES(?,?,?)", (sp, i, c))
            db.execute("INSERT INTO fts(rowid, name, text) VALUES(?,?,?)", (cur.lastrowid, name, c))
        db.execute("INSERT INTO files VALUES(?,?,?,?,?,?)",
                   (sp, st.st_mtime, st.st_size, k, time.time(), 1 if needs_ocr else 0))
        stats["added"] += 1
        stats["ocr"] += 1 if needs_ocr and text else 0
        if stats["added"] % 25 == 0:
            db.commit()
            log(f"indexed {stats['added']} files…")
    db.commit()

    # forget files that were deleted / moved out of the chosen folders
    if time.time() <= budget:
        for sp in set(known) - seen:
            _drop_file(db, sp)
            stats["removed"] += 1
        db.commit()

    # AI meaning vectors for new chunks (only when the engine is around and we're on power)
    if yes(cfg["semantic"]) and heavy_ok:
        model = embed_model(cfg) if embedder is not embed else ensure_embed_model(cfg)
        if model:
            db.execute("UPDATE chunks SET vec=NULL WHERE model IS NOT NULL AND model<>?", (model,))
            while time.time() < budget:
                rows = db.execute("SELECT id, path, text FROM chunks WHERE vec IS NULL LIMIT 16").fetchall()
                if not rows:
                    break
                vecs = embedder([f"{pretty_name(r[1])}\n{r[2]}" for r in rows], model, "doc")
                if not vecs:
                    log("AI engine busy/unavailable: vectors next pass")
                    break
                db.executemany("UPDATE chunks SET vec=?, model=? WHERE id=?",
                               [(_norm(v).tobytes(), model, r[0]) for r, v in zip(rows, vecs)])
                db.commit()
                stats["vectors"] += len(rows)
    db.execute("INSERT OR REPLACE INTO meta VALUES('last_run', ?)", (str(time.time()),))
    db.commit()
    return stats


def status(db: sqlite3.Connection | None = None) -> dict:
    db = db or connect()
    q = lambda s: db.execute(s).fetchone()[0]  # noqa: E731
    last = db.execute("SELECT v FROM meta WHERE k='last_run'").fetchone()
    return {
        "files": q("SELECT COUNT(*) FROM files"),
        "photos_read": q("SELECT COUNT(*) FROM files WHERE kind='image' AND ocr=1"),
        "chunks": q("SELECT COUNT(*) FROM chunks"),
        "with_ai_vectors": q("SELECT COUNT(*) FROM chunks WHERE vec IS NOT NULL"),
        "last_run": float(last[0]) if last else None,
    }


# --------------------------------------------------------------------------- search

STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "my", "me", "i", "with", "that",
        "where", "what", "find", "show", "file", "files", "photo", "photos", "pic", "about", "from",
        "enga", "irukku", "en", "oda", "la", "le", "andha", "ennoda", "kaattu", "kandupidi", "edhu"}


def _fts_query(q: str, mode: str) -> str | None:
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 1]
    keep = [w for w in words if w not in STOP] or words
    if not keep:
        return None
    return f" {mode} ".join(f'"{w}"*' for w in keep[:8])


def _snippet(text: str, q: str, width: int = 90) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 2 and w not in STOP]
    low = text.lower()
    pos = min([low.find(w) for w in words if low.find(w) >= 0] or [0])
    start = max(0, pos - width // 3)
    s = text[start:start + width]
    return ("…" if start else "") + s + ("…" if start + width < len(text) else "")


def _kind_filter(q: str) -> str | None:
    ql = q.lower()
    if re.search(r"\b(photo|photos|pic|pics|picture|image|screenshot|selfie|padam|foto)\b", ql):
        return "image"
    if re.search(r"\bpdf\b", ql):
        return "pdf"
    return None


def keyword_search(q: str, limit: int = 8, db: sqlite3.Connection | None = None) -> list[dict]:
    """Instant full-text search over filenames, documents and photo text (BM25)."""
    db = db or connect()
    kind = _kind_filter(q)
    out, seen = [], set()
    for mode in ("AND", "OR"):
        fq = _fts_query(q, mode)
        if not fq:
            break
        try:
            rows = db.execute(
                "SELECT c.path, c.text, f.kind, bm25(fts, 4.0, 1.0) AS r FROM fts "
                "JOIN chunks c ON c.id = fts.rowid JOIN files f ON f.path = c.path "
                "WHERE fts MATCH ? ORDER BY r LIMIT ?", (fq, limit * 6)).fetchall()
        except sqlite3.OperationalError:
            rows = []
        for path, text, k, r in rows:
            if path in seen or (kind and k != kind) or not os.path.exists(path):
                continue
            seen.add(path)
            out.append({"path": path, "kind": k, "snippet": _snippet(text, q), "score": -r, "via": "words"})
            if len(out) >= limit:
                return out
        if out:
            break
    return out


class VectorCache:
    """All chunk vectors in RAM (float32), loaded once per Spotlight window. Uses numpy when present."""

    def __init__(self, db: sqlite3.Connection | None = None):
        self.db = db or connect()
        rows = self.db.execute("SELECT c.id, c.path, c.text, c.vec, c.model, f.kind FROM chunks c "
                               "JOIN files f ON f.path=c.path WHERE c.vec IS NOT NULL").fetchall()
        self.model = rows[0][4] if rows else None
        self.meta = [(r[1], r[2], r[5]) for r in rows]
        try:
            import numpy as np  # noqa: PLC0415
            self.np = np
            self.mat = np.vstack([np.frombuffer(r[3], dtype=np.float32) for r in rows]) if rows else None
        except Exception:
            self.np = None
            self.mat = [array.array("f", r[3]) for r in rows]

    def __len__(self):
        return len(self.meta)

    def search(self, qvec: list[float], limit: int = 8, kind: str | None = None) -> list[dict]:
        if not self.meta:
            return []
        qv = _norm(qvec)
        if self.np is not None:
            scores = self.mat @ self.np.frombuffer(qv.tobytes(), dtype=self.np.float32)
            order = self.np.argsort(-scores)[: limit * 8].tolist()
            scores = scores.tolist()
        else:
            scores = [sum(a * b for a, b in zip(v, qv)) for v in self.mat]
            order = sorted(range(len(scores)), key=lambda i: -scores[i])[: limit * 8]
        out, seen = [], set()
        # only close matches: absolute floor + within reach of the best hit (no "everything is related")
        floor = max(0.3, (scores[order[0]] if order else 0) - 0.15)
        for i in order:
            path, text, k = self.meta[i]
            if path in seen or (kind and k != kind) or scores[i] < floor:
                continue
            seen.add(path)
            out.append({"path": path, "kind": k, "snippet": text, "score": float(scores[i]), "via": "meaning"})
            if len(out) >= limit:
                break
        return out


def semantic_search(q: str, limit: int = 8, cache: VectorCache | None = None,
                    embedder: Callable | None = None) -> list[dict]:
    cache = cache or VectorCache()
    if not len(cache):
        return []
    vecs = (embedder or embed)([q], cache.model, "query", 8)
    if not vecs:
        return []
    res = cache.search(vecs[0], limit, _kind_filter(q))
    for r in res:
        r["snippet"] = _snippet(r["snippet"], q)
    return res


def fuse(*lists: list[dict], limit: int = 6) -> list[dict]:
    """Reciprocal-rank fusion: a file that both the words and the meaning agree on wins."""
    score: dict[str, float] = {}
    best: dict[str, dict] = {}
    for lst in lists:
        for rank, r in enumerate(lst):
            score[r["path"]] = score.get(r["path"], 0) + 1 / (60 + rank)
            if r["path"] not in best:
                best[r["path"]] = dict(r)
            elif best[r["path"]]["via"] != r["via"]:
                best[r["path"]]["via"] = "words+meaning"
    return [best[p] for p in sorted(score, key=lambda p: -score[p])][:limit]


def context_for_ai(q: str, limit: int = 3) -> str:
    """Short 'files on this PC that look relevant' block for Madz AI answers (RAG)."""
    try:
        hits = keyword_search(q, limit)
    except Exception:
        return ""
    if not hits:
        return ""
    lines = ["Files on this computer that may be relevant (from the Madz index):"]
    for h in hits:
        lines.append(f"- {h['path']}: {h['snippet']}")
    return "\n".join(lines)
