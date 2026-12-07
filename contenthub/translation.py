"""Machine translation of portal content into Hindi (same model as Project Shiksha), for text that has no Hindi yet.

Nothing is sent anywhere unless an administrator runs the Translate button (or `manage.py translate_pending`) with a translation service key in .env — the company decides
whether and which service to use. Existing Hindi text is never overwritten."""
import os

import requests

LANGS = ("hi",)
MAX_ITEMS, MAX_CHARS = 50, 20000


class TranslationError(Exception):
    pass


class AzureTranslator:
    """Microsoft Azure AI Translator (text translation REST API v3). Env: TRANSLATOR_KEY, TRANSLATOR_REGION, optional TRANSLATOR_ENDPOINT."""
    name = "azure"

    def __init__(self):
        self.key = os.environ.get("TRANSLATOR_KEY", "")
        self.region = os.environ.get("TRANSLATOR_REGION", "")
        self.endpoint = os.environ.get("TRANSLATOR_ENDPOINT", "https://api.cognitive.microsofttranslator.com").rstrip("/")
        if not self.key:
            raise TranslationError("Set TRANSLATOR_KEY (and TRANSLATOR_REGION) in .env first.")

    def translate(self, texts, lang):
        headers = {"Ocp-Apim-Subscription-Key": self.key, "Content-Type": "application/json"}
        if self.region:
            headers["Ocp-Apim-Subscription-Region"] = self.region
        r = requests.post(f"{self.endpoint}/translate", params={"api-version": "3.0", "from": "en", "to": lang, "textType": "plain"},
                          headers=headers, json=[{"Text": t} for t in texts], timeout=60)
        if r.status_code != 200:
            raise TranslationError(f"Azure Translator answered {r.status_code}: {r.text[:200]}")
        return [item["translations"][0]["text"] for item in r.json()]


class GoogleTranslator:
    """Google Cloud Translation v2. Env: GOOGLE_TRANSLATE_KEY."""
    name = "google"

    def __init__(self):
        self.key = os.environ.get("GOOGLE_TRANSLATE_KEY", "")
        if not self.key:
            raise TranslationError("Set GOOGLE_TRANSLATE_KEY in .env first.")

    def translate(self, texts, lang):
        r = requests.post("https://translation.googleapis.com/language/translate/v2", params={"key": self.key},
                          json={"q": texts, "source": "en", "target": lang, "format": "text"}, timeout=60)
        if r.status_code != 200:
            raise TranslationError(f"Google Translate answered {r.status_code}: {r.text[:200]}")
        return [t["translatedText"] for t in r.json()["data"]["translations"]]


class LocalTranslator:
    """Free, offline translation with AI4Bharat IndicTrans2 (MIT licence) running on this server — nothing leaves the company's server.
    One-time setup:  pip install -r requirements-translate.txt   (the model, ~1 GB, downloads on first use and is then cached).
    The model is "gated": accept its terms once on huggingface.co and set HF_TOKEN (a free Read token) in .env.
    Env (optional): LOCAL_TRANSLATE_MODEL (default ai4bharat/indictrans2-en-indic-dist-200M)."""
    name = "local"
    CODES = {"hi": "hin_Deva"}
    _loaded = None

    @classmethod
    def check(cls):
        """Quick test (no model loading) that the free translator is installed — so a page click answers at once."""
        try:
            import torch  # noqa: F401
            from IndicTransToolkit.processor import IndicProcessor  # noqa: F401
            from transformers import AutoModelForSeq2SeqLM  # noqa: F401
        except ImportError:
            raise TranslationError("The free translator is not installed on the server yet. Run: pip install -r requirements-translate.txt")

    def __init__(self):
        if LocalTranslator._loaded is None:
            try:
                import torch
                from IndicTransToolkit.processor import IndicProcessor
                from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            except ImportError:
                raise TranslationError("The free translator is not installed. Run: pip install -r requirements-translate.txt")
            model = os.environ.get("LOCAL_TRANSLATE_MODEL", "ai4bharat/indictrans2-en-indic-dist-200M")
            token = os.environ.get("HF_TOKEN", "").strip() or None
            try:
                tok = AutoTokenizer.from_pretrained(model, trust_remote_code=True, token=token)
                net = AutoModelForSeq2SeqLM.from_pretrained(model, trust_remote_code=True, token=token).eval()
            except OSError as exc:
                if "gated" in str(exc).lower() or "401" in str(exc) or "403" in str(exc):
                    raise TranslationError("The translation model needs a free Hugging Face access token. Open huggingface.co/%s, accept the terms, create a "
                                           "Read token (Settings → Access Tokens), put HF_TOKEN=... in the server's .env and restart." % model)
                raise TranslationError("Could not download the translation model (is the server online?): %s" % str(exc)[:200])
            LocalTranslator._loaded = (torch, IndicProcessor(inference=True), tok, net)
        self.torch, self.ip, self.tok, self.net = LocalTranslator._loaded

    _memo = {}                                  # (lang, english sentence) -> translation: the same line is only translated once per run

    def translate(self, texts, lang):
        torch = self.torch
        try:
            torch.set_num_threads(max(1, int(os.environ.get("LOCAL_TRANSLATE_THREADS", "0")) or (os.cpu_count() or 4)))
        except Exception:
            pass
        beams = max(1, int(os.environ.get("LOCAL_TRANSLATE_BEAMS", "1") or 1))     # 1 = fastest; 3 = slightly nicer but ~2-3x slower
        size = max(4, int(os.environ.get("LOCAL_TRANSLATE_BATCH", "24") or 24))
        out = []
        for chunk in _pieces(texts, per_batch=10 ** 9):
            parts = chunk["parts"]
            todo = sorted({p for p in parts if (lang, p) not in self._memo}, key=len)   # short with short = little padding = fast
            for k in range(0, len(todo), size):
                group = todo[k:k + size]
                batch = self.ip.preprocess_batch(group, src_lang="eng_Latn", tgt_lang=self.CODES[lang])
                enc = self.tok(batch, padding="longest", truncation=True, max_length=256, return_tensors="pt")
                with torch.inference_mode():
                    gen = self.net.generate(**enc, num_beams=beams, num_return_sequences=1, max_length=256, use_cache=True)
                dec = self.tok.batch_decode(gen, skip_special_tokens=True)
                for src, res in zip(group, self.ip.postprocess_batch(dec, lang=self.CODES[lang])):
                    self._memo[(lang, src)] = res
            chunk["done"] = [self._memo[(lang, p)] for p in parts]
            out.append(chunk)
        return _join(texts, out)


