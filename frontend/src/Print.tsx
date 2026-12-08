import { useCallback, useEffect, useRef, useState } from "react";
import { api, Job, PrinterState, Upload } from "./api";
import { useT } from "./i18n";
import { Seg } from "./ui";

const DONE = ["completed", "canceled", "aborted"];

export default function Print({ incoming }: { incoming: Upload | null }) {
  const { t } = useT();
  const [doc, setDoc] = useState<Upload | null>(null);
  const [color, setColor] = useState(false);
  const [copies, setCopies] = useState(1);
  const [pages, setPages] = useState("");
  const [orient, setOrient] = useState("auto");
  const [fit, setFit] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [active, setActive] = useState<string | null>(null);
  const [jobState, setJobState] = useState("pending");
  const [printer, setPrinter] = useState<PrinterState | null>(null);
  const [history, setHistory] = useState<Job[]>([]);
  const [sel, setSel] = useState(1);
  const file = useRef<HTMLInputElement>(null);

  const loadHistory = useCallback(() => api.jobs().then(setHistory).catch(() => {}), []);
  useEffect(() => { loadHistory(); }, [loadHistory]);
  useEffect(() => { api.printer(color).then(setPrinter).catch(() => {}); }, [color, active]);

  // a document handed over from Library / Scan ("print this")
  useEffect(() => { if (incoming) { setDoc(incoming); setPages(""); setSel(1); setActive(null); setErr(""); } }, [incoming]);

  // live job status: poll every 2 s until it finishes
  useEffect(() => {
    if (!active) return;
    const i = setInterval(async () => {
      try {
        const r = await api.job(active);
        setJobState(r.state); setPrinter(r.printer);
        if (DONE.includes(r.state)) { clearInterval(i); loadHistory(); }
      } catch { /* keep polling */ }
    }, 2000);
    return () => clearInterval(i);
  }, [active, loadHistory]);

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
      const r = await api.submit(doc.id, { color, copies, pages, orientation: orient, fit });
      setActive(r.job); setJobState("pending");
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
      <input ref={file} type="file" hidden accept="application/pdf,image/jpeg,image/png"
        onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />

      {printer?.messages.map((m) => (
        <div key={m.code} className={`card font-semibold ${m.level === "error" ? "!bg-red-50 text-red-700 dark:!bg-red-950 dark:text-red-300" : "!bg-amber-50 text-amber-800 dark:!bg-amber-950 dark:text-amber-300"}`}>
          {m.level === "error" ? "⚠️" : "ℹ️"} {m.text}
        </div>
      ))}

      {!doc ? (
        <button onClick={() => file.current?.click()} disabled={busy}
          className="card flex w-full flex-col items-center gap-2 border-2 border-dashed py-14 text-slate-500">
          <span className="text-5xl">📄</span><b className="text-lg">{t("chooseFile")}</b>
          <span className="text-sm">{busy ? "…" : t("drop")}</span>
        </button>
      ) : (
        <div className="space-y-4 md:grid md:grid-cols-2 md:items-start md:gap-4 md:space-y-0">
          <section className="card space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0"><div className="truncate font-bold">{doc.name}</div>
                <div className="text-sm text-slate-500">{doc.pages} {t("pagesTotal")}</div></div>
              <button className="btn btn-ghost !py-2 text-sm" onClick={() => file.current?.click()}>{t("newFile")}</button>
            </div>
            <div className="overflow-hidden rounded-xl bg-slate-100 p-2 dark:bg-slate-800">
              <img key={`${doc.id}${sel}${color}`} src={api.pageUrl(doc.id, sel, !color)} alt={t("preview")}
                className="mx-auto max-h-[50vh] rounded shadow" />
            </div>
            {doc.pages > 1 && (
              <div className="flex gap-2 overflow-x-auto pb-1">
                {Array.from({ length: Math.min(doc.pages, 30) }, (_, i) => i + 1).map((n) => (
                  <button key={n} onClick={() => setSel(n)}
                    className={`shrink-0 rounded-lg px-3 py-1.5 text-sm font-semibold ${sel === n ? "bg-indigo-600 text-white" : "bg-slate-200 dark:bg-slate-800"}`}>{n}</button>
                ))}
              </div>
            )}
          </section>

          <div className="space-y-4">
          <section className="card space-y-4">
            <Seg v={color ? "c" : "b"} set={(k) => setColor(k === "c")} opts={[["b", `⚫ ${t("bw")}`], ["c", `🌈 ${t("color")}`]]} />
            {color && <p className="text-xs text-slate-500">{t("confirmColor")}</p>}
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm font-semibold">{t("copies")}
                <div className="mt-1 flex items-center overflow-hidden rounded-xl bg-slate-200 dark:bg-slate-800">
                  <button className="px-4 py-3 text-xl" onClick={() => setCopies(Math.max(1, copies - 1))}>−</button>
                  <b className="flex-1 text-center">{copies}</b>
                  <button className="px-4 py-3 text-xl" onClick={() => setCopies(Math.min(50, copies + 1))}>+</button>
                </div></label>
              <label className="block text-sm font-semibold">{t("pages")}
                <input value={pages} onChange={(e) => setPages(e.target.value)} placeholder="1-3,5" inputMode="numeric"
                  className="mt-1 w-full rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800" /></label>
            </div>
            <p className="-mt-2 text-xs text-slate-500">{t("pagesHint")}</p>
            <div><div className="mb-1 text-sm font-semibold">{t("orientation")}</div>
              <Seg v={orient} set={setOrient} opts={[["auto", t("auto")], ["portrait", t("portrait")], ["landscape", t("landscape")]]} /></div>
            <label className="flex items-center justify-between font-semibold">{t("fit")}
              <input type="checkbox" checked={fit} onChange={(e) => setFit(e.target.checked)} className="h-6 w-6 accent-indigo-600" /></label>
          </section>

          {err && <div className="card !bg-red-50 text-red-700 dark:!bg-red-950 dark:text-red-300">⚠️ {err}</div>}

          {active && (
            <div className="card flex items-center justify-between gap-2">
              <div><div className="text-sm text-slate-500">{active}</div>
                <b>{running && "⏳ "}{t(jobState as never)}</b></div>
              {running && <button className="btn btn-ghost !py-2" onClick={() => api.cancel(active)}>{t("cancel")}</button>}
            </div>
          )}
          <button className="btn btn-primary w-full text-lg" disabled={busy || running} onClick={go}>
            🖨️ {busy ? t("printing") : t("printNow")}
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
