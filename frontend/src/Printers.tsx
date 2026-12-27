/** Settings: which printers to use, and a guide for connecting a new one (brand -> model -> commands). */
import { useCallback, useEffect, useState } from "react";
import { Model, printers, Queue, QueueConf } from "./api";
import { Key, useT } from "./i18n";
import { Err, Seg } from "./ui";

const field = "w-full min-w-0 rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800";
const TOP = ["Epson", "Canon", "HP", "Brother", "Kyocera", "Ricoh"];
const LEVEL = { ipp: "🟢", debian: "🔵", maker: "🟡", hard: "🔴" } as const;

function Pick({ mode, queues, conf, set }: { mode: "bw" | "color"; queues: Queue[]; conf: QueueConf; set: (c: QueueConf) => void }) {
  const { t } = useT();
  const list = mode === "color" ? queues.filter((q) => q.color) : queues;
  const q = queues.find((x) => x.name === conf.queue);
  const row = "flex min-h-11 items-center justify-between gap-3 text-sm";
  const box = "h-6 w-6 shrink-0 accent-indigo-600";
  return (
    <div className="space-y-1 rounded-xl bg-slate-100 p-3 dark:bg-slate-800/60">
      <label className="block text-sm font-bold">{mode === "bw" ? `⚫ ${t("prBw")}` : `🌈 ${t("prColor")}`}
        <select className={`${field} mt-1 font-normal`} value={conf.queue} onChange={(e) => {
          const n = queues.find((x) => x.name === e.target.value);
          set({ queue: e.target.value, face_up: n?.face_up ?? true, auto_duplex: n?.duplex_hint ?? false });
        }}>
          {mode === "color" && <option value="">{t("prNoColor")}</option>}
          {conf.queue && !q && <option value={conf.queue}>⚠️ {conf.queue}</option>}
          {list.map((x) => <option key={x.name} value={x.name}>{x.name}{x.known ? ` · ${x.known}` : ""}</option>)}
        </select>
      </label>
      {conf.queue && !q && <p className="text-xs text-red-600">{t("prMissing")}</p>}
      {q && <p className="break-words text-xs text-slate-500">{q.model} · {q.media.join(", ")}</p>}
      {conf.queue && (
        <label className={row}><span>{t("prFaceUp")}<span className="block text-xs text-slate-500">{t("prFaceUpHint")}</span></span>
          <input type="checkbox" className={box} checked={conf.face_up} onChange={(e) => set({ ...conf, face_up: e.target.checked })} /></label>
      )}
      {q?.duplex && (
        <label className={row}><span>{t("prDuplex")}<span className="block text-xs text-slate-500">{t("prDuplexHint")}</span></span>
          <input type="checkbox" className={box} checked={conf.auto_duplex} onChange={(e) => set({ ...conf, auto_duplex: e.target.checked })} /></label>
      )}
    </div>
  );
}

function Guide({ m }: { m: Model }) {
  const { t, lang } = useT();
  const [conn, setConn] = useState(m.conn[0]);
  const [host, setHost] = useState("");
  const [cmd, setCmd] = useState<string[]>([]);
  const [err, setErr] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    let live = true;
    const wait = setTimeout(() => printers.setup(m.id, conn, host.trim())
      .then((r) => { if (live) { setCmd(r.commands); setErr(""); setCopied(false); } })
      .catch((e) => { if (live) { setCmd([]); setErr(e.message); } }), 250);
    return () => { live = false; clearTimeout(wait); };
  }, [m, conn, host]);
  const link = "btn btn-ghost !py-2 text-center text-sm";
  return (
    <div className="space-y-3 border-t border-slate-200 pt-3 dark:border-slate-700">
      <p className="text-sm">{LEVEL[m.how]} {t(`prHow_${m.how}` as Key)}</p>
      {m.note[lang] && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">{m.note[lang]}</p>}
      <p className="text-sm">📷 {t(`prScan_${m.scan}` as Key)}</p>
      {m.how !== "hard" && (
        <>
          {m.conn.length > 1 && <Seg v={conn} set={setConn} opts={m.conn.map((c) => [c, t(`prConn_${c}` as Key)])} />}
          {conn !== "usb" && (
            <label className="block text-sm font-semibold">{t("prIp")}
              <input value={host} onChange={(e) => setHost(e.target.value)} placeholder="192.168.1.x" autoCapitalize="off" className={`${field} mt-1`} />
              <span className="text-xs font-normal text-slate-500">{t("prIpHint")}</span></label>
          )}
          <Err text={err} />
          {cmd.length > 0 && (
            <div className="space-y-2">
              <p className="text-sm font-semibold">{t("prRun")}</p>
              <pre className="overflow-x-auto rounded-xl bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">{cmd.join("\n")}</pre>
              <button className="btn btn-ghost w-full text-sm" onClick={async () => {
                try { await navigator.clipboard.writeText(cmd.join("\n")); setCopied(true); } catch { setErr(t("prCopyFail")); }
              }}>{copied ? `✅ ${t("prCopied")}` : `📋 ${t("prCopy")}`}</button>
              <p className="text-xs text-slate-500">{t("prAfter")}</p>
            </div>
          )}
        </>
      )}
      <div className="grid grid-cols-2 gap-2">
        <a className={link} target="_blank" rel="noreferrer" href={`https://www.google.com/search?q=${encodeURIComponent(`${m.brand} ${m.name.split(" /")[0]} specifications India`)}`}>🔎 {t("prSpecs")}</a>
        <a className={link} target="_blank" rel="noreferrer" href="https://openprinting.org/printers">🐧 {t("prList")}</a>
      </div>
    </div>
  );
}

