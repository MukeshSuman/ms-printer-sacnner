import { useEffect, useState } from "react";
import Agents from "./Agents";
import { auth, AuthState, Info } from "./api";
import Printers from "./Printers";
import { useT } from "./i18n";
import { bytes, Err, Seg } from "./ui";

const field = "w-full rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800";

export default function Settings({ state, onPrinters }: { state: AuthState; onPrinters: () => void }) {
  const { t, lang, setLang } = useT();
  const [info, setInfo] = useState<Info | null>(null);
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => { auth.info().then(setInfo).catch((e) => setErr(e.message)); }, []);
  const out = async (all: boolean) => { await auth.logout(all); location.reload(); };
  const Row = ({ k, v }: { k: string; v: string | number }) => (<div className="flex justify-between gap-3"><span className="text-slate-500">{k}</span><b>{v}</b></div>);

  return (
    <div className="space-y-4 md:grid md:grid-cols-2 md:items-start md:gap-4 md:space-y-0">
      <section className="card space-y-3">
        <h2 className="font-bold">{t("language")}</h2>
        <Seg v={lang} set={setLang} opts={[["en", "English"], ["hi", "हिंदी"]]} />
        <h2 className="pt-2 font-bold">📱 {t("install")}</h2>
        <p className="text-sm text-slate-500">{t("installHint")}</p>
        <p className="break-all rounded-xl bg-slate-100 p-2 text-sm dark:bg-slate-800">{location.origin}</p>
      </section>
      {info && (
        <section className="card space-y-2 text-sm">
          <h2 className="text-base font-bold">{t("storage")}</h2>
          <Row k={t("savedScans")} v={`${info.scans} · ${bytes(info.scans_bytes)}`} />
          <Row k={t("inTrash")} v={info.trash} />
          <Row k={t("diskFree")} v={`${bytes(info.disk_free)} / ${bytes(info.disk_total)}`} />
          <h2 className="pt-3 text-base font-bold">{t("keep")}</h2>
          <p className="text-slate-500">{t("keepScans")}</p>
          <Row k={t("keepUploads")} v={info.upload_retention_hours} />
          {state.enabled && <Row k={t("keepLogin")} v={info.session_days} />}
        </section>
      )}
      <section className="card space-y-3">
        <h2 className="font-bold">🔒 {t("password")}</h2>
        {!state.enabled && <p className="text-sm text-slate-500">{t("passwordOff")}</p>}
        {state.enabled && !info?.password_from_env && (
          <form className="space-y-2" onSubmit={async (e) => { e.preventDefault(); setErr(""); setMsg("");
            try { await auth.change(cur, next); setCur(""); setNext(""); setMsg(t("changed")); } catch (x) { setErr((x as Error).message); } }}>
            <input type="password" autoComplete="current-password" required value={cur} onChange={(e) => setCur(e.target.value)} placeholder={t("currentPassword")} className={field} />
            <input type="password" autoComplete="new-password" required minLength={6} value={next} onChange={(e) => setNext(e.target.value)} placeholder={t("newPassword")} className={field} />
            <button className="btn btn-primary w-full">{t("changePassword")}</button>
          </form>
        )}
        {msg && <p className="text-emerald-600">✅ {msg}</p>}
        <Err text={err} />
        {state.enabled && <div className="grid grid-cols-2 gap-2">
          <button className="btn btn-ghost" onClick={() => out(false)}>{t("logout")}</button>
          <button className="btn btn-ghost text-sm" onClick={() => out(true)}>{t("logoutAll")}</button>
        </div>}
      </section>
      <Printers onSaved={onPrinters} />
      <Agents />
    </div>
  );
}
