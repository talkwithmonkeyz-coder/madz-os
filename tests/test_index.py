"""Unit tests for Spotlight 2.0's smart index (madz_index): extraction, incremental indexing,
words search, AI meaning search (fake embedder + fake Ollama /api/embed), fusion, OCR."""
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
import madz_index as mi  # noqa: E402

# tiny "meaning" model: words that mean the same thing share a dimension
SYN = [{"bill", "invoice", "receipt", "payment"}, {"electricity", "power", "current", "tneb", "eb"},
       {"laptop", "computer", "notebook"}, {"trip", "travel", "journey", "flight", "ticket"},
       {"recipe", "cook", "biryani", "food"}, {"code", "python", "script"}]


def fake_vec(text):
    words = set(text.lower().replace(".", " ").replace(",", " ").split())
    return [float(len(words & s)) for s in SYN] + [0.3]  # last dim: 'generic text'


def fake_embedder(texts, model, kind="doc", timeout=0):
    return [fake_vec(t) for t in texts]


def make_docx(path, text):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p>'
                                         '</w:body></w:document>')


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.docs = self.tmp / "Documents"
        (self.docs / "node_modules").mkdir(parents=True)
        (self.docs / ".secret").mkdir()
        (self.docs / "notes.md").write_text("Shopping list: milk, curd and biryani rice for Sunday.")
        (self.docs / "TNEB_0326.txt").write_text("Tamil Nadu power board. Amount due 1,240 rupees. Pay by 15 April.")
        make_docx(self.docs / "goa-plan.docx", "Goa flight on 12 Jan, hotel near Baga beach")
        (self.docs / "node_modules" / "junk.js").write_text("electricity electricity")
        (self.docs / ".secret" / "pw.txt").write_text("electricity")
        (self.docs / "bin.txt").write_bytes(b"\x00\x01\x02 electricity")
        self.cfg = dict(mi.DEFAULTS, folders=str(self.docs), ocr="no", semantic="yes", embed_model="fake")
        self.db = mi.connect(self.tmp / "index.db")

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_pass(self):
        return mi.index_pass(self.cfg, self.db, embedder=fake_embedder, force_full=True)

    def test_index_and_words_search(self):
        st = self.run_pass()
        self.assertEqual(st["added"], 4)  # notes, TNEB, docx, bin.txt (empty text, name only)
        self.assertEqual(st["vectors"], 4)
        hits = mi.keyword_search("baga beach", db=self.db)
        self.assertEqual(Path(hits[0]["path"]).name, "goa-plan.docx")
        self.assertIn("Baga", hits[0]["snippet"])
        # filename words are searchable too, skip dirs / hidden / binaries are not indexed by content
        self.assertEqual(Path(mi.keyword_search("tneb", db=self.db)[0]["path"]).name, "TNEB_0326.txt")
        paths = [Path(h["path"]).name for h in mi.keyword_search("electricity", db=self.db)]
        self.assertNotIn("junk.js", paths)
        self.assertNotIn("pw.txt", paths)
        self.assertNotIn("bin.txt", paths)

    def test_incremental_update_and_delete(self):
        self.run_pass()
        self.assertEqual(self.run_pass()["added"], 0)  # nothing changed
        time.sleep(0.01)
        (self.docs / "notes.md").write_text("Now it is about the Chennai marathon")
        os.utime(self.docs / "notes.md", (time.time() + 5, time.time() + 5))
        (self.docs / "goa-plan.docx").unlink()
        st = self.run_pass()
        self.assertEqual((st["added"], st["removed"]), (1, 1))
        self.assertTrue(mi.keyword_search("marathon", db=self.db))
        self.assertFalse(mi.keyword_search("biryani", db=self.db))
        self.assertFalse(mi.keyword_search("baga", db=self.db))
        self.assertEqual(mi.status(self.db)["files"], 3)

    def test_meaning_search_finds_without_shared_words(self):
        self.run_pass()
        cache = mi.VectorCache(self.db)
        self.assertEqual(len(cache), 4)
        hits = mi.semantic_search("electricity bill", cache=cache, embedder=fake_embedder)
        self.assertEqual(Path(hits[0]["path"]).name, "TNEB_0326.txt")
        hits = mi.semantic_search("travel tickets", cache=cache, embedder=fake_embedder)
        self.assertEqual(Path(hits[0]["path"]).name, "goa-plan.docx")
        self.assertFalse(mi.keyword_search("travel tickets", db=self.db))  # words alone can't

    def test_fuse_prefers_agreement(self):
        a = [{"path": "x", "via": "words"}, {"path": "y", "via": "words"}]
        b = [{"path": "y", "via": "meaning"}, {"path": "z", "via": "meaning"}]
        out = mi.fuse(a, b)
        self.assertEqual(out[0]["path"], "y")
        self.assertEqual(out[0]["via"], "words+meaning")

    def test_kind_filter_and_tanglish_stopwords(self):
        self.run_pass()
        self.assertEqual(mi._kind_filter("beach photo"), "image")
        self.assertFalse(mi.keyword_search("beach photo", db=self.db))  # the docx is not a photo
        hits = mi.keyword_search("ennoda biryani list enga irukku", db=self.db)
        self.assertEqual(Path(hits[0]["path"]).name, "notes.md")

    def test_battery_light_mode_skips_heavy_work(self):
        orig = mi.on_battery
        mi.on_battery = lambda: True
        try:
            st = mi.index_pass(self.cfg, self.db, embedder=fake_embedder)
        finally:
            mi.on_battery = orig
        self.assertEqual(st["added"], 4)
        self.assertEqual(st["vectors"], 0)

    def test_chunks_and_context(self):
        parts = mi.chunks_of(("word " * 50 + ". ") * 100)
        self.assertTrue(all(len(p) <= mi.CHUNK for p in parts))
        self.assertLessEqual(len(parts), mi.MAX_CHUNKS)
        self.assertEqual(mi.chunks_of("   \n\n "), [])


