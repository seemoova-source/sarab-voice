// سَراب فويس — واجهة
const S = {
  voices: [], current: null, text: "", tashkeel: true,
  temp: 0.70, gap: 0.18, chunk: 155, fmt: "wav",
  busy: false, pct: 0, lastOut: null, refPeaks: null, outPeaks: null
};
const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;

/* ---------- رسم الموجات ---------- */
function drawWave(cv, peaks, color, glow) {
  if (!cv) return;
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  cv.width = Math.max(1, w * dpr); cv.height = Math.max(1, h * dpr);
  const c = cv.getContext("2d");
  c.scale(dpr, dpr); c.clearRect(0, 0, w, h);
  if (!peaks || !peaks.length) { peaks = new Array(120).fill(0.02); }
  const n = peaks.length, step = w / n, mid = h / 2;
  c.strokeStyle = color; c.lineWidth = 1.1;
  if (glow) { c.shadowColor = color; c.shadowBlur = 8; }
  c.beginPath();
  for (let i = 0; i < n; i++) {
    const x = i * step, a = Math.max(0.6, peaks[i] * (h * 0.46));
    c.moveTo(x, mid - a); c.lineTo(x, mid + a);
  }
  c.stroke();
  c.shadowBlur = 0;
}

function redrawAll() {
  document.querySelectorAll(".stage canvas").forEach((cv, i) => {
    const seed = [0.35, 0.5, 0.42, 0.6][i] || 0.4;
    drawWave(cv, Array.from({ length: 48 }, (_, k) => Math.abs(Math.sin(k * seed + i)) * 0.8 + 0.05), "#2ea8ff", false);
  });
  drawWave($("cvRef"), S.refPeaks, "#2ea8ff", true);
  drawWave($("cvOut"), S.outPeaks, "#8b5cf6", true);
  document.querySelectorAll(".voice").forEach((el) => {
    const cv = el.querySelector("canvas");
    const p = JSON.parse(el.dataset.peaks || "[]");
    drawWave(cv, p, el.classList.contains("on") ? "#5fc2ff" : "#2b6fa8", el.classList.contains("on"));
  });
}

/* ---------- knobs ---------- */
function ring(el, frac, color) {
  el.style.background = `conic-gradient(${color || "#2ea8ff"} ${frac * 360}deg, rgba(46,168,255,.08) ${frac * 360}deg)`;
}
function setKnob(id, valId, value, min, max, fmt) {
  $(valId).textContent = fmt(value);
  ring($(id), (value - min) / (max - min));
}
function bindKnob(id, key, min, max, step, valId, fmt) {
  const el = $(id);
  let dragging = false;
  const apply = (clientY) => {
    const r = el.getBoundingClientRect();
    let f = 1 - (clientY - r.top) / r.height;
    f = Math.min(1, Math.max(0, f));
    let v = min + f * (max - min);
    v = Math.round(v / step) * step;
    S[key] = +v.toFixed(3);
    setKnob(id, valId, S[key], min, max, fmt);
    persist();
  };
  el.addEventListener("mousedown", (e) => { dragging = true; apply(e.clientY); });
  window.addEventListener("mousemove", (e) => { if (dragging) apply(e.clientY); });
  window.addEventListener("mouseup", () => { dragging = false; });
  el.addEventListener("wheel", (e) => {
    e.preventDefault();
    let v = Math.min(max, Math.max(min, S[key] + (e.deltaY < 0 ? step : -step)));
    S[key] = +v.toFixed(3);
    setKnob(id, valId, S[key], min, max, fmt);
    persist();
  }, { passive: false });
}

function persist() {
  try { api() && api().save_settings({ temp: S.temp, gap: S.gap, chunk: S.chunk, tashkeel: S.tashkeel, fmt: S.fmt, spell: !!S.spell, dictOn: !!S.dictOn }); } catch (e) {}
}

/* ---------- toast ---------- */
let toastTimer = null;
function toast(msg, isErr) {
  const box = $("status"), t = $("toast");
  t.textContent = msg; t.className = "toast" + (isErr ? " err" : "");
  box.style.display = "flex";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.style.display = "none"; }, isErr ? 9000 : 4000);
}

