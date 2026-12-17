/** What AI assistants printed and scanned, kept until someone removes it by hand. */
import { useCallback, useEffect, useState } from "react";
import { ai, AiEntry } from "./api";
import { useT } from "./i18n";
import { Err } from "./ui";

export default function AiLog() {
  const { t } = useT();
  const [items, setItems] = useState<AiEntry[] | null>(null);
  const [trash, setTrash] = useState(false);
  const [err, setErr] = useState("");
  const load = useCallback(() => ai.list(trash).then((x) => { setItems(x); setErr(""); }).catch((e) => setErr(e.message)), [trash]);
  useEffect(() => { load(); const i = setInterval(load, 15000); return () => clearInterval(i); }, [load]);

  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-bold">🤖 {t("aiLogTitle")}</h2>
        <button className={`btn ${trash ? "btn-primary" : "btn-ghost"}`} onClick={() => setTrash(!trash)}>🗑 {t("trash")}</button>
      </div>
      <p className="text-sm text-slate-500">{t("aiLogHint")}</p>
      <Err text={err} />
      {items?.length === 0 && <div className="card text-center text-slate-500">{t("empty")}</div>}
      <div className="grid gap-3 md:grid-cols-2">
        {items?.map((x) => (
          <div key={x.id} className="card flex gap-3 !p-3">
            {x.has_file
              ? <a href={ai.file(x.id)} target="_blank" rel="noreferrer" className="shrink-0"><img src={ai.thumb(x.id)} alt="" loading="lazy" className="h-24 w-[4.5rem] rounded-lg bg-slate-100 object-cover object-top" /></a>
              : <div className="flex h-24 w-[4.5rem] shrink-0 items-center justify-center rounded-lg bg-slate-100 text-2xl dark:bg-slate-800">{x.action === "print" ? "🖨️" : "📷"}</div>}
            <div className="min-w-0 flex-1 space-y-1">
              <div className="truncate font-bold">{x.action === "print" ? "🖨️" : "📷"} {x.title}</div>
              <div className="text-xs font-semibold text-indigo-500" title={x.client}>{x.actor} · {x.at}</div>
              <div className="text-xs text-slate-500">
                {x.detail.color ? t("color") : t("bw")}
                {x.action === "print"
                  ? ` · ×${x.detail.copies} · ${t("pages")}: ${x.detail.pages}${x.detail.sheets ? ` · ${x.detail.sheets} ${t("aiSheets")}` : ""}`
                  : ` · ${x.detail.dpi}dpi · ${x.detail.format?.toUpperCase()}`}
              </div>
              {x.error ? <div className="text-xs text-red-600">⚠️ {x.error}</div>
                : x.state && <div className="text-xs text-slate-500">{x.job} · {t(x.state as never)}</div>}
              <div className="flex gap-1.5 pt-1">
                {x.has_file && <a className="btn btn-ghost !px-3 !py-1.5 text-sm" href={ai.file(x.id)} target="_blank" rel="noreferrer">👁 {t("open")}</a>}
                {trash
                  ? <button className="btn btn-primary !px-3 !py-1.5 text-sm" onClick={() => ai.restore(x.id).then(load)}>↩ {t("restore")}</button>
                  : <button className="btn btn-ghost !px-3 !py-1.5 text-sm" title={t("remove")} onClick={() => ai.del(x.id).then(load)}>🗑</button>}
              </div>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
