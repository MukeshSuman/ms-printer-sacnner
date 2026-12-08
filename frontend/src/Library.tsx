import { useCallback, useEffect, useState } from "react";
import { lib, printScan, Scan, Upload } from "./api";
import { bytes } from "./ui";
import { useT } from "./i18n";

export default function Library({ version, onPrint }: { version: number; onPrint: (u: Upload) => void }) {
  const { t } = useT();
  const [items, setItems] = useState<Scan[]>([]);
  const [q, setQ] = useState("");
  const [trash, setTrash] = useState(false);
  const load = useCallback(() => lib.list(q, trash).then(setItems).catch(() => {}), [q, trash]);
  useEffect(() => { load(); }, [load, version]);

  return (
    <>
      <div className="flex gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={`🔍 ${t("search")}`} className="min-w-0 flex-1 rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800" />
        <button className={`btn ${trash ? "btn-primary" : "btn-ghost"}`} onClick={() => setTrash(!trash)}>🗑 {t("trash")}</button>
      </div>
      {items.length === 0 && <div className="card text-center text-slate-500">{t("empty")}</div>}
      <div className="grid gap-3 md:grid-cols-2">
      {items.map((s) => (
        <div key={s.id} className="card flex gap-3 !p-3">
          <img src={lib.thumb(s.id)} alt="" className="h-24 w-[4.5rem] shrink-0 rounded-lg bg-slate-100 object-cover object-top" loading="lazy" />
          <div className="min-w-0 flex-1 space-y-1">
            <div className="truncate font-bold">{s.title}</div>
            <div className="text-xs text-slate-500">{s.created_at} · {s.fmt.toUpperCase()} · {s.pages}p · {s.dpi}dpi · {bytes(s.size)}</div>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {!trash && <a className="btn btn-ghost !px-3 !py-1.5 text-sm" href={lib.file(s.id, true)} target="_blank" rel="noreferrer">👁 {t("open")}</a>}
              {!trash && <a className="btn btn-ghost !px-3 !py-1.5 text-sm" title={t("download")} href={lib.file(s.id)}>⬇️</a>}
              {!trash && s.fmt !== "zip" && <button className="btn btn-ghost !px-3 !py-1.5 text-sm" title={t("print")} onClick={() => printScan(s.id).then(onPrint)}>🖨️</button>}
              {!trash && <button className="btn btn-ghost !px-3 !py-1.5 text-sm" onClick={async () => { const n = prompt(t("rename"), s.title); if (n) { await lib.rename(s.id, n); load(); } }}>✏️</button>}
              {!trash && <button className="btn btn-ghost !px-3 !py-1.5 text-sm" onClick={async () => { await lib.del(s.id); load(); }}>🗑</button>}
              {trash && <button className="btn btn-primary !px-3 !py-1.5 text-sm" onClick={async () => { await lib.restore(s.id); load(); }}>↩ {t("restore")}</button>}
            </div>
          </div>
        </div>
      ))}
      </div>
    </>
  );
}
