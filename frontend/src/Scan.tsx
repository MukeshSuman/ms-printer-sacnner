import { useEffect, useRef, useState } from "react";
import { Caps, printScan, scan, session, Sess, Upload } from "./api";
import { Seg } from "./ui";
import { useT } from "./i18n";
import { announce, setSoundOn, soundOn, unlockSound } from "./sound";

type Crop = { x: number; y: number; w: number; h: number };

const PRESETS = [
  { key: "pDoc", icon: "📄", dpi: 300, mode: "Grayscale8", level: "balanced", fmt: "pdf" },
  { key: "pColor", icon: "🎨", dpi: 300, mode: "RGB24", level: "balanced", fmt: "pdf" },
  { key: "pPhoto", icon: "🖼️", dpi: 600, mode: "RGB24", level: "original", fmt: "jpg" },
  { key: "pSmall", icon: "💬", dpi: 150, mode: "RGB24", level: "small", fmt: "pdf" },
] as const;

export default function Scan({ onSaved, onPrint }: { onSaved: () => void; onPrint: (u: Upload) => void }) {
  const { t, lang } = useT();
  const [sound, setSound] = useState(soundOn);
  const [caps, setCaps] = useState<Caps | null>(null);
  const [dpi, setDpi] = useState(300);
  const [mode, setMode] = useState("RGB24");
  const [area, setArea] = useState("full");
  const [crop, setCrop] = useState<Crop | null>(null);
  const [prev, setPrev] = useState("");
  const [sid, setSid] = useState<string | null>(null);
  const [sess, setSess] = useState<Sess | null>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [fmt, setFmt] = useState("pdf");
  const [level, setLevel] = useState("balanced");
  const [title, setTitle] = useState("");
  const [done, setDone] = useState("");
  const [view, setView] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<[number, number] | null>(null);

  const loadCaps = (refresh = false) => scan.caps(refresh).then((c) => {
    setCaps(c); setErr("");
    setDpi(c.resolutions.includes(300) ? 300 : c.resolutions[0]);
    setMode(c.color_modes.includes("RGB24") ? "RGB24" : c.color_modes[0]);
  }).catch((e) => setErr(e.message));
  useEffect(() => {
    loadCaps();
    const old = localStorage.getItem("scanSession"); // scanned pages survive a page reload
    if (old) session(old).then((m) => { setSid(old); setSess(m); }).catch(() => localStorage.removeItem("scanSession"));
  }, []);
  useEffect(() => { if (sid) localStorage.setItem("scanSession", sid); else localStorage.removeItem("scanSession"); }, [sid]);

  async function run(label: string, f: () => Promise<void>) {
    setErr(""); setDone(""); setBusy(label);
    try { await f(); } catch (e) { setErr((e as Error).message); if (label === "scan") announce(t("soundFailed"), lang, false); }
    setBusy("");
  }
  const doPreview = () => run("preview", async () => { setPrev(await scan.preview(mode)); setCrop(null); if (area === "crop") setArea("full"); });
  const doScan = () => run("scan", async () => {
    let id = sid;
    if (!id) { id = (await scan.newSession()).id; setSid(id); }
    const c = area === "crop" && crop ? crop : { x: 0, y: 0, w: 1, h: 1 };
    const s = await scan.page(id, { dpi, mode, area, ...c });
    setSess(s);
    announce(t("soundPageDone").replace("{n}", String(s.pages.length)), lang);
  });
  const change = (f: () => Promise<Sess>) => run("edit", async () => setSess(await f()));
  const finish = (thenPrint = false) => run("finish", async () => {
    const r = await scan.finish(sid!, { fmt: thenPrint ? "pdf" : fmt, level, title });
    setSid(null); setSess(null); setTitle(""); onSaved();
    if (thenPrint) onPrint(await printScan(r.id));
    else setDone(`${t("saved")}: ${r.title} (${Math.round(r.size / 1024)} KB)`);
  });

  const pt = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))] as [number, number]; };
  const pages = sess?.pages ?? [];

  if (!caps) return (
    <div className="card space-y-3 text-center text-slate-500">
      <div>{err ? `⚠️ ${err}` : "…"}</div>
      {err && <button className="btn btn-ghost" onClick={() => loadCaps(true)}>↻ {t("retry")}</button>}
    </div>);

  return (
    <div className="space-y-4 md:grid md:grid-cols-2 md:items-start md:gap-4 md:space-y-0">
      <div className="space-y-4">
      {done && <div className="card !bg-emerald-50 font-semibold text-emerald-700 dark:!bg-emerald-950 dark:text-emerald-300">✅ {done}</div>}
      <section className="card space-y-3">
        <h2 className="font-bold">{t("scanOpts")}</h2>
        <div className="grid grid-cols-4 gap-2">
          {PRESETS.filter((x) => caps.resolutions.includes(x.dpi) && caps.color_modes.includes(x.mode)).map((x) => (
            <button key={x.key} onClick={() => { setDpi(x.dpi); setMode(x.mode); setLevel(x.level); setFmt(x.fmt); }}
              className={`flex flex-col items-center rounded-xl p-2 text-xs font-semibold ${dpi === x.dpi && mode === x.mode && level === x.level ? "bg-indigo-600 text-white" : "bg-slate-200 dark:bg-slate-800"}`}>
              <span className="text-xl">{x.icon}</span>{t(x.key)}
            </button>
          ))}
        </div>
        <div><div className="mb-1 text-sm font-semibold">{t("dpi")}</div><Seg v={dpi} set={setDpi} opts={caps.resolutions.map((r) => [r, String(r)])} /></div>
        <div><div className="mb-1 text-sm font-semibold">{t("mode")}</div>
          <Seg v={mode} set={setMode} opts={caps.color_modes.map((m) => [m, m === "RGB24" ? `🌈 ${t("rgb")}` : m === "Grayscale8" ? `⚫ ${t("gray")}` : "◐ B/W"])} /></div>
        <div><div className="mb-1 text-sm font-semibold">{t("area")}</div>
          <Seg v={area} set={(a) => { setArea(a); if (a === "crop" && !prev) doPreview(); }} opts={[["full", t("full")], ["a4", t("a4")], ["crop", t("crop")]]} /></div>
        {area === "crop" && prev && (
          <div>
            <p className="mb-1 text-xs text-slate-500">{crop ? `✂️ ${t("cropSet")}` : t("cropHint")}</p>
            <div ref={box} className="relative mx-auto w-full touch-none select-none overflow-hidden rounded-xl bg-slate-100"
              onPointerDown={(e) => { drag.current = pt(e); setCrop(null); (e.target as Element).setPointerCapture?.(e.pointerId); }}
              onPointerMove={(e) => { if (!drag.current) return; const [a, b] = drag.current, [c, d] = pt(e); setCrop({ x: Math.min(a, c), y: Math.min(b, d), w: Math.abs(c - a), h: Math.abs(d - b) }); }}
              onPointerUp={() => { drag.current = null; setCrop((c) => (c && c.w > 0.03 && c.h > 0.03 ? c : null)); }}>
              <img src={prev} alt="" className="pointer-events-none block w-full" draggable={false} />
              {crop && <div className="absolute border-2 border-indigo-500 bg-indigo-500/20" style={{ left: `${crop.x * 100}%`, top: `${crop.y * 100}%`, width: `${crop.w * 100}%`, height: `${crop.h * 100}%` }} />}
            </div>
          </div>
        )}
        {area !== "crop" && prev && <img src={prev} alt="" className="mx-auto max-h-60 rounded-xl" />}
        <button className="btn btn-ghost w-full" disabled={!!busy} onClick={doPreview}>👁️ {busy === "preview" ? t("scanning") : t("previewScan")}</button>
      </section>

      {err && <div className="card !bg-red-50 text-red-700 dark:!bg-red-950 dark:text-red-300">⚠️ {err}</div>}

      </div>
      <div className="space-y-4">
      {pages.length > 0 && (
        <section className="card space-y-3">
          <h2 className="font-bold">{t("pagesScanned")} ({pages.length})</h2>
          <div className="grid grid-cols-2 gap-3">
            {pages.map((name, i) => (
              <div key={name} className="space-y-1.5 rounded-xl bg-slate-100 p-2 dark:bg-slate-800">
                <img src={scan.thumb(sid!, name, i)} alt={`${i + 1}`} className="mx-auto h-40 cursor-zoom-in object-contain" onClick={() => setView(i)} />
                <div className="grid grid-cols-2 gap-1 text-sm">
                  <button className="btn btn-ghost !p-1.5" disabled={!!busy} onClick={() => change(() => scan.rotate(sid!, i, 270))}>⟲ {t("left")}</button>
                  <button className="btn btn-ghost !p-1.5" disabled={!!busy} onClick={() => change(() => scan.rotate(sid!, i, 90))}>⟳ {t("right")}</button>
                </div>
                <div className="grid grid-cols-3 gap-1 text-sm">
                  <button className="btn btn-ghost !p-1.5" disabled={i === 0} onClick={() => { const o = pages.map((_, k) => k); [o[i - 1], o[i]] = [o[i], o[i - 1]]; change(() => scan.reorder(sid!, o)); }}>◀</button>
                  <button className="btn btn-ghost !p-1.5" disabled={i === pages.length - 1} onClick={() => { const o = pages.map((_, k) => k); [o[i + 1], o[i]] = [o[i], o[i + 1]]; change(() => scan.reorder(sid!, o)); }}>▶</button>
                  <button className="btn btn-ghost !p-1.5" title={t("remove")} onClick={() => change(() => scan.remove(sid!, i))}>🗑</button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {view !== null && sid && pages[view] && (
        <div className="fixed inset-0 z-50 flex flex-col bg-black/90" onClick={() => setView(null)}>
          <div className="flex flex-wrap items-center justify-between gap-2 p-3 text-white" onClick={(e) => e.stopPropagation()}>
            <span className="whitespace-nowrap font-semibold">{view + 1} / {pages.length}</span>
            <div className="flex gap-2">
              <button className="btn btn-ghost !px-4 !py-2 !text-white" disabled={view === 0} onClick={() => setView(view - 1)}>◀</button>
              <button className="btn btn-ghost !px-4 !py-2 !text-white" disabled={view === pages.length - 1} onClick={() => setView(view + 1)}>▶</button>
              <a className="btn btn-ghost !p-2 !text-white" aria-label={t("openNew")} href={scan.full(sid, pages[view], view)} target="_blank" rel="noreferrer">↗<span className="hidden sm:inline">{t("openNew")}</span></a>
              <button className="btn btn-ghost !p-2 !text-white" aria-label={t("closeBtn")} onClick={() => setView(null)}>✕<span className="hidden sm:inline">{t("closeBtn")}</span></button>
            </div>
          </div>
          <div className="flex-1 overflow-auto p-2" onClick={() => setView(null)}>
            <img src={scan.full(sid, pages[view], view)} alt={`${view + 1}`} className="mx-auto max-h-full max-w-full object-contain" onClick={(e) => e.stopPropagation()} />
          </div>
        </div>
      )}

      <button className={`btn w-full text-sm ${sound ? "btn-primary" : "btn-ghost"}`} aria-pressed={sound} onClick={() => {
        const on = !sound; setSound(on); setSoundOn(on);
        if (on) { unlockSound(); announce(t("soundTest"), lang); }  // the tap itself lets the browser play sound
      }}>{sound ? `🔊 ${t("soundOn")}` : `🔇 ${t("soundOff")}`}</button>
      <p className="px-1 text-sm text-slate-500">📄 {t("putPage")}</p>
      <button className="btn btn-primary w-full text-lg" disabled={!!busy} onClick={doScan}>
        📷 {busy === "scan" ? t("scanning") : pages.length ? t("scanNext") : t("scanPage")}
      </button>

      {pages.length > 0 && (
        <section className="card space-y-3">
          <h2 className="font-bold">{t("finish")}</h2>
          <Seg v={fmt} set={setFmt} opts={[["pdf", "PDF"], ["jpg", "JPEG"], ["png", "PNG"]]} />
          {fmt === "pdf" && <div><div className="mb-1 text-sm font-semibold">{t("size")}</div>
            <Seg v={level} set={setLevel} opts={[["original", t("original")], ["balanced", t("balanced")], ["small", t("small")]]} /></div>}
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t("titleHint")} className="w-full rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800" />
          <div className="grid grid-cols-3 gap-2">
            <button className="btn btn-primary col-span-2" disabled={!!busy} onClick={() => finish()}>💾 {t("finish")}</button>
            <button className="btn btn-ghost" disabled={!!busy} onClick={() => { scan.discard(sid!); setSid(null); setSess(null); }}>{t("discard")}</button>
          </div>
          <button className="btn btn-ghost w-full" disabled={!!busy} onClick={() => finish(true)}>🖨️ {t("saveAndPrint")}</button>
        </section>
      )}
      </div>
    </div>
  );
}
