# -*- coding: utf-8 -*-
"""سَراب — توليد صوت عربي بصوتك على جهازك (بدون كارت شاشة)."""
import argparse, hashlib, json, os, re, sys, time, wave, pathlib

APP = "Sarab"
MODEL_REPO = "KickItLikeShika/NileTTS-XTTS"
SAMPLE_RATE = 24000
MAX_TOKENS = 300          # الحد الآمن (الموديل بيرفض أكتر من ٤٠٢ توكن)
MAX_CHARS = 155           # الموديل اتدرب على ١٦٦ حرف للعربي — أكتر من كده الصوت بيتقص
CHUNK_GAP_S = 0.18        # سكتة قصيرة طبيعية بين المقاطع
DIACRITICS = "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"
ALREADY_DIACRITIZED = 0.0   # أي علامة تشكيل موجودة = النص بتاع المستخدم، مش بنلمسه

_TASHKEEL = None


def diacritic_ratio(text):
    """نسبة الحروف اللي عليها علامة تشكيل."""
    letters = sum(1 for ch in text if "\u0621" <= ch <= "\u064a" and ch not in DIACRITICS)
    marks = sum(1 for ch in text if ch in DIACRITICS)
    return marks / max(letters, 1)


def _fix_mishkal_data_paths():
    """مكتبات التشكيل بتدور على ملفات قواعد البيانات في <sys.prefix>/data،
    لكن PyInstaller بيحطها في <sys.prefix>/<اسم المكتبة>/data.
    بننسخها لمكانها المتوقع أول مرة."""
    if not getattr(sys, "frozen", False):
        return
    import glob, shutil
    base = sys.prefix
    target = os.path.join(base, "data")
    for d in glob.glob(os.path.join(base, "*", "data")):
        try:
            names = os.listdir(d)
        except Exception:
            continue
        for name in names:
            src = os.path.join(d, name)
            dst = os.path.join(target, name)
            if not os.path.isfile(src) or os.path.exists(dst):
                continue
            try:
                os.makedirs(target, exist_ok=True)
                shutil.copy2(src, dst)
            except Exception:
                pass


AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma",
              ".amr", ".aiff", ".aif", ".caf", ".mp4", ".webm", ".3gp", ".mka", ".m4b",
              ".au", ".wv", ".ape", ".mp2", ".mpga", ".ra", ".voc", ".gsm", ".ac3", ".dts")


def _write_wav_int16(path, samples):
    import numpy as np
    x = np.clip(np.asarray(samples, dtype="float32") / 32768.0, -1.0, 1.0)
    save_wav(path, x)