/* ---------- voices ---------- */
function renderVoices() {
  const list = $("voiceList");
  list.innerHTML = "";
  if (!S.voices.length) {
    list.innerHTML = '<div style="color:var(--muted);font-size:11px;text-align:center;padding:18px 8px">مفيش أصوات بعد.<br>دوس «أضف صوت» واختار تسجيل بصوتك.</div>';
  }
  S.voices.forEach((v, i) => {
    const el = document.createElement("div");
    el.className = "voice" + (S.current === v.path ? " on" : "");
    el.dataset.path = v.path;
    el.dataset.peaks = JSON.stringify(v.peaks || []);
    el.innerHTML = `<div class="mic">🎙</div>
      <div><canvas></canvas><div class="name">${v.name || "صوت " + (i + 1)}</div></div>
      <div class="star">${S.current === v.path ? "★" : "☆"}</div>`;
    el.onclick = () => selectVoice(v.path);
    list.appendChild(el);
  });
  const sel = $("selVoice");
  sel.innerHTML = S.voices.map((v) => `<option value="${v.path}">${v.name || v.path}</option>`).join("") || '<option>مفيش صوت</option>';
  if (S.current) sel.value = S.current;
  $("voiceName").textContent = S.current ? (S.voices.find((v) => v.path === S.current) || {}).name || "صوت مختار" : "مفيش صوت مختار";
  redrawAll();
}

async function selectVoice(path) {
  S.current = path;
  renderVoices();
  try { const r = await api().select_voice(path); if (r && r.peaks) { S.refPeaks = r.peaks; redrawAll(); } } catch (e) {}
}

async function addVoice() {
  try {
    const v = await api().add_voice();
    if (!v || v.cancelled) return;
    S.voices = v.voices; S.current = v.current; S.refPeaks = v.peaks || S.refPeaks;
    renderVoices(); toast("اتضاف صوت جديد.");
  } catch (e) { toast("مش قادر أضيف الصوت: " + e, true); }
}

/* ---------- text ---------- */
function updateCounter() {
  S.text = $("txt").value;
  $("counter").textContent = `${S.text.length} / 5000`;
  const n = Math.max(1, Math.ceil(S.text.length / Math.max(60, S.chunk)));
  $("chunkInfo").textContent = S.text ? `حوالي ${n} مقطع` : "";
}
$("txt").addEventListener("input", updateCounter);

/* ---------- pipeline ---------- */
function setStage(n, done) {
  for (let i = 1; i <= 4; i++) {
    const el = $("st" + i);
    el.classList.toggle("on", i === n);
    el.classList.toggle("done", done ? i <= n : i < n);
  }
}
function setPct(p) {
  S.pct = Math.max(0, Math.min(100, p));
  ring($("ringExp"), S.pct / 100);
  $("valExp").textContent = Math.round(S.pct) + "%";
}

/* ---------- generation ---------- */
let pollTimer = null;
async function generate() {
  if (S.busy) return;
  updateCounter();
  if (!S.text.trim()) { toast("اكتب النص الأول.", true); return; }
  if (!S.current) { toast("اختار صوتك من المكتبة الأول.", true); return; }
  S.busy = true;
  $("btnGenerate").disabled = true;
  $("btnGenerate").textContent = "بيطبع…";
  setPct(0); setStage(1, false);
  try {
    const r = await api().start({ text: S.text, temp: S.temp, gap: S.gap, chunk: S.chunk, tashkeel: S.tashkeel });
    if (!r || !r.ok) { throw new Error((r && r.error) || "مش قادر أبدأ"); }
    pollTimer = setInterval(poll, 500);
  } catch (e) {
    S.busy = false; $("btnGenerate").disabled = false; $("btnGenerate").textContent = "اطبع الصوت";
    toast(String(e.message || e), true);
  }
}

async function poll() {
  let st;
  try { st = await api().status(); } catch (e) { return; }
  if (!st) return;
  if (st.stage) setStage(st.stage, false);
  if (typeof st.pct === "number") setPct(st.pct);
  if (st.msg) $("tlInfo").textContent = st.msg;
  if (st.refPeaks) S.refPeaks = st.refPeaks;
  if (st.outPeaks) S.outPeaks = st.outPeaks;
  redrawAll();
  if (st.done || st.error) {
    clearInterval(pollTimer); pollTimer = null;
    S.busy = false; $("btnGenerate").disabled = false; $("btnGenerate").textContent = "اطبع الصوت";
    if (st.error) { setStage(0, false); toast(st.error, true); }
    else {
      setStage(4, true); setPct(100);
      S.lastOut = st.out;
      toast(`خلص: كلام ${st.audio_s} ثانية في ${st.gen_s} ثانية (${st.chunks} مقطع).`);
    }
  }
}

