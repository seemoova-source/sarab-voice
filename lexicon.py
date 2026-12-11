# -*- coding: utf-8 -*-
"""المعجم العربي المشكّل — تحميل، تدقيق إملائي، وتشكيل بالمعجم."""
import difflib, gzip, os, re, sys

DIACRITICS = "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"
_WORD_RE = re.compile(r"[\u0621-\u064a\u064b-\u0652\u0670]{2,}")

_LEX = None          # unvocalized -> vocalized
_VOCAB = None        # list of unvocalized words for suggestions (top by order in file)
_FREQ = None         # unvocalized -> rank (lower = more common)


def strip_diacritics(word):
    return "".join(ch for ch in word if ch not in DIACRITICS)


def _lexicon_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "lexicon.tsv.gz")


def load(path=None):
    """بيحمّل المعجم مرة واحدة ويفضل في الذاكرة."""
    global _LEX, _VOCAB, _FREQ
    if _LEX is not None:
        return _LEX
    lex, freq = {}, {}
    p = path or _lexicon_path()
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for i, line in enumerate(f):
                line = line.rstrip("\n")
                if "\t" not in line:
                    continue
                u, v = line.split("\t", 1)
                if u and v and u not in lex:
                    lex[u] = v
                    freq[u] = i
    except Exception:
        lex, freq = {}, {}
    _LEX, _FREQ = lex, freq
    _VOCAB = sorted(lex.keys(), key=lambda w: freq.get(w, 10 ** 9))
    return _LEX


def size():
    return len(load())


def known(word):
    return strip_diacritics(word) in load()


def diacritize_words(text):
    """بيحط تشكيل المعجم على كل كلمة معروفة، وبيرجّع (النص، عدد الكلمات اللي اتعرفت)."""
    lex = load()
    if not lex:
        return text, 0
    hits = 0

    def repl(m):
        nonlocal hits
        w = m.group(0)
        u = strip_diacritics(w)
        if u in lex:
            hits += 1
            return lex[u]
        return w

    return _WORD_RE.sub(repl, text), hits


def coverage(text):
    """نسبة الكلمات (بالعدد) اللي المعجم عارفها."""
    lex = load()
    words = _WORD_RE.findall(text)
    if not words:
        return 0.0, 0, 0
    hit = sum(1 for w in words if strip_diacritics(w) in lex)
    return hit / len(words), hit, len(words)


def check(text, custom=None, max_suggestions=3):
    """تدقيق إملائي: بيرجّع قائمة بالكلمات المشكوك فيها مع اقتراحات."""
    lex = load()
    custom = {strip_diacritics(w) for w in (custom or [])}
    seen, out = set(), []
    for m in _WORD_RE.finditer(text or ""):
        w = m.group(0)
        u = strip_diacritics(w)
        if u in custom or u in lex or u in seen:
            continue
        seen.add(u)
        sugg = difflib.get_close_matches(u, _VOCAB[:60000], n=max_suggestions, cutoff=0.78)
        out.append({"word": w, "suggestions": sugg})
    return out