export default function Printers({ onSaved }: { onSaved: () => void }) {
  const { t } = useT();
  const [queues, setQueues] = useState<Queue[] | null>(null);
  const [conf, setConf] = useState<{ bw: QueueConf; color: QueueConf } | null>(null);
  const [models, setModels] = useState<Model[]>([]);
  const [brand, setBrand] = useState("");
  const [open, setOpen] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const load = useCallback(() => printers.queues().then((r) => { setQueues(r.queues); setConf(r.config); setErr(""); }).catch((e) => setErr(e.message)), []);
  useEffect(() => { load(); printers.catalog().then(setModels).catch(() => {}); }, [load]);
  const change = (k: "bw" | "color") => (c: QueueConf) => { setMsg(""); setConf((p) => p && { ...p, [k]: c }); };
  const shown = models.filter((m) => (brand === "other" ? !TOP.includes(m.brand) : m.brand === brand));

  return (
    <>
      <section className="card space-y-3">
        <div className="flex items-center justify-between gap-2"><h2 className="font-bold">🖨️ {t("prTitle")}</h2>
          <button className="btn btn-ghost !py-2 text-sm" onClick={load}>↻ {t("prRefresh")}</button></div>
        <p className="text-sm text-slate-500">{t("prIntro")}</p>
        {queues?.length === 0 && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">{t("prNone")}</p>}
        {conf && queues && queues.length > 0 && (
          <>
            <Pick mode="bw" queues={queues} conf={conf.bw} set={change("bw")} />
            <Pick mode="color" queues={queues} conf={conf.color} set={change("color")} />
            <button className="btn btn-primary w-full" onClick={async () => {
              setErr(""); setMsg("");
              try { await printers.save(conf.bw, conf.color); setMsg(t("prSaved")); onSaved(); } catch (e) { setErr((e as Error).message); }
            }}>{t("prSave")}</button>
          </>
        )}
        {msg && <p className="text-sm text-emerald-600">✅ {msg}</p>}
        <Err text={err} />
      </section>

      <section className="card space-y-3">
        <h2 className="font-bold">➕ {t("prAdd")}</h2>
        <p className="text-sm text-slate-500">{t("prAddHint")}</p>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {[...TOP, "other"].map((b) => (
            <button key={b} aria-pressed={brand === b} onClick={() => { setBrand(b); setOpen(""); }}
              className={`btn !px-2 !py-2 text-sm ${brand === b ? "btn-primary" : "btn-ghost"}`}>{b === "other" ? t("prOther") : b}</button>
          ))}
        </div>
        {shown.map((m) => (
          <div key={m.id} className="space-y-2 rounded-xl bg-slate-100 p-3 dark:bg-slate-800/60">
            <button className="flex min-h-11 w-full items-center justify-between gap-2 text-left" aria-expanded={open === m.id} onClick={() => setOpen(open === m.id ? "" : m.id)}>
              <span className="min-w-0"><b className="block">{LEVEL[m.how]} {brand === "other" && `${m.brand} `}{m.name}</b>
                <span className="block text-xs text-slate-500">
                  {[t(`prKind_${m.kind}` as Key), t(m.color ? "color" : "bw"), m.duplex && t("prTagDuplex"), m.adf && "ADF", m.scan !== "none" && t("scan"), m.conn.map((c) => t(`prConn_${c}` as Key)).join("/")].filter(Boolean).join(" · ")}
                </span></span>
              <span aria-hidden>{open === m.id ? "▲" : "▼"}</span>
            </button>
            {open === m.id && <Guide m={m} />}
          </div>
        ))}
        <p className="text-xs text-slate-500">{t("prLegend")}</p>
      </section>
    </>
  );
}
