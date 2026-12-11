# -*- coding: utf-8 -*-
"""سَراب — واجهة بسيطة: اختار عيّنة صوتك، اكتب الكلام، دوس الزرار، خد wav بصوتك."""
import json, os, pathlib, subprocess, sys, threading, time, traceback, webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

class _NullOut:
    """في نسخة الويندوز اللي من غير نافذة سودة، stdout بيكون None — أي print جوه أي مكتبة كان هيكسر البرنامج."""
    def write(self, *_a, **_k):
        return 0

    def flush(self):
        return None

    def isatty(self):
        return False


if sys.stdout is None:
    sys.stdout = _NullOut()
if sys.stderr is None:
    sys.stderr = _NullOut()

BG = "#0a0a0a"
PANEL = "#121212"
GOLD = "#d4af37"
GOLD_DIM = "#8a6f22"
TEXT = "#f2e9d8"
ERR = "#e06c6c"
FONT = ("Segoe UI", 13)
RTL = "\u200f"
WA = "201003469020"


def cfg_path() -> pathlib.Path:
    import sarab_voice as core
    return core.app_dir() / "config.json"


def load_cfg() -> dict:
    try:
        return json.loads(cfg_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cfg(d: dict):
    try:
        cfg_path().write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("سَراب — صوتك")
        self.configure(bg=BG)
        self.geometry("900x760")
        self.minsize(780, 680)
        self.cfg = load_cfg()
        self.model = None
        self.last_wav = None
        self.last_error = ""
        self._build()
        self.after(400, self._precheck)

    # ---------- واجهة ----------
    def _build(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=26, pady=(18, 6))
        tk.Label(head, text=RTL + "سَراب", bg=BG, fg=GOLD,
                 font=("Segoe UI", 26, "bold")).pack(side="right")
        tk.Label(head, text=RTL + "صوتك على جهازك", bg=BG, fg=GOLD_DIM,
                 font=("Segoe UI", 12)).pack(side="right", padx=(0, 12))
        tk.Frame(self, bg=GOLD, height=2).pack(fill="x", padx=26, pady=(0, 14))

        ref_row = tk.Frame(self, bg=BG)
        ref_row.pack(fill="x", padx=26, pady=(0, 10))
        self.ref_lbl = tk.Label(ref_row, text=self._ref_text(), bg=BG, fg=TEXT,
                                font=FONT, anchor="e")
        self.ref_lbl.pack(side="right", fill="x", expand=True)
        self._btn(ref_row, "اختار عيّنة صوتك", self.pick_ref).pack(side="left")

        tk.Label(self, text=RTL + "النص (اكتبه بالتشكيل لو تحب — التشكيل بيحسّن النطق)",
                 bg=BG, fg=GOLD_DIM, font=("Segoe UI", 11), anchor="e").pack(fill="x", padx=26)
        self.txt = tk.Text(self, height=7, bg=PANEL, fg=TEXT, insertbackground=GOLD,
                           relief="flat", font=("Segoe UI", 15), wrap="word",
                           padx=14, pady=12, highlightthickness=1,
                           highlightbackground=GOLD_DIM, highlightcolor=GOLD)
        self.txt.pack(fill="both", expand=True, padx=26, pady=(4, 10))
        self.txt.tag_configure("rtl", justify="right")
        self._wire_clipboard()

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=26, pady=(0, 10))
        self.tk_var = tk.BooleanVar(value=bool(self.cfg.get("tashkeel", True)))
        tk.Checkbutton(row, text=RTL + "شكّل تلقائي", variable=self.tk_var,
                       command=self._save_tk, bg=BG, fg=GOLD, selectcolor=PANEL,
                       activebackground=BG, activeforeground=GOLD,
                       font=FONT, anchor="e").pack(side="right", padx=(0, 10))
        self._btn(row, "افتح ملف نصي", self.open_file).pack(side="right", padx=8)
        self._btn(row, "شغّل الصوت", self.play).pack(side="right", padx=8)
        self._btn(row, "احفظ باسم", self.save_as).pack(side="right")

        self.go = tk.Button(self, text=RTL + "اطبع الصوت", command=self.run,
                            bg=GOLD, fg=BG, activebackground="#f0cf62", activeforeground=BG,
                            relief="flat", font=("Segoe UI", 16, "bold"), pady=12)
        self.go.pack(fill="x", padx=26, pady=(0, 8))

        self.bar = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.bar.pack(fill="x", padx=26, pady=(0, 6))

        self.status = tk.Label(self, text=RTL + "جاهز", bg=BG, fg=GOLD_DIM,
                               font=("Segoe UI", 12), anchor="e", justify="right",
                               wraplength=820)
        self.status.pack(fill="x", padx=26)
        self.errbtn = tk.Button(self, text=RTL + "ابعتلي الخطأ على واتساب", command=self.send_error,
                                bg=PANEL, fg=ERR, relief="flat", font=FONT, pady=8)

    def _wire_clipboard(self):
        """لصق ونسخ وقص وتحديد الكل — بالكيبورد وبكليك يمين."""
        w = self.txt
        for seq in ("<Control-v>", "<Control-V>", "<Shift-Insert>", "<<Paste>>"):
            w.bind(seq, self._paste)
        for seq in ("<Control-c>", "<Control-C>", "<Control-Insert>"):
            w.bind(seq, self._copy)
        w.bind("<Control-x>", self._cut)
        w.bind("<Control-X>", self._cut)
        for seq in ("<Control-a>", "<Control-A>"):
            w.bind(seq, self._select_all)
        w.bind("<Button-3>", self._menu)
        self.menu = tk.Menu(self, tearoff=0, bg=PANEL, fg=GOLD,
                            activebackground=GOLD_DIM, activeforeground=BG, font=FONT)
        self.menu.add_command(label=RTL + "لصق", command=self._paste)
        self.menu.add_command(label=RTL + "نسخ", command=self._copy)
        self.menu.add_command(label=RTL + "قص", command=self._cut)
        self.menu.add_separator()
        self.menu.add_command(label=RTL + "تحديد الكل", command=self._select_all)

    def _menu(self, event):
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()
        return "break"

    def _paste(self, event=None):
        try:
            data = self.clipboard_get()
        except Exception:
            return "break"
        try:
            self.txt.insert("insert", data)
        except Exception:
            pass
        return "break"

    def _copy(self, event=None):
        try:
            sel = self.txt.get("sel.first", "sel.last")
        except Exception:
            return "break"
        self.clipboard_clear()
        self.clipboard_append(sel)
        return "break"

    def _cut(self, event=None):
        self._copy()
        try:
            self.txt.delete("sel.first", "sel.last")
        except Exception:
            pass
        return "break"

    def _select_all(self, event=None):
        self.txt.tag_add("sel", "1.0", "end-1c")
        self.txt.mark_set("insert", "end-1c")
        return "break"

    def _btn(self, parent, text, cmd):
        return tk.Button(parent, text=RTL + text, command=cmd, bg=PANEL, fg=GOLD,
                         activebackground=GOLD_DIM, activeforeground=BG,
                         relief="flat", font=FONT, padx=14, pady=6)

    def _ref_text(self):
        r = self.cfg.get("ref")
        return RTL + ("عيّنتك: " + os.path.basename(r) if r else "لسه مختارناش عيّنة صوتك")

    # ---------- أفعال ----------
    def _precheck(self):
        import sarab_voice as core
        if not core.model_ready():
            self.set_status("أول مرة بس: البرنامج هينزّل الموديل (٥٦٠٠ ميجا تقريبًا). "
                            "هيبدأ لوحده أول ما تدوس «اطبع الصوت».")

    def pick_ref(self):
        p = filedialog.askopenfilename(title="اختار ملف صوتك",
                                       filetypes=[("صوت", "*.wav *.mp3 *.m4a"), ("كل الملفات", "*.*")])
        if not p:
            return
        self.cfg["ref"] = p
        save_cfg(self.cfg)
        self.ref_lbl.config(text=self._ref_text())

    def _save_tk(self):
        self.cfg["tashkeel"] = bool(self.tk_var.get())
        save_cfg(self.cfg)

    def tashkeel(self):
        try:
            from mishkal.tashkeel import TashkeelClass
        except Exception:
            messagebox.showinfo("تشكيل", "التشكيل التلقائي مش متاح في النسخة دي.\n"
                                         "اكتب التشكيل بنفسك في النص — ده بيحسّن النطق.")
            return
        s = self.txt.get("1.0", "end").strip()
        if not s:
            return
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", TashkeelClass().tashkeel(s))

    def open_file(self):
        import sarab_voice as core
        p = filedialog.askopenfilename(title="اختار ملف نصي",
                                       filetypes=[("ملفات نصية", "*.txt *.md *.srt *.docx"),
                                                  ("كل الملفات", "*.*")])
        if not p:
            return
        try:
            if p.lower().endswith(".docx"):
                msg = "ملف وورد مش مدعوم. افتحه وانسخ النص والصقه هنا."
                messagebox.showinfo("ملف", msg)
                return
            data = core.read_text_file(p)
        except Exception as e:
            self.fail(e)
            return
        if not data.strip():
            messagebox.showinfo("ملف", "الملف فاضي.")
            return
        if self.txt.get("1.0", "end").strip():
            if not messagebox.askyesno("ملف", "فيه نص في الخانة. أستبدله بمحتوى الملف؟"):
                return
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", data)
        n = len(data.strip())
        self.set_status(f"اتقرأ الملف: {n} حرف — حوالي {max(1, n // 100)} مقطع. "
                        f"دوس «اطبع الصوت» وهيطبع الملف كله.")

    def play(self):
        if not self.last_wav or not os.path.exists(self.last_wav):
            messagebox.showinfo("تشغيل", "لسه مفيش صوت متولّد.")
            return
        try:
            os.startfile(self.last_wav)  # noqa
        except Exception as e:
            self.fail(e)

    def save_as(self):
        if not self.last_wav or not os.path.exists(self.last_wav):
            return
        p = filedialog.asksaveasfilename(defaultextension=".wav", filetypes=[("WAV", "*.wav")],
                                         initialfile="sarab.wav")
        if p:
            pathlib.Path(p).write_bytes(pathlib.Path(self.last_wav).read_bytes())
            self.set_status("اتحفظ: " + p)

    def ui(self, fn, *a):
        """أي تحديث للواجهة من ثريد تاني يعدي من هنا (tkinter مش آمن مع الثريدات)."""
        try:
            self.after(0, lambda: fn(*a))
        except Exception:
            pass

    def set_status(self, s, color=GOLD_DIM):
        self.status.config(text=RTL + s, fg=color)

    def fail(self, e):
        self.last_error = f"{type(e).__name__}: {e}\n\n{traceback.format_exc()[-1200:]}"
        self.set_status("حصل خطأ: " + str(e)[:160], ERR)
        self.errbtn.pack(fill="x", padx=26, pady=(10, 16))
        self.go.config(state="normal", text=RTL + "اطبع الصوت")

    def send_error(self):
        import platform
        txt = (f"سَراب — خطأ\nالجهاز: {platform.platform()}\nبايثون: {platform.python_version()}\n\n"
               f"{self.last_error[:1500]}")
        webbrowser.open("https://wa.me/" + WA + "?text=" + __import__("urllib.parse").parse.quote(txt))

    def run(self):
        text = self.txt.get("1.0", "end").strip()
        ref = self.cfg.get("ref")
        if not text:
            messagebox.showinfo("نص", "اكتب الكلام الأول.")
            return
        if not ref or not os.path.exists(ref):
            messagebox.showinfo("عيّنة", "اختار ملف عيّنة صوتك الأول.")
            return
        self.errbtn.pack_forget()
        self.go.config(state="disabled", text=RTL + "بيطبع…")
        threading.Thread(target=self._work, args=(text, ref, bool(self.tk_var.get())),
                         daemon=True).start()

    def _progress(self, done_mb, total_mb):
        self.ui(self._progress_ui, done_mb, total_mb)

    def _progress_ui(self, done_mb, total_mb):
        if total_mb:
            self.bar["value"] = min(100, done_mb / total_mb * 100)
            self.set_status(f"بننزّل الموديل: {done_mb:.0f} من {total_mb:.0f} ميجا "
                            f"({done_mb / total_mb * 100:.0f}%)")
        else:
            self.set_status(f"بننزّل الموديل: {done_mb:.0f} ميجا")

    def _chunk(self, i, n):
        self.ui(self.set_status, f"بيطبع المقطع {i} من {n}…")
        self.ui(lambda: self.bar.configure(value=int((i - 1) / max(n, 1) * 100)))

    def _work(self, text, ref, tashkeel=True):
        try:
            import sarab_voice as core
            if self.model is None:
                if not core.model_ready():
                    self.ui(self.set_status, "بننزّل الموديل أول مرة (٥٦٠٠ ميجا تقريبًا)…")
                self.model = core.load_model(verbose=False, progress=self._progress)
                self.ui(lambda: self.bar.configure(value=100))
            out = str(core.app_dir() / "sarab_out.wav")
            res = core.generate(text, ref, out, model=self.model, verbose=False,
                                on_chunk=self._chunk, tashkeel=tashkeel)
            self.last_wav = out
            if res.get("tashkeel_error"):
                self.ui(lambda: self.tk_var.set(False))
                self.ui(self._save_tk)
                self.ui(self.set_status, res["tashkeel_error"] + " — اطبع من غير تشكيل.")
            self.ui(lambda: self.bar.configure(value=100))
            self.ui(self.set_status, f"خلص ✓ كلام {res['audio_s']} ثانية في {res['gen_s']} ثانية "
                                     f"({res['audio_s'] / max(res['gen_s'], 0.01):.2f}× الزمن الحقيقي). "
                                     f"دوس «شغّل الصوت».")
        except Exception as e:
            self.ui(self.fail, e)
            return
        finally:
            self.ui(lambda: self.go.config(state="normal", text=RTL + "اطبع الصوت"))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        import sarab_voice
        sys.exit(sarab_voice.selftest())
    App().mainloop()
