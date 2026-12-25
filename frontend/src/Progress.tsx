/** Live print progress (estimated): whole job + current page, and a calm note when the printer pauses. */
import { useEffect, useState } from "react";
import { api, PrinterState, Progress } from "./api";
import { useT } from "./i18n";
import { announce } from "./sound";

const DONE = ["completed", "canceled", "aborted", "expired"];

function Bar({ label, value, tone, moving }: { label: string; value: number; tone: string; moving: boolean }) {
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm font-semibold"><span>{label}</span><span className="tabular-nums">{value}%</span></div>
      <div className="h-3 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800" role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
        <div className={`h-full rounded-full transition-[width] duration-700 ${tone} ${moving ? "animate-pulse" : ""}`} style={{ width: `${value}%` }} />
      </div>
    </div>
  );
}

export default function JobProgress({ job, onState, onPrinter, onFinish }:
  { job: string; onState: (s: string) => void; onPrinter: (p: PrinterState) => void; onFinish: () => void }) {
  const { t, lang } = useT();
  const [state, setState] = useState("pending");
  const [p, setP] = useState<Progress | null>(null);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    let stop = false, timer = 0;
    setState("pending"); setP(null); setSent(false);
    const tick = async () => {
      try {
        const r = await api.job(job);
        if (stop) return;
        setState(r.state); onState(r.state); onPrinter(r.printer); setP(r.progress);
        setSent(r.printer.reasons.includes("cups-waiting-for-job-completed"));
        if (DONE.includes(r.state)) {
          // chime once per job; a job you cancelled yourself stays silent
          if (r.state === "completed") announce(t("soundPrintDone"), lang);
          else if (r.state === "aborted") announce(t("soundPrintFailed"), lang, false);
          return onFinish();
        }
      } catch { /* keep polling */ }
      timer = window.setTimeout(tick, 2000);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [job]); // callbacks are stable enough; re-polling only when the job changes

  const running = !DONE.includes(state);
  const done = state === "completed";
  return (
    <section className="card space-y-3" aria-live="polite">
      <div className="flex items-center justify-between gap-2">
        <div><div className="text-xs text-slate-500">{job}</div><b>{running && "⏳ "}{t(state as never)}</b></div>
        {running && <button className="btn btn-ghost !py-2 text-sm" onClick={() => api.cancel(job)}>{t("cancel")}</button>}
      </div>
      {p && !["canceled", "aborted"].includes(state) && (
        <>
          <Bar label={`${t("prTotal")} · ${done ? p.total : p.page - 1}/${p.total} ${t("prDone")}`} value={p.percent} tone={done ? "bg-emerald-500" : "bg-indigo-600"} moving={false} />
          {running && <Bar label={`${t("prPage")} ${p.page}/${p.total}`} value={p.page_percent} tone="bg-sky-500" moving={state === "processing"} />}
          {running && state === "processing" && (
            <p className="text-xs text-slate-500">{t("prEstimate")}{p.eta > 0 ? ` · ~${p.eta < 60 ? `${p.eta} ${t("prSec")}` : `${Math.ceil(p.eta / 60)} ${t("prMin")}`} ${t("prLeft")}` : ""}</p>
          )}
          {running && state === "processing" && (
            <p className={`rounded-xl p-2 text-sm ${p.late ? "bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-200" : "bg-sky-50 text-sky-900 dark:bg-sky-950 dark:text-sky-200"}`}>
              {p.late ? `⚠️ ${t("prLong")}` : `${sent ? `📨 ${t("prSent")} ` : ""}⏸️ ${t("prPause")}`}
            </p>
          )}
        </>
      )}
    </section>
  );
}