/* ---------- actions ---------- */
async function playOut() {
  const r = await api().play(); if (r && r.error) toast(r.error, true);
}
async function saveAs() {
  const r = await api().save_as(); if (r && r.error) toast(r.error, true); else if (r && r.saved) toast("اتحفظ: " + r.saved);
}
async function exportOut() {
  const r = await api().export(S.fmt);
  if (r && r.error) toast(r.error, true); else if (r && r.saved) toast("اتصدّر: " + r.saved);
}
async function openFile() {
  const r = await api().open_text_file();
  if (!r || r.cancelled) return;
  if (r.error) { toast(r.error, true); return; }
  $("txt").value = r.text; updateCounter();
  toast(`اتقرأ الملف: ${r.text.length} حرف.`);
}
function toggleTashkeel() {
  S.tashkeel = !S.tashkeel;
  $("btnTashkeel").textContent = "شكّل تلقائي: " + (S.tashkeel ? "مفعّل" : "مقفول");
  persist();
}
function pickFmt(f) {
  S.fmt = f;
  ["fmtWav", "fmtFlac", "fmtMp3"].forEach((id) => $(id).classList.toggle("on", id === "fmt" + f[0].toUpperCase() + f.slice(1)));
  persist();
}

/* ---------- قائمة كليك يمين (نسخ/لصق/قص/تحديد الكل) ---------- */
const ctx = document.createElement("div");
ctx.id = "ctxmenu";
ctx.style.cssText = "position:fixed;display:none;z-index:99;background:rgba(9,16,28,.98);border:1px solid rgba(46,168,255,.55);border-radius:10px;padding:6px;box-shadow:0 12px 40px rgba(0,0,0,.6);font-size:12px;min-width:150px";
ctx.innerHTML = ['لصق|paste','نسخ|copy','قص|cut','—|sep','تحديد الكل|all'].map(x=>{
  const [label,act]=x.split("|");
  if(act==="sep") return '<div style="height:1px;background:rgba(46,168,255,.2);margin:4px 2px"></div>';
  return `<div class="ctxitem" data-act="${act}" style="padding:7px 10px;border-radius:7px;cursor:pointer;color:#d7ecff">${label}</div>`;
}).join("");
document.body.appendChild(ctx);
ctx.addEventListener("click", async (e) => {
  const it = e.target.closest(".ctxitem"); if (!it) return;
  await ctxAction(it.dataset.act);
  ctx.style.display = "none";
});
document.addEventListener("click", () => { ctx.style.display = "none"; });
$("txt").addEventListener("contextmenu", (e) => {
  e.preventDefault();
  ctx.style.display = "block";
  ctx.style.left = Math.min(e.clientX, window.innerWidth - 170) + "px";
  ctx.style.top = Math.min(e.clientY, window.innerHeight - 190) + "px";
});
async function ctxAction(act) {
  const t = $("txt");
  if (act === "all") { t.focus(); t.select(); return; }
  const sel = t.value.substring(t.selectionStart, t.selectionEnd);
  if (act === "copy") {
    if (!sel) { toast("مفيش نص محدد.", true); return; }
    await api().copy_text(sel); toast("اتنسخ.");
  } else if (act === "cut") {
    if (!sel) { toast("مفيش نص محدد.", true); return; }
    await api().copy_text(sel);
    const s0 = t.selectionStart, s1 = t.selectionEnd;
    t.value = t.value.slice(0, s0) + t.value.slice(s1);
    t.setSelectionRange(s0, s0); updateCounter(); toast("اتقص.");
  } else if (act === "paste") {
    const r = await api().paste_text();
    if (r && r.error) { toast(r.error, true); return; }
    const txt = (r && r.text) || "";
    if (!txt) { toast("الحافظة فاضية.", true); return; }
    const s0 = t.selectionStart, s1 = t.selectionEnd;
    t.value = t.value.slice(0, s0) + txt + t.value.slice(s1);
    const pos = s0 + txt.length;
    t.setSelectionRange(pos, pos); updateCounter(); toast("اتلزق.");
  }
}

/* ---------- wiring ---------- */
$("btnAddVoice").onclick = addVoice;
$("btnGenerate").onclick = generate;
$("btnPlay").onclick = playOut;
$("btnSave").onclick = saveAs;
$("btnExport").onclick = exportOut;
$("btnOpenFile").onclick = openFile;
$("btnTashkeel").onclick = toggleTashkeel;
$("fmtWav").onclick = () => pickFmt("wav");
$("fmtFlac").onclick = () => pickFmt("flac");
$("fmtMp3").onclick = () => pickFmt("mp3");
$("selVoice").onchange = (e) => selectVoice(e.target.value);
window.addEventListener("resize", redrawAll);

/* ---------- التبويبات والمعجم ---------- */
function showTab(name) {
  document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  document.querySelectorAll("[data-panel]").forEach((p) => {
    const isDict = p.dataset.panel === "dict";
    if (isDict) { p.classList.toggle("on", name === "dict"); p.style.display = (name === "dict") ? "flex" : "none"; }
    else { p.style.display = (p.dataset.panel === name) ? "" : "none"; }
  });
  if (name === "dict") loadDict();
  setTimeout(redrawAll, 60);
}
document.querySelectorAll(".tab").forEach((b) => b.onclick = () => showTab(b.dataset.tab));