def _pieces(texts, per_batch=8):
    """Split texts into sentences/lines (the model works best on short text), grouped into small batches."""
    import re
    flat = []
    for i, t in enumerate(texts):
        for j, part in enumerate(re.split(r"(?<=[.!?])\s+|\n+", t)):
            if part.strip():
                flat.append((i, j, part.strip()))
    for k in range(0, len(flat), per_batch):
        group = flat[k:k + per_batch]
        yield {"idx": [(i, j) for i, j, _ in group], "parts": [x for _, _, x in group]}


def _join(texts, chunks):
    res = {}
    for c in chunks:
        for (i, j), text in zip(c["idx"], c["done"]):
            res.setdefault(i, []).append((j, text))
    return [" ".join(t for _, t in sorted(res.get(i, []))) or texts[i] for i in range(len(texts))]


ENGINES = {"local": LocalTranslator, "azure": AzureTranslator, "google": GoogleTranslator}


def batches(texts):
    batch, chars = [], 0
    for t in texts:
        if batch and (len(batch) >= MAX_ITEMS or chars + len(t) > MAX_CHARS):
            yield batch
            batch, chars = [], 0
        batch.append(t)
        chars += len(t)
    if batch:
        yield batch


def translate_all(engine, texts, lang):
    """Translate a list of texts (order kept)."""
    out = []
    for batch in batches(texts):
        got = engine.translate(batch, lang)
        if len(got) != len(batch):
            raise TranslationError("The translation service returned a different number of items.")
        out.extend(got)
    return out



# ---------------------------------------------------------------- what is missing, and filling it
# (model, Hindi-field base names). The English field is `base`, the Hindi one `base_hi`.
def content_models():
    from .models import Activity, Announcement, Event, JobOpening, NewJoiner, DailyThought, Resource
    return [(Announcement, ("title", "summary", "body")), (Resource, ("title", "summary")), (Event, ("title", "summary")),
            (JobOpening, ("title", "summary")), (NewJoiner, ("title", "summary")), (DailyThought, ("title", "summary")), (Activity, ("title", "summary"))]


def pending_jobs(lang="hi", models=None):
    """[(object, field, english text)] for every EMPTY Hindi field of every content record."""
    out = []
    for model, bases in (models or content_models()):
        for obj in model.objects.all().iterator():
            for base in bases:
                text = getattr(obj, base, "")
                if text and text.strip() and not getattr(obj, "%s_%s" % (base, lang)):
                    out.append((obj, "%s_%s" % (base, lang), text))
    return out


def known_translations(lang="hi"):
    """{english text: translation} of everything already translated, so a repeated line is COPIED, never translated again."""
    known = {}
    for model, bases in content_models():
        for base in bases:
            for en, tr in model.objects.exclude(**{"%s_%s" % (base, lang): ""}).exclude(**{base: ""}).values_list(base, "%s_%s" % (base, lang)):
                if en and tr and en.strip() and tr.strip():
                    known.setdefault(en.strip(), tr)
    return known


def fill_missing(engine, lang="hi", jobs=None):
    """Translate and save the empty Hindi fields. Existing Hindi is never touched. Returns the number of texts saved."""
    from django.db import transaction
    jobs = pending_jobs(lang) if jobs is None else jobs
    if not jobs:
        return 0
    known = known_translations(lang)
    todo = list(dict.fromkeys(j[2] for j in jobs if j[2].strip() not in known))      # each distinct line once
    fresh = dict(zip(todo, translate_all(engine, todo, lang))) if todo else {}
    done = [known.get(j[2].strip()) or fresh.get(j[2]) or j[2] for j in jobs]
    n = 0
    with transaction.atomic():
        for (obj, field, _), text in zip(jobs, done):
            if text and text.strip():
                limit = getattr(obj._meta.get_field(field), "max_length", None)
                if limit and len(text) > limit:
                    text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:- ") or text[:limit]
                obj.__class__.objects.filter(pk=obj.pk).update(**{field: text})        # update(): no signals, no approval-status change
                n += 1
    return n


