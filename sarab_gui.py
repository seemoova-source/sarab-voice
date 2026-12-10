# -*- coding: utf-8 -*-
"""سَراب — واجهة بسيطة: اكتب الكلام، دوس الزرار، خد ملف wav بصوتك."""
import json, os, pathlib, subprocess, sys, threading, time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import sarab_voice as core

BG = "#0a0a0a"
PANEL = "#121212"
GOLD = "#d4af37"
GOLD_DIM = "#8a6f22"
TEXT = "#f2e9d8"
FONT = ("Segoe UI", 13)
FONT_B = ("Segoe UI", 15, "bold")

RTL = "\u200f"


def cfg_path() -> pathlib.Path:
    return core.app_dir() / "config.json"


def load_cfg() -> dict:
    try:
        return json.loads(cfg_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cfg(d: dict):
    cfg_path().write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("سَراب — صوتك")
        self.configure(bg=BG)
        self.geometry("880x700")
        self.minsize(760, 620)
        self.cfg = load_cfg()
        self.model = None
        self.last_wav = None
        self._build()

    def _build(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=24, pady=(18, 6))
        tk.Label(head, text=RTL + "سَراب", bg=BG, fg=GOLD, font=("Segoe UI", 26, "bold")).pack(side="right")
        tk.Label(head, text=RTL + "صوتك على جهازك", bg=BG, fg=GOLD_DIM,
                 font=("Segoe UI", 12)).pack(side="right", padx=(0, 12))

        line = tk.Frame(self, bg=GOLD, height=2)
        line.pack(fill="x", padx=24, pady=(0, 14))

        ref_row = tk.Frame(self, bg=BG)
        ref_row.pack(fill="x", padx=24, pady=(0, 10))
        self.ref_lbl = tk.Label(ref_row, text=self._ref_text(), bg=BG, fg=TEXT, font=FONT, anchor="e")
        self.ref_lbl.pack(side="right", fill="x", expand=True)
        tk.Button(ref_row, text=RTL + "اختار عيّنة صوتك", command=self.pick_ref,
                  bg=PANEL, fg=GOLD, activebackground=GOLD_DIM, activeforeground=BG,
                  relief="flat", font=FONT, padx=14, pady=6).pack(side="left")

        tk.Label(self, text=RTL + "النص (اكتبه بالتشكيل لو تحب، والتشكيل بيحسّن النطق)",
                 bg=BG, fg=GOLD_DIM, font=("Segoe UI", 11), anchor="e").pack(fill="x", padx=24)
        self.txt = tk.Text(self, height=7, bg=PANEL, fg=TEXT, insertbackground=GOLD,
                           relief="flat", font=("Segoe UI", 15), wrap="word",
                           padx=14, pady=12, highlightthickness=1,
                           highlightbackground=GOLD_DIM, highlightcolor=GOLD)
        self.txt.pack(fill="both", expand=True, padx=24, pady=(4, 12))
        self.txt.tag_configure("rtl", justify="right")

        tools_row = tk.Frame(self, bg=BG)
        tools_row.pack(fill="x", padx=24, pady=(0, 10))
        tk.Button(tools_row, text=RTL + "شكّل تلقائي", command=self.tashkeel,
                  bg=PANEL, fg=GOLD, relief="flat", font=FONT, padx=14, pady=6).pack(side="right")
        tk.Button(tools_row, text=RTL + "شغّل الصوت", command=self.play,
                  bg=PANEL, fg=GOLD, relief="flat", font=FONT, padx=14, pady=6).pack(side="right", padx=8)
        tk.Button(tools_row, text=RTL + "احفظ باسم", command=self.save_as,
                  bg=PANEL, fg=GOLD, relief="flat", font=FONT, padx=14, pady=6).pack(side="right")

        self.go = tk.Button(self, text=RTL + "اطبع الصوت", command=self.run,
                            bg=GOLD, fg=BG, activebackground="#f0cf62", activeforeground=BG,
                            relief="flat", font=("Segoe UI", 16, "bold"), pady=12)
        self.go.pack(fill="x", padx=24, pady=(0, 10))

        self.status = tk.Label(self, text=RTL + "جاهز", bg=BG, fg=GOLD_DIM,
                               font=("Segoe UI", 12), anchor="e", justify="right")
        self.status.pack(fill="x", padx=24, pady=(0, 16))

    def _ref_text(self):
        r = self.cfg.get("ref")
        return RTL + ("عيّنتك: " + os.path.basename(r) if r else "لسه مختارناش عيّنة صوتك")

    def pick_ref(self):
        p = filedialog.askopenfilename(title="اختار ملف صوتك",
                                       filetypes=[("صوت", "*.wav *.mp3 *.m4a"), ("كل الملفات", "*.*")])
        if not p:
            return
        self.cfg["ref"] = p
        save_cfg(self.cfg)
        self.ref_lbl.config(text=self._ref_text())

    def tashkeel(self):
        try:
            from mishkal.tashkeel import TashkeelClass
        except Exception:
            messagebox.showinfo("تشكيل", "التشكيل التلقائي محتاج مكتبة mishkal.\nشغّل install.bat تاني، أو اكتب التشكيل بنفسك.")
            return
        s = self.txt.get("1.0", "end").strip()
        if not s:
            return
        out = TashkeelClass().tashkeel(s)
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", out)

    def play(self):
        if not self.last_wav or not os.path.exists(self.last_wav):
            messagebox.showinfo("تشغيل", "لسه مفيش صوت متولّد.")
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(self.last_wav)  # noqa
            else:
                subprocess.Popen(["xdg-open", self.last_wav])
        except Exception as e:
            messagebox.showerror("تشغيل", str(e))

    def save_as(self):
        if not self.last_wav or not os.path.exists(self.last_wav):
            return
        p = filedialog.asksaveasfilename(defaultextension=".wav",
                                         filetypes=[("WAV", "*.wav")],
                                         initialfile="sarab.wav")
        if p:
            pathlib.Path(p).write_bytes(pathlib.Path(self.last_wav).read_bytes())
            self.set_status("اتحفظ: " + p)

    def set_status(self, s):
        self.status.config(text=RTL + s)

    def run(self):
        text = self.txt.get("1.0", "end").strip()
        ref = self.cfg.get("ref")
        if not text:
            messagebox.showinfo("نص", "اكتب الكلام الأول.")
            return
        if not ref or not os.path.exists(ref):
            messagebox.showinfo("عيّنة", "اختار ملف عيّنة صوتك الأول.")
            return
        self.go.config(state="disabled", text=RTL + "بيطبع…")
        threading.Thread(target=self._work, args=(text, ref), daemon=True).start()

    def _work(self, text, ref):
        try:
            t0 = time.time()
            self.set_status("بنجهّز الموديل… أول مرة بينزّل 5.6 جيجا.")
            if self.model is None:
                self.model = core.load_model(verbose=False)
            self.set_status("بيطبع الصوت… استنى شوية.")
            out = str(core.app_dir() / "sarab_out.wav")
            res = core.generate(text, ref, out, model=self.model, verbose=False)
            self.last_wav = out
            self.set_status(f"خلص: كلام {res['audio_s']} ثانية في {res['gen_s']} ثانية "
                            f"(السرعة {res['audio_s']/max(res['gen_s'],0.01):.2f}× الزمن الحقيقي).")
        except Exception as e:
            self.set_status("حصل خطأ: " + str(e)[:200])
        finally:
            self.go.config(state="normal", text=RTL + "اطبع الصوت")


if __name__ == "__main__":
    App().mainloop()