class FakeEmbed(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeEmbed.last = req
        body = json.dumps({"embeddings": [fake_vec(t) for t in req["input"]]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


class OllamaEmbedTest(unittest.TestCase):
    def test_embed_api_and_prefix(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), FakeEmbed)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        orig = mi._ollama_url
        mi._ollama_url = lambda: f"http://127.0.0.1:{srv.server_port}"
        try:
            v = mi.embed(["power bill"], "embeddinggemma", "query")
        finally:
            mi._ollama_url = orig
            srv.shutdown()
        self.assertEqual(len(v), 1)
        self.assertTrue(FakeEmbed.last["input"][0].startswith("task: search result | query: "))

    def test_embed_engine_down(self):
        orig = mi._ollama_url
        mi._ollama_url = lambda: "http://127.0.0.1:9"
        try:
            self.assertIsNone(mi.embed(["x"], "all-minilm", timeout=1))
        finally:
            mi._ollama_url = orig


@unittest.skipUnless(shutil.which("tesseract"), "tesseract not installed")
class OcrTest(unittest.TestCase):
    def test_reads_text_in_image(self):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            self.skipTest("Pillow not installed")
        tmp = Path(tempfile.mkdtemp())
        img = Image.new("RGB", (900, 200), "white")
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 48)
        except OSError:
            font = ImageFont.load_default()
        ImageDraw.Draw(img).text((20, 60), "WIFI PASSWORD madz2040", fill="black", font=font)
        img.save(tmp / "shot.png")
        cfg = dict(mi.DEFAULTS, folders=str(tmp), ocr="yes", semantic="no", ocr_langs="eng")
        db = mi.connect(tmp / "i.db")
        st = mi.index_pass(cfg, db, force_full=True)
        self.assertEqual(st["ocr"], 1)
        hits = mi.keyword_search("wifi password photo", db=db)
        self.assertEqual(Path(hits[0]["path"]).name, "shot.png")
        db.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=1)