def prepare_reference(path):
    """يقبل أي صيغة صوت ويحوّلها wav 24k مونو جوه مجلد البرنامج. الناتج بيتخزن مؤقتًا."""
    p = pathlib.Path(path)
    if not p.exists():
        raise ValueError("ملف العيّنة مش موجود: %s" % path)
    try:
        st = p.stat()
        key = hashlib.md5(("%s|%d|%d" % (p.resolve(), st.st_size, st.st_mtime_ns)).encode()).hexdigest()[:16]
    except Exception:
        key = hashlib.md5(str(p).encode()).hexdigest()[:16]
    out = app_dir() / "ref" / (key + ".wav")
    if out.exists() and out.stat().st_size > 44:
        return str(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    last = None
    # ١) PyAV — بيفك أي صيغة (aac, wma, amr, opus, m4a …)
    try:
        import av
        import numpy as np
        with av.open(str(p)) as c:
            stream = next((s for s in c.streams if s.type == "audio"), None)
            if stream is None:
                raise ValueError("الملف مش فيه صوت")
            res = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
            parts = []
            for frame in c.decode(stream):
                for f in res.resample(frame):
                    parts.append(f.to_ndarray().reshape(-1))
            for f in res.resample(None):
                parts.append(f.to_ndarray().reshape(-1))
        if not parts:
            raise ValueError("الملف فاضي")
        _write_wav_int16(str(out), np.concatenate(parts))
        return str(out)
    except Exception as e:
        last = e

    # ٢) soundfile — بديل لو PyAV مش موجود
    try:
        import numpy as np
        import soundfile as sf
        data, sr = sf.read(str(p), always_2d=False)
        if getattr(data, "ndim", 1) > 1:
            data = data.mean(axis=1)
        if len(data) == 0:
            raise ValueError("الملف فاضي")
        if sr != SAMPLE_RATE:
            t = np.linspace(0, len(data) / sr, num=int(len(data) * SAMPLE_RATE / sr), endpoint=False)
            data = np.interp(t, np.linspace(0, len(data) / sr, num=len(data), endpoint=False), data)
        save_wav(str(out), np.asarray(data, dtype="float32"))
        return str(out)
    except Exception as e:
        last = e

    raise RuntimeError("مش قادر أقرا الصيغة دي (%s). جرّب تحوّلها لـwav. التفاصيل: %s"
                       % (p.suffix or "بدون امتداد", last))


def read_text_file(path):
    """يقرا ملف نصي بأي ترميز شائع (UTF-8 أو ويندوز عربي)."""
    for enc in ("utf-8-sig", "utf-8", "cp1256", "cp1252", "latin-1"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


DOC_EXTS = (".txt", ".md", ".markdown", ".srt", ".vtt", ".csv", ".json", ".log",
            ".docx", ".pdf", ".rtf", ".html", ".htm", ".odt", ".doc")


def read_document(path):
    """يقرا أي ملف مكتوب وي رجّع النص: txt, md, srt, docx, pdf, rtf, html, odt."""
    p = pathlib.Path(path)
    if not p.exists():
        raise ValueError("الملف مش موجود: %s" % path)
    ext = p.suffix.lower()
    if ext in (".docx",):
        import docx
        d = docx.Document(str(p))
        parts = [par.text for par in d.paragraphs]
        for tbl in d.tables:
            for row in tbl.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(x for x in parts if x.strip())
    if ext == ".pdf":
        import pypdf
        r = pypdf.PdfReader(str(p))
        return "\n".join((pg.extract_text() or "") for pg in r.pages)
    if ext == ".rtf":
        from striprtf.striprtf import rtf_to_text
        return rtf_to_text(read_text_file(str(p)))
    if ext in (".html", ".htm"):
        import html
        from html.parser import HTMLParser

        class P(HTMLParser):
            def __init__(self):
                super().__init__()
                self.out = []

            def handle_data(self, d):
                if d.strip():
                    self.out.append(d)

        par = P()
        par.feed(read_text_file(str(p)))
        return html.unescape("\n".join(par.out))
    if ext == ".odt":
        import zipfile
        import xml.etree.ElementTree as ET
        with zipfile.ZipFile(str(p)) as z:
            xml = z.read("content.xml").decode("utf-8", "replace")
        root = ET.fromstring(xml)
        texts = [el.text for el in root.iter() if el.tag.endswith("}p") and el.text]
        return "\n".join(texts)
    if ext == ".doc":
        raise RuntimeError("صيغة .doc القديمة مش مدعومة. احفظ الملف .docx أو .txt.")
    return read_text_file(str(p))


def tashkeel_available():
    try:
        from mishkal.tashkeel import TashkeelClass  # noqa
        return True
    except Exception:
        return False


def _lexicon_diacritize(text):
    """تشكيل من المعجم (تشكيل حقيقي من نص). بيرجّع (نص، تغطية)."""
    try:
        import lexicon
        lex_text, _hits = lexicon.diacritize_words(text)
        cov, _h, _t = lexicon.coverage(text)
        return lex_text, cov
    except Exception:
        return text, 0.0


def _protect(text, keep):
    """بيحط علامات مؤقتة مكان كلمات المستخدم عشان التشكيل مايلمسهاش."""
    marks = {}
    out = text
    for i, w in enumerate([k for k in (keep or []) if k and k in text]):
        ph = "QQ%dQQ" % i
        marks[ph] = w
        out = out.replace(w, ph)
    return out, marks


def _restore(text, marks):
    for ph, w in marks.items():
        text = text.replace(ph, w)
    return text


def diacritize(text, keep=None):
    """يشكّل النص تلقائيًا. كلمات المستخدم (keep) مبتتلمسش خالص."""
    global _TASHKEEL
    _fix_mishkal_data_paths()
    text, _marks = _protect(text, keep)
    # ١) المعجم الأول: تشكيل حقيقي من نصوص حقيقية
    lex_text, cov = _lexicon_diacritize(text)
    if cov >= 0.85:
        return _restore(_clean_spacing(lex_text), _marks)
    try:
        from mishkal.tashkeel import TashkeelClass
    except Exception as e:
        raise RuntimeError("التشكيل التلقائي مش متاح على الجهاز ده (مكتبة mishkal مش موجودة): "
                           + str(e))
    if _TASHKEEL is None:
        _TASHKEEL = TashkeelClass()
    # mishkal بيشيل النقطة آخر الجملة ويلزق الجمل في بعض، فبنشكّل كل جملة لوحدها ونرجّع النقطة
    parts = re.split(r"([.!?؟…۔]+)", text)
    out = []
    for part in parts:
        if not part.strip():
            continue
        if re.fullmatch(r"[.!?؟…۔]+", part):
            out.append(part)
        else:
            out.append(_TASHKEEL.tashkeel(part))
    result = _clean_spacing("".join(out))
    # ٢) المعجم بيكسب في الكلمات اللي يعرفها
    if cov > 0:
        try:
            import lexicon
            words = re.findall(r"[\u0621-\u064a\u064b-\u0652\u0670]{2,}", result)
            lex_words = re.findall(r"[\u0621-\u064a\u064b-\u0652\u0670]{2,}", lex_text)
            if len(words) == len(lex_words):
                for i, w in enumerate(lex_words):
                    if any(ch in DIACRITICS for ch in w):
                        words[i] = w
                it = iter(words)
                result = re.sub(r"[\u0621-\u064a\u064b-\u0652\u0670]{2,}", lambda m: next(it), result)
        except Exception:
            pass
    return _restore(result, _marks)


def _clean_spacing(s):
    """mishkal بيحط مسافة قبل الفاصلة والنقطة — بنشيلها."""
    s = re.sub(r"\s+([،,.!?؟؛:])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def app_dir() -> pathlib.Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    p = pathlib.Path(base) / APP
    p.mkdir(parents=True, exist_ok=True)
    return p


def model_dir() -> pathlib.Path:
    p = app_dir() / "model"
    p.mkdir(parents=True, exist_ok=True)
    return p


def model_ready() -> bool:
    d = model_dir()
    return (d / "model.pth").exists() and (d / "config.json").exists()


def download_model(progress=None):
    """ينزّل الموديل مرة واحدة. progress(الميجا_اللي_نزلت, الميجا_الكلي)."""
    d = model_dir()
    if model_ready():
        return d
    from huggingface_hub import snapshot_download
    kw = dict(repo_id=MODEL_REPO, local_dir=str(d), resume_download=True)
    if progress is not None:
        try:
            from tqdm.auto import tqdm

            class CB(tqdm):
                def update(self, n=1):
                    out = super().update(n)
                    try:
                        progress(self.n / (1024 * 1024), (self.total or 0) / (1024 * 1024))
                    except Exception:
                        pass
                    return out

            kw["tqdm_class"] = CB
        except Exception:
            pass
    snapshot_download(**kw)
    return d


def load_model(verbose=True, progress=None):
    import torch
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts
    d = download_model(progress)
    cfg = XttsConfig()
    cfg.load_json(str(d / "config.json"))
    model = Xtts.init_from_config(cfg)
    model.load_checkpoint(cfg, checkpoint_dir=str(d),
                          checkpoint_path=str(d / "model.pth"),
                          vocab_path=str(d / "vocab.json"),
                          use_deepspeed=False)
    model.to("cpu").eval()
    return model


def voice_file() -> pathlib.Path:
    return app_dir() / "voice.pt"


def get_latents(model, ref_wav: str, verbose=True):
    import torch
    vf = voice_file()
    key = f"{os.path.abspath(ref_wav)}|{os.path.getsize(ref_wav)}"
    if vf.exists():
        try:
            data = torch.load(vf, map_location="cpu", weights_only=False)
            if data.get("key") == key:
                return data["gpt"], data["spk"]
        except Exception:
            pass
    if verbose:
        print("بنجهّز بصمة صوتك من العيّنة…", flush=True)
    gpt, spk = model.get_conditioning_latents(audio_path=[ref_wav],
                                             gpt_cond_len=16, max_ref_length=18)
    torch.save({"key": key, "gpt": gpt, "spk": spk}, vf)
    return gpt, spk


# ---------- تقسيم النص ----------
_SENT_SPLIT = re.compile(r"(?<=[.!?؟…۔])\s+|\n+")
_CLAUSE_SPLIT = re.compile(r"(?<=[،,؛;:])\s+")


def _tok_count(model, text):
    """عدد التوكنز بالتوكنيزر بتاع الموديل نفسه (مش تقدير بالحروف)."""
    try:
        return len(model.tokenizer.encode(text, lang="ar"))
    except Exception:
        return int(len(text) / 1.4) + 1


def _fits(model, text, max_tokens, max_chars):
    return len(text) <= max_chars and _tok_count(model, text) <= max_tokens


def _fit(model, unit, max_tokens, max_chars=MAX_CHARS):
    """يقصّر وحدة واحدة أطول من الحد عند أقرب فاصلة، وبعدها عند المسافات."""
    if _fits(model, unit, max_tokens, max_chars):
        return [unit]
    out = []
    for clause in _CLAUSE_SPLIT.split(unit):
        clause = clause.strip()
        if not clause:
            continue
        if _fits(model, clause, max_tokens, max_chars):
            out.append(clause)
            continue
        cur = ""
        for w in clause.split():
            cand = (cur + " " + w).strip()
            if cur and not _fits(model, cand, max_tokens, max_chars):
                out.append(cur)
                cur = w
            else:
                cur = cand
        if cur:
            out.append(cur)
    return out or [unit]


def split_text(model, text, max_tokens=MAX_TOKENS, max_chars=MAX_CHARS):
    """يقسّم النص لمقاطع كل واحد أقل من الحد، على حدود الجمل — مش وسط كلمة، والتشكيل بيفضل زي ما هو."""
    units = []
    for para in (text or "").splitlines():
        for sent in _SENT_SPLIT.split(para):
            sent = sent.strip()
            if sent:
                units.extend(_fit(model, sent, max_tokens, max_chars))
    chunks, cur = [], ""
    for u in units:
        cand = (cur + " " + u).strip() if cur else u
        if cur and not _fits(model, cand, max_tokens, max_chars):
            chunks.append(cur)
            cur = u
        else:
            cur = cand
    if cur:
        chunks.append(cur)
    return chunks


def save_wav(path: str, samples):
    import numpy as np
    x = np.clip(np.asarray(samples, dtype="float32"), -1.0, 1.0)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((x * 32767.0).astype("<i2").tobytes())


def generate(text: str, ref_wav: str, out_path: str, model=None, verbose=True,
             progress=None, on_chunk=None, tashkeel=True,
             temperature=0.7, gap_s=None, max_chars=None, keep_words=None):
    """يولّد الصوت على مقاطع (الموديل بيرفض أكتر من ~٤٠٠ توكن) ويلزقهم في ملف واحد."""
    import numpy as np

    text = (text or "").strip()
    if not text:
        raise ValueError("مفيش نص.")
    if not os.path.exists(ref_wav):
        raise ValueError(f"ملف العيّنة مش موجود: {ref_wav}")
    if model is None:
        model = load_model(verbose, progress)
    gpt, spk = get_latents(model, ref_wav, verbose)

    tashkeel_error = None
    already = any(ch in DIACRITICS for ch in text)
    will_tashkeel = bool(tashkeel) and not already
    # التشكيل بيزوّد حروف، فبنقص سقف الحرف قبل التقسيم عشان المقطع يفضل تحت حد الموديل بعد التشكيل
    base_chars = max_chars or MAX_CHARS
    chunks = split_text(model, text, max_chars=(min(base_chars, 100) if will_tashkeel else base_chars))

    # التشكيل التلقائي: بيتم على كل مقطع لوحده بعد التقسيم
    if tashkeel:
        if already:
            if verbose:
                print("النص فيه تشكيل من المستخدم — مش بنلمسه.", flush=True)
        else:
            try:
                chunks = [diacritize(c, keep=keep_words).strip() for c in chunks]
            except Exception as e:
                tashkeel_error = "التشكيل التلقائي فشل: " + str(e)
                if verbose:
                    print(tashkeel_error + " — هنطبع من غير تشكيل.", flush=True)

    total = len(chunks)
    if verbose:
        print(f"النص اتقسّم لـ{total} مقطع.", flush=True)

    t0 = time.time()
    pieces = []
    gap = np.zeros(int((CHUNK_GAP_S if gap_s is None else gap_s) * SAMPLE_RATE), dtype="float32")
    for i, chunk in enumerate(chunks, 1):
        if on_chunk is not None:
            try:
                on_chunk(i, total)
            except Exception:
                pass
        if verbose:
            print(f"مقطع {i} من {total}…", flush=True)
        out = model.inference(text=chunk, language="ar",
                              gpt_cond_latent=gpt, speaker_embedding=spk,
                              temperature=temperature)
        w = np.asarray(out["wav"], dtype="float32").reshape(-1)
        if pieces:
            pieces.append(gap)
        pieces.append(w)
    secs = time.time() - t0

    wav = np.concatenate(pieces) if pieces else np.zeros(1, dtype="float32")
    save_wav(out_path, wav)
    dur = len(wav) / SAMPLE_RATE
    if verbose:
        print(f"تم: {out_path}")
        print(f"مدة الكلام: {dur:.2f} ثانية | زمن التوليد: {secs:.2f} ثانية | "
              f"السرعة: {dur / max(secs, 0.01):.2f}× الزمن الحقيقي")
    res = {"audio_s": round(dur, 2), "gen_s": round(secs, 2), "out": out_path,
           "chunks": total}
    if tashkeel_error:
        res["tashkeel_error"] = tashkeel_error
    return res


def selftest() -> int:
    ok = True
    try:
        import torch
        print("torch", torch.__version__)
    except Exception as e:
        print("torch FAILED", e); ok = False
    try:
        import TTS
        from TTS.tts.models.xtts import Xtts  # noqa
        print("TTS ok")
    except Exception as e:
        print("TTS FAILED", e); ok = False
    try:
        import soundfile, numpy, huggingface_hub  # noqa
        print("deps ok")
    except Exception as e:
        print("deps FAILED", e); ok = False
    try:
        out = diacritize("كتاب جديد")
        if not any(ch in DIACRITICS for ch in out):
            raise RuntimeError("التشكيل رجع نص من غير علامات")
        print("mishkal ok, marks=%d" % sum(1 for ch in out if ch in DIACRITICS))
    except Exception as e:
        # مش بنفشّل البناء بسببها: البرنامج بيشتغل من غير تشكيل وبيقول السبب للمستخدم
        print("mishkal WARNING", e)
    for name, mod, critical in (("av", "av", True), ("python-docx", "docx", True),
                                ("pypdf", "pypdf", True), ("striprtf", "striprtf", True),
                                ("pywebview", "webview", True), ("pyperclip", "pyperclip", False)):
        try:
            __import__(mod)
            print(name, "ok")
        except Exception as e:
            if critical:
                print(name, "FAILED", e); ok = False
            else:
                print(name, "WARNING", e)
    msg = "SELFTEST " + ("PASS" if ok else "FAIL")
    print(msg)
    for d in (os.getcwd(),):
        try:
            pathlib.Path(d, "sarab_selftest.txt").write_text(msg, encoding="utf-8")
        except Exception:
            pass
    try:
        import tempfile
        pathlib.Path(tempfile.gettempdir(), "sarab_selftest.txt").write_text(msg, encoding="utf-8")
    except Exception:
        pass
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="سَراب — صوتك على جهازك")
    ap.add_argument("--text")
    ap.add_argument("--ref")
    ap.add_argument("--out", default="out.wav")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--no-tashkeel", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.text or not a.ref:
        ap.error("لازم --text و --ref")
    res = generate(a.text, a.ref, a.out, verbose=not a.json, tashkeel=not a.no_tashkeel)
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
