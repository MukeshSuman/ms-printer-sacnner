/** Manual both-sides printing: sheet preview, reload instructions and the pending "back side" card. */
import { useCallback, useEffect, useState } from "react";
import { api, duplex, DuplexJob } from "./api";
import { useT } from "./i18n";
import { Err, Seg } from "./ui";

export type Flip = "book" | "calendar";

/** "1-3,5" -> [1,2,3,5]; empty = all; invalid -> [] (the server validates again). */
export function parseRange(text: string, total: number): number[] {
  const s = text.replace(/\s/g, "");
  if (!s) return Array.from({ length: total }, (_, i) => i + 1);
  const out = new Set<number>();
  for (const part of s.split(",")) {
    const m = /^(\d+)(?:-(\d+))?$/.exec(part);
    if (!m) return [];
    const a = +m[1], b = +(m[2] ?? m[1]);
    if (a < 1 || b < a || b > total) return [];
    for (let i = a; i <= b; i++) out.add(i);
  }
  return [...out].sort((x, y) => x - y);
}

export function SheetPreview({ docId, pages, gray, dark, flip, setFlip }:
  { docId: string; pages: number[]; gray: boolean; dark: number; flip: Flip; setFlip: (f: Flip) => void }) {
  const { t } = useT();
  const sheets = Math.ceil(pages.length / 2);
  const [i, setI] = useState(0);
  const [turned, setTurned] = useState(false);
  const [ratio, setRatio] = useState(210 / 297);
  const n = Math.min(i, Math.max(sheets - 1, 0));
  const front = pages[n * 2], back = pages[n * 2 + 1];
  useEffect(() => setTurned(false), [n, flip, docId]);
  if (pages.length < 2) return <p className="rounded-xl bg-amber-100 p-3 text-sm text-amber-900">{t("dxNeedTwo")}</p>;
  const face = "absolute inset-0 overflow-hidden rounded bg-white shadow-lg [backface-visibility:hidden] [-webkit-backface-visibility:hidden]";
  const axis = flip === "book" ? "rotateY" : "rotateX";

  return (
    <div className="space-y-3">
      <Seg v={flip} set={setFlip} opts={[["book", `📖 ${t("dxBook")}`], ["calendar", `🗓️ ${t("dxCalendar")}`]]} />
      <p className="text-xs text-slate-500">{t(flip === "book" ? "dxBookHint" : "dxCalendarHint")}</p>

      <div className="rounded-xl bg-slate-100 p-4 dark:bg-slate-800">
        <button type="button" onClick={() => setTurned(!turned)} aria-label={t("dxTurn")}
          className="relative mx-auto block [perspective:1200px]" style={{ width: ratio > 1 ? "100%" : "min(100%, 15rem)", aspectRatio: String(ratio) }}>
          <div className="relative h-full w-full transition-transform duration-700 [transform-style:preserve-3d]" style={{ transform: `${axis}(${turned ? 180 : 0}deg)` }}>
            <div className={face}>
              <img src={api.pageUrl(docId, front, gray, dark)} alt="" className="h-full w-full object-contain"
                onLoad={(e) => setRatio(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight)} />
            </div>
            <div className={face} style={{ transform: `${axis}(180deg)` }}>
              {back ? <img src={api.pageUrl(docId, back, gray, dark)} alt="" className="h-full w-full object-contain" />
                : <div className="flex h-full items-center justify-center text-sm text-slate-400">{t("dxBlank")}</div>}
            </div>
          </div>
        </button>
        <p className="mt-3 text-center text-sm font-bold">
          {t("dxSheet")} {n + 1}/{sheets} · {turned ? `${t("dxBackSide")}: ${back ? `${t("dxPage")} ${back}` : t("dxBlank")}` : `${t("dxFrontSide")}: ${t("dxPage")} ${front}`}
        </p>
        <div className="mt-2 grid grid-cols-3 gap-2">
          <button type="button" className="btn btn-ghost !bg-white !py-2 dark:!bg-slate-700" disabled={n === 0} onClick={() => setI(n - 1)}>◀</button>
          <button type="button" className="btn btn-primary !py-2 text-sm" onClick={() => setTurned(!turned)}>🔄 {t("dxTurn")}</button>
          <button type="button" className="btn btn-ghost !bg-white !py-2 dark:!bg-slate-700" disabled={n >= sheets - 1} onClick={() => setI(n + 1)}>▶</button>
        </div>
      </div>
      <p className="text-sm">🧾 {t("dxPaper")}: <b>{sheets}</b>{pages.length % 2 ? ` · ${t("dxLastBlank")}` : ""}</p>
    </div>
  );
}

