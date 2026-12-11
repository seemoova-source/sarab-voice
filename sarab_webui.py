# -*- coding: utf-8 -*-
"""سَراب فويس — واجهة pywebview فوق محرك sarab_voice."""
import json, os, pathlib, shutil, subprocess, sys, threading, time, wave
import webview

import sarab_voice as core

APP_TITLE = "سَراب فويس"
HERE = pathlib.Path(__file__).resolve().parent
WEB = HERE / "webui"

# في نسخة exe واحدة، الملفات بتتفك في sys._MEIPASS
if getattr(sys, "frozen", False):
    WEB = pathlib.Path(getattr(sys, "_MEIPASS", HERE)) / "webui"


def _cfg_path():
    return core.app_dir() / "ui-config.json"


def _load_cfg():
    try:
        return json.loads(_cfg_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cfg(d):
    try:
        _cfg_path().write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def peaks_of(path, n=160):
    """مصغّر للموجة عشان ترسم في الواجهة."""
    try:
        import numpy as np
        import soundfile as sf
        data, sr = sf.read(path, always_2d=False)
        if getattr(data, "ndim", 1) > 1:
            data = data.mean(axis=1)
        data = np.asarray(data, dtype="float32")
        if data.size == 0:
            return []
        step = max(1, data.size // n)
        out = []
        for i in range(n):
            seg = data[i * step:(i + 1) * step]
            if seg.size == 0:
                out.append(0.0)
            else:
                out.append(float(min(1.0, abs(seg).max())))
        m = max(out) or 1.0
        return [round(v / m, 3) for v in out]
    except Exception:
        return []


def _fake():
    return os.environ.get("SARAB_FAKE") == "1"


class Api:
    def __init__(self):
        self.cfg = _load_cfg()
        self.window = None
        self.state = {"stage": 0, "pct": 0, "msg": "", "done": False,
                      "error": None, "out": None, "audio_s": 0, "gen_s": 0,
                      "chunks": 0, "refPeaks": None, "outPeaks": None}
        self.model = None
        self.busy = False
        self.last_out = None
        self._lock = threading.Lock()

    # ---------- helpers ----------
    def _voices(self):
        v = self.cfg.get("voices") or []
        out = []
        for item in v:
            if os.path.exists(item.get("path", "")):
                out.append({"path": item["path"], "name": item.get("name") or os.path.basename(item["path"]),
                            "peaks": peaks_of(item["path"]) if item.get("peaks") is None else item["peaks"]})
        return out

    def _store_voice(self, path):
        v = self.cfg.get("voices") or []
        if not any(x.get("path") == path for x in v):
            v.append({"path": path, "name": os.path.basename(path)})
            self.cfg["voices"] = v
        self.cfg["current"] = path
        _save_cfg(self.cfg)
        return self._voices()

    def _out_path(self):
        return str(core.app_dir() / "sarab_out.wav")

    # ---------- api ----------
    def init(self):
        cur = self.cfg.get("current")
        voices = self._voices()
        if not cur and voices:
            cur = voices[0]["path"]
        try:
            ref = peaks_of(core.prepare_reference(cur)) if cur else None
        except Exception:
            ref = peaks_of(cur) if cur else None
        return {
            "voices": voices,
            "current": cur,
            "refPeaks": ref,
            "model_ready": _fake() or core.model_ready(),
            "settings": self.cfg.get("settings") or {},
            "words": self.cfg.get("words") or [],
            "text": self.cfg.get("last_text") or "",
            "title": APP_TITLE,
        }

    def save_settings(self, s):
        self.cfg["settings"] = s or {}
        _save_cfg(self.cfg)
        return {"ok": True}

    def select_voice(self, path):
        if not path:
            return {"peaks": []}
        try:
            ready = core.prepare_reference(path)
        except Exception as e:
            return {"peaks": [], "error": str(e)}
        self.cfg["current"] = path
        _save_cfg(self.cfg)
        return {"peaks": peaks_of(ready)}

    def add_voice(self):
        res = self.window.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=False,
            file_types=("كل ملفات الصوت (*.wav;*.mp3;*.m4a;*.aac;*.ogg;*.oga;*.opus;*.flac;*.wma;*.amr;*.aiff;*.aif;*.caf;*.mp4;*.m4a;*.webm;*.3gp;*.mka;*.mp2;*.ac3;*.au;*.wv)", "كل الملفات (*.*)"))
        if not res:
            return {"cancelled": True}
        path = res[0] if isinstance(res, (list, tuple)) else res
        try:
            ready = core.prepare_reference(path)
        except Exception as e:
            return {"error": str(e)}
        voices = self._store_voice(path)
        return {"voices": voices, "current": path, "peaks": peaks_of(ready)}

    def open_text_file(self):
        res = self.window.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=False,
            file_types=("كل الملفات المكتوبة (*.txt;*.md;*.srt;*.docx;*.pdf;*.rtf;*.html;*.odt;*.csv)", "كل الملفات (*.*)"))
        if not res:
            return {"cancelled": True}
        path = res[0] if isinstance(res, (list, tuple)) else res
        try:
            return {"text": core.read_document(path), "path": path}
        except Exception as e:
            return {"error": "مش قادر أقرا الملف: %s" % e}

    def start(self, payload):
        if self.busy:
            return {"ok": False, "error": "فيه توليد شغال بالفعل."}
        text = (payload or {}).get("text", "")
        ref = self.cfg.get("current")
        if not text.strip():
            return {"ok": False, "error": "النص فاضي."}
        if not ref or not os.path.exists(ref):
            return {"ok": False, "error": "اختار ملف عيّنة صوتك الأول."}
        try:
            ref = core.prepare_reference(ref)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self.cfg["last_text"] = text
        _save_cfg(self.cfg)
        with self._lock:
            self.state = {"stage": 1, "pct": 0, "msg": "بنجهّز الموديل…", "done": False,
                          "error": None, "out": None, "audio_s": 0, "gen_s": 0,
                          "chunks": 0, "refPeaks": peaks_of(ref), "outPeaks": None}
        self.busy = True
        threading.Thread(target=self._work, args=(text, ref, payload or {}), daemon=True).start()
        return {"ok": True}

    def _set(self, **kw):
        with self._lock:
            self.state.update(kw)

    def _work(self, text, ref, opts):
        try:
            out = self._out_path()
            if _fake():
                self._fake_work(text, ref, out, opts)
                return
            if self.model is None:
                self._set(stage=1, msg="بنجهّز الموديل…", pct=2)
                self.model = core.load_model(verbose=False, progress=self._dl)
            self._set(stage=2, pct=45, msg="بناخد بصمة صوتك…")

            def on_chunk(i, n):
                pct = 45 + (i - 1) / max(n, 1) * 50
                self._set(stage=3, pct=pct, msg="مقطع %d من %d" % (i, n), chunks=n)

            res = core.generate(text, ref, out, model=self.model, verbose=False,
                                on_chunk=on_chunk, tashkeel=bool(opts.get("tashkeel", True)),
                                temperature=float(opts.get("temp", 0.7)),
                                gap_s=float(opts.get("gap", 0.18)),
                                max_chars=int(opts.get("chunk", 155)),
                                keep_words=self.cfg.get("words") or [])
            self.last_out = out
            msg = "مقطع %d من %d" % (res.get("chunks", 1), res.get("chunks", 1))
            self._set(stage=4, pct=100, done=True, out=out, audio_s=res["audio_s"],
                      gen_s=res["gen_s"], chunks=res.get("chunks", 1), msg=msg,
                      outPeaks=peaks_of(out))
            if res.get("tashkeel_error"):
                self._set(error=res["tashkeel_error"])
        except Exception as e:
            self._set(error="فشل التوليد: %s" % e, done=True)
        finally:
            self.busy = False

    def _dl(self, done_mb, total_mb):
        pct = 2 + (done_mb / total_mb * 40 if total_mb else 0)
        self._set(stage=1, pct=pct, msg="بننزّل الموديل: %.0f من %.0f ميجا" % (done_mb, total_mb or 0))

    def _fake_work(self, text, ref, out, opts):
        """مسار تجربة بدون موديل — بيتفعّل بـSARAB_FAKE=1 فقط."""
        import numpy as np
        n = max(1, min(6, len(text) // 80 + 1))
        for i in range(1, n + 1):
            time.sleep(0.35)
            self._set(stage=3, pct=45 + (i - 1) / n * 50, msg="مقطع %d من %d" % (i, n), chunks=n)
        sr = core.SAMPLE_RATE
        t = np.linspace(0, 1.2, int(sr * 1.2), endpoint=False)
        wav = (0.18 * np.sin(2 * np.pi * 220 * t)).astype("float32")
        core.save_wav(out, wav)
        self.last_out = out
        self._set(stage=4, pct=100, done=True, out=out, audio_s=1.2, gen_s=0.35 * n,
                  chunks=n, msg="مقطع %d من %d" % (n, n), outPeaks=peaks_of(out))

    def status(self):
        with self._lock:
            return dict(self.state)

    # ---------- المعجم والتدقيق ----------
    def check_text(self, text):
        try:
            import lexicon
            words = self.cfg.get("words") or []
            res = lexicon.check(text, custom=words)
            return {"issues": res, "known": lexicon.size(),
                    "coverage": round(lexicon.coverage(text)[0], 3)}
        except Exception as e:
            return {"error": "التدقيق مش متاح: %s" % e}

    def add_word(self, word):
        w = (word or "").strip()
        if not w:
            return {"error": "الكلمة فاضية."}
        words = self.cfg.get("words") or []
        if w not in words:
            words.append(w)
            self.cfg["words"] = words
            _save_cfg(self.cfg)
        return {"words": words}

    def remove_word(self, word):
        words = [w for w in (self.cfg.get("words") or []) if w != word]
        self.cfg["words"] = words
        _save_cfg(self.cfg)
        return {"words": words}

    def get_dict(self):
        return {"words": self.cfg.get("words") or []}

    def apply_suggestion(self, text, word, suggestion):
        """بيستبدل كلمة في النص بالاقتراح (مرة واحدة)."""
        if not text or not word:
            return {"text": text}
        return {"text": text.replace(word, suggestion, 1)}

    # ---------- الحافظة (نسخ ولصق) ----------
    def copy_text(self, text):
        try:
            import pyperclip
            pyperclip.copy(text or "")
            return {"ok": True}
        except Exception as e:
            try:
                if os.name == "nt":
                    import ctypes
                    ctypes.windll.user32.OpenClipboard(0)
                    ctypes.windll.user32.EmptyClipboard()
                    data = (text or "").encode("utf-16-le") + b"\x00\x00"
                    h = ctypes.windll.kernel32.GlobalAlloc(0x0042, len(data))
                    ptr = ctypes.windll.kernel32.GlobalLock(h)
                    ctypes.memmove(ptr, data, len(data))
                    ctypes.windll.kernel32.GlobalUnlock(h)
                    ctypes.windll.user32.SetClipboardData(13, h)
                    ctypes.windll.user32.CloseClipboard()
                    return {"ok": True}
            except Exception:
                pass
            return {"error": "مش قادر أنسخ: %s" % e}

    def paste_text(self):
        try:
            import pyperclip
            return {"text": pyperclip.paste() or ""}
        except Exception:
            pass
        if os.name == "nt":
            try:
                import ctypes
                CF_UNICODETEXT = 13
                u = ctypes.windll.user32
                k = ctypes.windll.kernel32
                if not u.OpenClipboard(0):
                    return {"error": "الحافظة مشغولة، جرّب تاني."}
                try:
                    h = u.GetClipboardData(CF_UNICODETEXT)
                    if not h:
                        return {"text": ""}
                    ptr = k.GlobalLock(h)
                    try:
                        text = ctypes.wstring_at(ptr)
                    finally:
                        k.GlobalUnlock(h)
                    return {"text": text or ""}
                finally:
                    u.CloseClipboard()
            except Exception as e:
                return {"error": "مش قادر ألزق: %s" % e}
        return {"error": "اللصق مش متاح على النظام ده."}

    def play(self):
        path = self.last_out or (self.state.get("out"))
        if not path or not os.path.exists(path):
            return {"error": "لسه مفيش صوت متولّد."}
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa
            else:
                subprocess.Popen(["xdg-open", path])
            return {"ok": True}
        except Exception as e:
            return {"error": "مش قادر أشغّل الملف: %s" % e}

    def save_as(self):
        src = self.last_out or self.state.get("out")
        if not src or not os.path.exists(src):
            return {"error": "لسه مفيش صوت متولّد."}
        res = self.window.create_file_dialog(webview.SAVE_DIALOG, save_filename="sarab.wav",
                                             file_types=("WAV (*.wav)",))
        if not res:
            return {"cancelled": True}
        dst = res if isinstance(res, str) else res[0]
        try:
            shutil.copy2(src, dst)
            return {"saved": dst}
        except Exception as e:
            return {"error": "مش قادر أحفظ: %s" % e}

    def export(self, fmt):
        src = self.last_out or self.state.get("out")
        if not src or not os.path.exists(src):
            return {"error": "لسه مفيش صوت متولّد."}
        fmt = (fmt or "wav").lower()
        ext = {"wav": "wav", "flac": "flac", "mp3": "mp3"}.get(fmt, "wav")
        res = self.window.create_file_dialog(webview.SAVE_DIALOG, save_filename="sarab." + ext,
                                             file_types=("%s (*.%s)" % (ext.upper(), ext),))
        if not res:
            return {"cancelled": True}
        dst = res if isinstance(res, str) else res[0]
        try:
            if fmt == "wav":
                shutil.copy2(src, dst)
            elif fmt == "flac":
                import soundfile as sf
                data, sr = sf.read(src)
                sf.write(dst, data, sr, format="FLAC")
            else:
                try:
                    import lameenc
                except Exception:
                    return {"error": "تصدير MP3 مش متاح في النسخة دي. استخدم WAV أو FLAC."}
                import numpy as np
                import soundfile as sf
                data, sr = sf.read(src)
                pcm = (np.clip(data, -1, 1) * 32767).astype("<i2").tobytes()
                enc = lameenc.Encoder()
                enc.set_bit_rate(192)
                enc.set_in_sample_rate(sr)
                enc.set_channels(1)
                enc.set_quality(2)
                open(dst, "wb").write(enc.encode(pcm) + enc.flush())
            return {"saved": dst}
        except Exception as e:
            return {"error": "فشل التصدير: %s" % e}


def _fatal(msg):
    """رسالة خطأ عربي بدل ما البرنامج يموت بصمت."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "سَراب فويس", 0x10)
    except Exception:
        try:
            print(msg)
        except Exception:
            pass


def selftest():
    """اختبار كامل: المحرك + ملفات الواجهة + المعجم."""
    import tempfile
    ok = core.selftest() == 0
    idx = WEB / "index.html"
    css = WEB / "style.css"
    jsf = WEB / "app.js"
    for f in (idx, css, jsf):
        good = f.exists() and f.stat().st_size > 200
        print("webui file", f.name, "ok" if good else "MISSING")
        ok = ok and good
    try:
        import lexicon
        n = lexicon.size()
        print("lexicon entries", n)
        ok = ok and n > 1000
    except Exception as e:
        print("lexicon FAILED", e)
        ok = False
    msg = "SELFTEST " + ("PASS" if ok else "FAIL")
    print(msg)
    for d in (os.getcwd(), tempfile.gettempdir()):
        try:
            pathlib.Path(d, "sarab_selftest.txt").write_text(msg, encoding="utf-8")
        except Exception:
            pass
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    api = Api()
    win = webview.create_window(
        APP_TITLE, str(WEB / "index.html"), js_api=api,
        width=1366, height=768, min_size=(1180, 660),
        background_color="#04060c",
    )
    api.window = win
    gui = os.environ.get("SARAB_GUI") or ("edgechromium" if os.name == "nt" else None)
    try:
        webview.start(gui=gui, debug=bool(os.environ.get("SARAB_DEBUG")))
    except Exception as e:
        _fatal("البرنامج محتاج مكوّن WebView2 من مايكروسوفت، وهو موجود أصلًا في ويندوز ١٠ و١١.\n\n"
               "لو الرسالة دي ظهرت، نزّل المكوّن من: https://developer.microsoft.com/microsoft-edge/webview2/\n\n"
               "تفاصيل: %s" % e)


if __name__ == "__main__":
    main()
