import { useCallback, useEffect, useRef, useState } from "react";
import { api, duplex, InUse, Job, printers, PrinterState, Upload } from "./api";
import { Flip, parseRange, PendingBacks, SheetPreview } from "./Duplex";
import { useT } from "./i18n";
import JobProgress from "./Progress";
import SoundToggle from "./SoundToggle";
import { Seg } from "./ui";

const DONE = ["completed", "canceled", "aborted", "expired"];

export default function Print({ incoming, version }: { incoming: Upload | null; version: number }) {
  const { t } = useT();
  const [doc, setDoc] = useState<Upload | null>(null);
  const [color, setColor] = useState(false);
  const [copies, setCopies] = useState(1);
  const [pages, setPages] = useState("");
  const [orient, setOrient] = useState("auto");
  const [fit, setFit] = useState(true);
  const [dark, setDark] = useState(() => Number(localStorage.getItem("dark")) || 0); // remembered per device
  useEffect(() => { localStorage.setItem("dark", String(dark)); }, [dark]);
  // what the chosen printers can do; null until known (then everything behaves as before)
  const [use, setUse] = useState<{ bw: InUse; color: InUse | null } | null>(null);
  useEffect(() => { printers.current().then((u) => { setUse(u); if (!u.color) setColor(false); }).catch(() => {}); }, [version]);
  const now = (color ? use?.color : use?.bw) ?? null;
  // page 1 on top: needed for face-up printers only; a choice made by hand is remembered per printer
  const key = `reverse:${now?.queue ?? ""}`;
  const [, redraw] = useState(0);
  const faceUp = now?.face_up ?? true;
  const kept = localStorage.getItem(key);
  const reverse = kept ? kept === "1" : faceUp && localStorage.getItem("reverse") !== "0";
  const setReverse = (on: boolean) => { localStorage.setItem(key, on ? "1" : "0"); redraw((n) => n + 1); };
  const [paper, setPaper] = useState("A4");
  const media = now?.media.includes(paper) ? paper : "A4";
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [active, setActive] = useState<string | null>(null);
  const [jobState, setJobState] = useState("pending");
  const [printer, setPrinter] = useState<PrinterState | null>(null);
  const [history, setHistory] = useState<Job[]>([]);
  const [sel, setSel] = useState(1);
  const [both, setBoth] = useState(false);
  const auto = !!now?.auto_duplex; // the printer turns the sheet itself
  const [flip, setFlip] = useState<Flip>("book");
  const [dxRefresh, setDxRefresh] = useState(0);
  const file = useRef<HTMLInputElement>(null);
  const photo = useRef<HTMLInputElement>(null);

  const loadHistory = useCallback(() => api.jobs().then(setHistory).catch(() => {}), []);
  useEffect(() => { loadHistory(); }, [loadHistory]);
  useEffect(() => { api.printer(color).then(setPrinter).catch(() => {}); }, [color, active]);

  // a document handed over from Library / Scan ("print this")
  useEffect(() => { if (incoming) { setDoc(incoming); setPages(""); setSel(1); setActive(null); setErr(""); } }, [incoming]);

  // after a reload, pick up a job that is still printing
  useEffect(() => {
    const live = history[0];
    if (!active && live && ["pending", "processing"].includes(live.state)) { setActive(live.cups_job); setJobState(live.state); }
  }, [history]); // eslint-disable-line

  async function pick(f?: File) {
    if (!f) return;
    setErr(""); setBusy(true);
    try { setDoc(await api.upload(f)); setPages(""); setSel(1); setActive(null); }
    catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }
  async function go() {
    if (!doc) return;
    setErr(""); setBusy(true);
    try {
      const r = both && doc.pages > 1 && !auto ? await duplex.start(doc.id, { color, pages, flip, dark })
        : await api.submit(doc.id, { color, copies, pages, orientation: orient, fit, dark, reverse, media, sides: both && doc.pages > 1 ? flip : "" });
      setActive(r.job); setJobState("pending"); setDxRefresh((n) => n + 1);
    } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }
  async function reprint(j: Job) {
    const r = await fetch(`/api/print/${j.upload_id}`); if (!r.ok) return;
    setDoc(await r.json()); setColor(!!j.color); setCopies(j.copies); setPages(j.pages); setActive(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const running = !!active && !DONE.includes(jobState);
  return (
    <>
      {/* two inputs on purpose: if images are accepted too, Android opens camera/gallery instead of Files */}
      {([[file, "application/pdf,.pdf"], [photo, "image/jpeg,image/png"]] as const).map(([ref, accept]) => (
        <input key={accept} ref={ref} type="file" hidden accept={accept}
          onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
      ))}

      {printer?.messages.map((m) => (
        <div key={m.code} className={`card font-semibold ${m.level === "error" ? "!bg-red-50 text-red-700 dark:!bg-red-950 dark:text-red-300" : "!bg-amber-50 text-amber-800 dark:!bg-amber-950 dark:text-amber-300"}`}>
          {m.level === "error" ? "⚠️" : "ℹ️"} {m.text}
        </div>
      ))}

      <SoundToggle />

      {active && <JobProgress job={active} onState={setJobState} onPrinter={setPrinter} onFinish={() => { loadHistory(); setDxRefresh((n) => n + 1); }} />}

      <PendingBacks refresh={dxRefresh} onSent={(job) => { setActive(job); setJobState("pending"); loadHistory(); }} />

      {!doc ? (
        <div className="grid grid-cols-2 gap-3">
          {([[file, "📄", "chooseFile", "chooseFileHint"], [photo, "🖼️", "choosePhoto", "choosePhotoHint"]] as const).map(([ref, icon, title, hint]) => (
            <button key={title} onClick={() => ref.current?.click()} disabled={busy}
              className="card flex flex-col items-center gap-2 border-2 border-dashed py-12 text-slate-500">
              <span className="text-5xl">{icon}</span><b className="text-lg">{t(title)}</b>
              <span className="text-sm">{busy ? "…" : t(hint)}</span>
            </button>
          ))}
        </div>
      ) : (
        <div className="space-y-4 md:grid md:grid-cols-2 md:items-start md:gap-4 md:space-y-0">
          <section className="card space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0"><div className="truncate font-bold">{doc.name}</div>
                <div className="text-sm text-slate-500">{doc.pages} {t("pagesTotal")}</div></div>
              <button className="btn btn-ghost !py-2 text-sm" onClick={() => { setDoc(null); setErr(""); }}>{t("newFile")}</button>
            </div>
            {both && doc.pages > 1 ? (
              <SheetPreview docId={doc.id} pages={parseRange(pages, doc.pages)} gray={!color} dark={dark} flip={flip} setFlip={setFlip} />
            ) : (<>
            <div className="overflow-hidden rounded-xl bg-slate-100 p-2 dark:bg-slate-800">
              <img key={`${doc.id}${sel}${color}`} src={api.pageUrl(doc.id, sel, !color, dark)} alt={t("preview")}
                className="mx-auto max-h-[50vh] rounded shadow" />
            </div>
            {doc.pages > 1 && (
              <div className="flex gap-2 overflow-x-auto pb-1">
                {Array.from({ length: Math.min(doc.pages, 30) }, (_, i) => i + 1).map((n) => (
                  <button key={n} onClick={() => setSel(n)}
                    className={`min-h-10 min-w-10 shrink-0 rounded-lg px-3 py-1.5 text-sm font-semibold ${sel === n ? "bg-indigo-600 text-white" : "bg-slate-200 dark:bg-slate-800"}`}>{n}</button>
                ))}
              </div>
            )}
            </>)}
          </section>

          <div className="space-y-4">
          <section className="card space-y-4">
            {use && !use.color ? <p className="font-semibold">⚫ {t("bw")}</p>
              : <Seg v={color ? "c" : "b"} set={(k) => setColor(k === "c")} opts={[["b", `⚫ ${t("bw")}`], ["c", `🌈 ${t("color")}`]]} />}
            {color && <p className="text-xs text-slate-500">{t("confirmColor")}</p>}
            {!color && (
              <label className="block text-sm font-semibold">
                <span className="flex justify-between"><span>{t("darkness")}</span><span>{dark ? `+${dark}%` : t("normal")}</span></span>
                <input type="range" min={0} max={100} step={10} value={dark} onChange={(e) => setDark(Number(e.target.value))}
                  className="mt-1 h-8 w-full accent-indigo-600" />
                <span className="block text-xs font-normal text-slate-500">{t("darknessHint")}</span>
              </label>
            )}
            {doc.pages > 1 && (
              <label className="flex items-center justify-between gap-3 rounded-xl bg-indigo-50 p-3 font-bold dark:bg-indigo-950">
                <span>↔️ {t("dxBoth")}<span className="block text-xs font-normal text-slate-500">{t(auto ? "dxAutoHint" : "dxBothHint")}</span></span>
                <input type="checkbox" checked={both} onChange={(e) => setBoth(e.target.checked)} className="h-6 w-6 shrink-0 accent-indigo-600" />
              </label>
            )}
            <div className={`grid gap-3 ${both && doc.pages > 1 && !auto ? "grid-cols-1" : "grid-cols-2"}`}>
              {!(both && doc.pages > 1 && !auto) && (
              <label className="block text-sm font-semibold">{t("copies")}
                <div className="mt-1 flex items-center overflow-hidden rounded-xl bg-slate-200 dark:bg-slate-800">
                  <button className="px-4 py-3 text-xl" onClick={() => setCopies(Math.max(1, copies - 1))}>−</button>
                  <b className="flex-1 text-center">{copies}</b>
                  <button className="px-4 py-3 text-xl" onClick={() => setCopies(Math.min(50, copies + 1))}>+</button>
                </div></label>
              )}
              <label className="block text-sm font-semibold">{t("pages")}
                <input value={pages} onChange={(e) => setPages(e.target.value)} placeholder="1-3,5" inputMode="numeric"
                  className="mt-1 w-full rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800" /></label>
            </div>
            <p className="-mt-2 text-xs text-slate-500">{t("pagesHint")}</p>
            {now && now.media.length > 1 && !(both && !auto) && (
              <div><div className="mb-1 text-sm font-semibold">{t("paper")}</div>
                <Seg v={media} set={setPaper} opts={now.media.map((m) => [m, m])} /></div>
            )}
            {both && doc.pages > 1 && !auto ? <>
              <p className="text-xs text-slate-500">{t("dxOneSet")}</p>
              {!faceUp && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">⚠️ {t("dxFaceDown")}</p>}
            </> : (<>
            {doc.pages > 1 && !both && (
              <label className="flex items-center justify-between gap-3 rounded-xl bg-indigo-50 p-3 font-bold dark:bg-indigo-950">
                <span>🔃 {t("reverse")}<span className="block text-xs font-normal text-slate-500">{reverse ? t("reverseOn") : t("reverseOff")}</span></span>
                <input type="checkbox" checked={reverse} onChange={(e) => setReverse(e.target.checked)} className="h-6 w-6 shrink-0 accent-indigo-600" />
              </label>
            )}
            <div><div className="mb-1 text-sm font-semibold">{t("orientation")}</div>
              <Seg v={orient} set={setOrient} opts={[["auto", t("auto")], ["portrait", t("portrait")], ["landscape", t("landscape")]]} /></div>
            <label className="flex items-center justify-between font-semibold">{t("fit")}
              <input type="checkbox" checked={fit} onChange={(e) => setFit(e.target.checked)} className="h-6 w-6 shrink-0 accent-indigo-600" /></label>
            </>)}
          </section>

          {err && <div className="card !bg-red-50 text-red-700 dark:!bg-red-950 dark:text-red-300">⚠️ {err}</div>}

          <button className="btn btn-primary w-full text-lg" disabled={busy || running || (both && doc.pages > 1 && parseRange(pages, doc.pages).length < 2)} onClick={go}>
            🖨️ {busy ? t("printing") : both && doc.pages > 1 && !auto ? t("dxPrintFront") : t("printNow")}
          </button>
          </div>
        </div>
      )}

      {history.length > 0 && (
        <section className="space-y-2">
          <h2 className="px-1 text-sm font-bold uppercase tracking-wide text-slate-500">{t("history")}</h2>
          {history.slice(0, 8).map((j) => (
            <div key={j.id} className="card flex items-center justify-between gap-2 !p-3">
              <div className="min-w-0">
                <div className="truncate font-semibold">{j.color ? "🌈" : "⚫"} {j.title}</div>
                <div className="text-xs text-slate-500">{j.cups_job} · ×{j.copies} · {t(j.state as never)}</div>
              </div>
              {j.reprintable && <button className="btn btn-ghost !px-3 !py-2 text-sm" onClick={() => reprint(j)}>↻</button>}
            </div>
          ))}
        </section>
      )}
    </>
  );
}