/** Three drawings: take the stack, turn it over, put it back in the rear tray. */
function Steps() {
  const { t } = useT();
  const sheet = "fill-white stroke-slate-500 stroke-2";
  const art = [
    <svg key="a" viewBox="0 0 80 80" className="h-20 w-20"><path d="M8 58h64l-6 14H14z" className="fill-slate-300" />
      <rect x="20" y="30" width="40" height="30" className={sheet} /><text x="40" y="49" textAnchor="middle" className="fill-slate-900 text-[14px] font-bold">1</text>
      <path d="M40 26V8m0 0-7 8m7-8 7 8" className="fill-none stroke-indigo-500 stroke-[4]" /></svg>,
    <svg key="b" viewBox="0 0 80 80" className="h-20 w-20"><rect x="22" y="20" width="36" height="48" className={sheet} />
      <path d="M12 30c8-24 48-24 56 0m0 0 2-11m-2 11-11-3" className="fill-none stroke-indigo-500 stroke-[4]" />
      <text x="40" y="50" textAnchor="middle" className="fill-slate-400 text-[11px]">{t("dxEmptySide")}</text></svg>,
    <svg key="c" viewBox="0 0 80 80" className="h-20 w-20"><rect x="22" y="8" width="36" height="50" className={sheet} />
      <rect x="22" y="44" width="36" height="8" className="fill-amber-400" />
      <path d="M12 52h10m36 0h10v22H12V52" className="fill-slate-300" /><path d="M70 18v22m0 0-6-8m6 8 6-8" className="fill-none stroke-indigo-500 stroke-[4]" /></svg>,
  ];
  return (
    <ol className="space-y-2">
      {(["dxStep1", "dxStep2", "dxStep3"] as const).map((k, i) => (
        <li key={k} className="flex items-center gap-3 rounded-xl bg-slate-100 p-2 dark:bg-slate-800">
          <div className="shrink-0">{art[i]}</div><p className="text-sm"><b>{i + 1}.</b> {t(k)}</p>
        </li>
      ))}
    </ol>
  );
}

export function PendingBacks({ refresh, onSent }: { refresh: number; onSent: (job: string) => void }) {
  const { t } = useT();
  const [jobs, setJobs] = useState<DuplexJob[]>([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => duplex.pending().then(setJobs).catch(() => {}), []);
  useEffect(() => { load(); }, [load, refresh]);
  const waiting = jobs.some((j) => ["pending", "processing"].includes(j.front_state));
  useEffect(() => { if (!jobs.length) return; const i = setInterval(load, waiting ? 3000 : 20000); return () => clearInterval(i); }, [jobs.length, waiting, load]);

  return (
    <>
      {jobs.map((j) => {
        const printing = ["pending", "processing"].includes(j.front_state);
        const failed = ["aborted", "canceled"].includes(j.front_state);
        return (
          <section key={j.id} className="card space-y-3 !ring-2 !ring-indigo-500">
            <div><h2 className="font-bold">↔️ {t("dxPendingTitle")}</h2>
              <p className="truncate text-sm text-slate-500">{j.title} · {t("dxPaper")}: {j.sheets} · {t("dxBackSide")}: {j.back_pages}</p></div>
            <p className={`text-sm font-semibold ${failed ? "text-red-600" : ""}`}>
              {printing ? `⏳ ${t("dxFrontPrinting")}` : failed ? `⚠️ ${t("dxFrontFailed")}` : `✅ ${t("dxFrontDone")}`}
            </p>
            {!printing && !failed && <Steps />}
            {j.sheets > j.back_pages.split(",").length && <p className="text-xs text-slate-500">{t("dxLastStays")}</p>}
            <Err text={err} />
            <div className="grid grid-cols-3 gap-2">
              <button className="btn btn-primary col-span-2" disabled={printing || busy} onClick={async () => {
                setBusy(true); setErr("");
                try { onSent((await duplex.back(j.id)).job); await load(); } catch (e) { setErr((e as Error).message); }
                setBusy(false);
              }}>🖨️ {t("dxPrintBack")}</button>
              <button className="btn btn-ghost text-sm" onClick={() => duplex.dismiss(j.id).then(load)}>{t("dxDrop")}</button>
            </div>
          </section>
        );
      })}
    </>
  );
}