def coverage():
    """[(label, items, percent with Hindi)] for the status table."""
    rows = []
    for model, bases in content_models():
        for base in bases:
            qs = model.objects.exclude(**{base: ""})
            total = qs.count()
            if total:
                rows.append(("%s - %s" % (model._meta.verbose_name.title(), base.replace("_", " ")), total, round(100 * qs.exclude(**{"%s_hi" % base: ""}).count() / total)))
    return rows


# ---------------------------------------------------------------- automatic, in the background, after every save
# The work runs in its OWN process (manage.py translate_pending), not in a thread of the web server, and reports a heartbeat so the
# admin page can tell "still working" from "stopped".
import subprocess
import sys
import threading
import time

_lock = threading.Lock()
STALE_AFTER = 90


def auto_engine():
    """The engine named in AUTO_TRANSLATE (local / azure / google), or None when translation is off."""
    name = os.environ.get("AUTO_TRANSLATE", "").strip().lower()
    return name if name in ENGINES else None


STATUS_FILE = "translation_status.json"


def _var_dir():
    from django.conf import settings
    return str(getattr(settings, "VAR_DIR", settings.BASE_DIR))


def _status_path():
    return os.path.join(_var_dir(), STATUS_FILE)


def set_status(**kw):
    import json
    cur = _read_status()
    cur.update(kw, updated=time.strftime("%d %b %H:%M:%S"), heartbeat=time.time())
    try:
        tmp = _status_path() + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(cur, f)
        os.replace(tmp, _status_path())
    except OSError:
        pass


def _read_status():
    import json
    try:
        with open(_status_path(), encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def is_alive(status=None):
    st = _read_status() if status is None else status
    return st.get("state") == "working" and time.time() - float(st.get("heartbeat") or 0) < STALE_AFTER


def get_status():
    st = _read_status()
    if st.get("state") == "working" and not is_alive(st):
        st.update(state="stopped", message="The translator stopped before it finished (the server was restarted or the process ended). Press the button to start it again.")
    return st


def start_background():
    """Start the translator process unless one is already running. Returns True when a new one was started."""
    with _lock:
        if is_alive():
            return False
        from django.conf import settings
        manage = os.path.join(str(settings.BASE_DIR), "manage.py")
        set_status(state="working", message="Starting the translator...", error="", pid=None)
        try:
            log = open(os.path.join(_var_dir(), "translation.log"), "ab")
            kw = {"cwd": str(settings.BASE_DIR), "stdin": subprocess.DEVNULL, "stdout": log, "stderr": log}
            if os.name == "nt":
                kw["creationflags"] = 0x00000008 | 0x00000200            # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            else:
                kw["start_new_session"] = True
            proc = subprocess.Popen([sys.executable, manage, "translate_pending"], **kw)
            set_status(pid=proc.pid)
        except Exception as exc:
            set_status(state="error", message="The translator could not be started.", error="%s: %s" % (type(exc).__name__, exc))
            return False
        return True


def schedule():
    """Something was saved: a few seconds later make sure the translator process is running (only when AUTO_TRANSLATE is set)."""
    if not auto_engine() or os.environ.get("VONE_NO_TRANSLATE_SPAWN"):
        return
    if is_alive():
        return
    t = threading.Timer(5, start_background)
    t.daemon = True
    t.start()


def run_pending(log=None, engine=None):
    """What the translator process does: fill every empty Hindi field, reporting progress. Returns the count."""
    say = log or (lambda m: None)
    stop = threading.Event()

    def beat():
        while not stop.wait(10):
            set_status(state="working")
    threading.Thread(target=beat, daemon=True).start()
    try:
        if engine is None:
            name = auto_engine()
            if not name:
                raise TranslationError("Translation is switched off (AUTO_TRANSLATE is not set in the .env file).")
            set_status(state="working", message="Loading the translator (the first time it downloads about 1 GB - this can take several minutes)...", error="")
            say("loading engine %s" % name)
            engine = ENGINES[name]()
        total = 0
        for _round in range(5):                                         # text saved while we worked is picked up next round
            jobs = pending_jobs("hi")
            if not jobs:
                break
            set_status(state="working", message="Translating %d texts into Hindi (%d done)..." % (len(jobs), total))
            total += fill_missing(engine, "hi", jobs)
        set_status(state="idle", message="Finished: %d texts translated." % total, error="")
        say("finished: %d" % total)
        return total
    except Exception as exc:
        import traceback
        tb = traceback.format_exc()
        set_status(state="error", message="Stopped because of an error.", error=("%s: %s" % (type(exc).__name__, exc))[:600] + "\n" + tb[-700:])
        raise
    finally:
        stop.set()
