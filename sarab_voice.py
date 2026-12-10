# -*- coding: utf-8 -*-
"""سَراب — توليد صوت عربي بصوتك على جهازك (بدون كارت شاشة)."""
import argparse, json, os, sys, time, wave, pathlib

APP = "Sarab"
MODEL_REPO = "KickItLikeSnake/NileTTS-XTTS"
SAMPLE_RATE = 24000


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


def save_wav(path: str, samples):
    import numpy as np
    x = np.clip(np.asarray(samples, dtype="float32"), -1.0, 1.0)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((x * 32767.0).astype("<i2").tobytes())


def generate(text: str, ref_wav: str, out_path: str, model=None, verbose=True, progress=None):
    text = text.strip()
    if not text:
        raise ValueError("مفيش نص.")
    if not os.path.exists(ref_wav):
        raise ValueError(f"ملف العيّنة مش موجود: {ref_wav}")
    if model is None:
        model = load_model(verbose, progress)
    gpt, spk = get_latents(model, ref_wav, verbose)
    t0 = time.time()
    out = model.inference(text=text, language="ar",
                          gpt_cond_latent=gpt, speaker_embedding=spk,
                          temperature=0.7)
    secs = time.time() - t0
    wav = out["wav"]
    save_wav(out_path, wav)
    dur = len(wav) / SAMPLE_RATE
    if verbose:
        print(f"تم: {out_path}")
        print(f"مدة الكلام: {dur:.2f} ثانية | زمن التوليد: {secs:.2f} ثانية | "
              f"السرعة: {dur / max(secs, 0.01):.2f}× الزمن الحقيقي")
    return {"audio_s": round(dur, 2), "gen_s": round(secs, 2), "out": out_path}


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
        import soundfile, numpy, huggingface_hub, tkinter  # noqa
        print("deps ok")
    except Exception as e:
        print("deps FAILED", e); ok = False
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
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.text or not a.ref:
        ap.error("لازم --text و --ref")
    res = generate(a.text, a.ref, a.out, verbose=not a.json)
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
