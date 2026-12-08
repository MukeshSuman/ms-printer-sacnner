import { useState } from "react";
import { auth } from "./api";
import { useT } from "./i18n";
import { Err } from "./ui";

export default function Login({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const { t } = useT();
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  return (
    <form className="card mx-auto mt-16 w-full max-w-sm space-y-3" onSubmit={async (e) => {
      e.preventDefault(); setErr("");
      try { await (setup ? auth.setup(pw) : auth.login(pw)); onDone(); } catch (x) { setErr((x as Error).message); }
    }}>
      <h2 className="text-center text-lg font-bold">🔒 {setup ? t("setup") : t("login")}</h2>
      {setup && <p className="text-center text-sm text-slate-500">{t("setupHint")}</p>}
      <input type="password" autoFocus required minLength={setup ? 6 : 1} autoComplete={setup ? "new-password" : "current-password"}
        value={pw} onChange={(e) => setPw(e.target.value)} placeholder={t("password")} className="w-full rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800" />
      <Err text={err} />
      <button className="btn btn-primary w-full">{setup ? t("setup") : t("login")}</button>
    </form>
  );
}