function pill(id, key) {
  const el = $(id);
  const sync = () => el.classList.toggle("on", !!S[key]);
  el.onclick = () => { S[key] = !S[key]; sync(); persist(); };
  sync();
}
function loadDict() {
  api().get_dict().then((r) => {
    const list = $("wordList");
    const words = (r && r.words) || [];
    list.innerHTML = words.length ? "" : '<span style="font-size:10px;color:var(--muted)">لسه مفيش كلمات.</span>';
    words.forEach((w) => {
      const el = document.createElement("span");
      el.className = "wtag"; el.textContent = w + " ✕";
      el.onclick = async () => { await api().remove_word(w); loadDict(); };
      list.appendChild(el);
    });
  });
}
async function addWord() {
  const v = $("dictInput").value.trim();
  if (!v) return;
  await api().add_word(v);
  $("dictInput").value = ""; loadDict();
}
async function checkText() {
  const box = $("issues");
  box.innerHTML = '<span style="color:var(--muted)">بيدقّق…</span>';
  const r = await api().check_text($("txt").value || "");
  if (r.error) { box.innerHTML = `<div class="issue"><b>${r.error}</b></div>`; return; }
  const cov = Math.round((r.coverage || 0) * 100);
  if (!r.issues.length) { box.innerHTML = `<div style="color:var(--good);font-size:11px">مفيش كلمات مشكوك فيها. تغطية المعجم ${cov}%.</div>`; return; }
  box.innerHTML = `<div style="font-size:10px;color:var(--muted)">تغطية المعجم ${cov}% — ${r.issues.length} كلمة</div>`;
  r.issues.forEach((it) => {
    const d = document.createElement("div");
    d.className = "issue";
    d.innerHTML = `<b>${it.word}</b>` + (it.suggestions || []).map((s) => `<span class="sug" data-s="${s}" data-w="${it.word}">${s}</span>`).join("");
    box.appendChild(d);
  });
  box.querySelectorAll(".sug").forEach((s) => s.onclick = async () => {
    const r2 = await api().apply_suggestion($("txt").value, s.dataset.w, s.dataset.s);
    if (r2 && r2.text) { $("txt").value = r2.text; updateCounter(); checkText(); }
  });
}
$("btnAddWord").onclick = addWord;
$("dictInput").addEventListener("keydown", (e) => { if (e.key === "Enter") addWord(); });
$("btnCheck").onclick = checkText;

/* ---------- boot ---------- */
async function boot() {
  let init = {};
  try { init = await api().init() || {}; } catch (e) {}
  S.voices = init.voices || [];
  S.current = init.current || null;
  S.refPeaks = init.refPeaks || null;
  if (init.settings) {
    S.temp = init.settings.temp ?? S.temp;
    S.gap = init.settings.gap ?? S.gap;
    S.chunk = init.settings.chunk ?? S.chunk;
    S.tashkeel = init.settings.tashkeel ?? S.tashkeel;
    S.fmt = init.settings.fmt || S.fmt;
  }
  $("chipModel").textContent = init.model_ready ? "الموديل جاهز على الجهاز" : "الموديل هينزل أول مرة (٢ جيجا)";
  if (init.text) { $("txt").value = init.text; }
  renderVoices();
  bindKnob("knobTemp", "temp", 0.1, 1.0, 0.05, "valTemp", (v) => v.toFixed(2));
  bindKnob("knobGap", "gap", 0, 0.5, 0.02, "valGap", (v) => v.toFixed(2));
  bindKnob("knobChunk", "chunk", 60, 155, 5, "valChunk", (v) => String(Math.round(v)));
  setKnob("knobTemp", "valTemp", S.temp, 0.1, 1.0, (v) => v.toFixed(2));
  setKnob("knobGap", "valGap", S.gap, 0, 0.5, (v) => v.toFixed(2));
  setKnob("knobChunk", "valChunk", S.chunk, 60, 155, (v) => String(Math.round(v)));
  toggleTashkeelInit();
  pill("tgTashkeel", "tashkeel");
  pill("tgSpell", "spell");
  pill("tgDict", "dictOn");
  showTab("text");
  pickFmt(S.fmt);
  updateCounter();
  setPct(0);
  redrawAll();
}
function toggleTashkeelInit() {
  $("btnTashkeel").textContent = "شكّل تلقائي: " + (S.tashkeel ? "مفعّل" : "مقفول");
}
window.addEventListener("pywebviewready", boot);
if (document.readyState !== "loading") setTimeout(() => { if (!window.pywebview) redrawAll(); }, 300);
