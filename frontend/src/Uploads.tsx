/** Every uploaded document and what became of it. Kept until deleted by hand. */
import { useCallback, useEffect, useState } from "react";
import { Upload, uploads, UploadEntry } from "./api";
import { useT } from "./i18n";
import { Err } from "./ui";

export default function Uploads({ onPrint }: { onPrint: (u: Upload) => void }) {
  const { t } = useT();
  const [items, setItems] = useState<UploadEntry[] | null>(null);
  const [trash, setTrash] = useState(false);
  const [err, setErr] = useState("");
  const load = useCallback(() => uploads.list(trash).then((x) => { setItems(x); setErr(""); }).catch((e) => setErr(e.message)), [trash]);
  useEffect(() => { load(); const i = setInterval(load, 15000); return () => clearInterval(i); }, [load]);
  const act = (p: Promise<unknown>) => p.then(load).catch((e) => setErr(e.message));

  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-slate-500">{t("upHint")}</p>
        <button className={`btn shrink-0 ${trash ? "btn-primary" : "btn-ghost"}`} onClick={() => setTrash(!trash)}>🗑 {t("trash")}</button>
      </div>
      <Err text={err} />
      {items?.length === 0 && <div className="card text-center text-slate-500">{t("empty")}</div>}
      <div className="grid gap-3 md:grid-cols-2">
        {items?.map((x) => (
          <div key={x.id} className="card flex gap-3 !p-3">
            <a href={uploads.file(x.id)} target="_blank" rel="noreferrer" className="shrink-0">
              <img src={uploads.thumb(x.id)} alt="" loading="lazy" className="h-24 w-[4.5rem] rounded-lg bg-slate-100 object-cover object-top" />
            </a>
            <div className="min-w-0 flex-1 space-y-1">
              <div className="truncate font-bold">{x.name}</div>
              <div className="text-xs text-slate-500">{x.actor ? `🤖 ${x.actor}` : "🌐 Web"} · {x.at} · {x.pages} {t("pages")}</div>
              <div className={`text-xs font-semibold ${x.status === "printed" ? "text-emerald-600" : x.status === "failed" ? "text-red-600" : x.status === "sent" ? "text-slate-500" : "text-amber-600"}`}
                title={x.error ?? ""}>{t(`up_${x.status}` as never)}</div>
              <div className="flex flex-wrap gap-1.5 pt-1">
                <a className="btn btn-ghost !px-3 !py-1.5 text-sm" href={uploads.file(x.id)} target="_blank" rel="noreferrer">👁 {t("open")}</a>
                {trash ? (
                  <>
                    <button className="btn btn-primary !px-3 !py-1.5 text-sm" onClick={() => act(uploads.restore(x.id))}>↩ {t("restore")}</button>
                    <button className="btn btn-ghost !px-3 !py-1.5 text-sm text-red-600" onClick={() => { if (confirm(t("upForeverAsk"))) act(uploads.del(x.id, true)); }}>✕ {t("upForever")}</button>
                  </>
                ) : (
                  <>
                    <button className="btn btn-ghost !px-3 !py-1.5 text-sm" onClick={() => uploads.print(x.id).then(onPrint).catch((e) => setErr(e.message))}>🖨️ {t("print")}</button>
                    <button className="btn btn-ghost !px-3 !py-1.5 text-sm" title={t("remove")} onClick={() => act(uploads.del(x.id))}>🗑</button>
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
