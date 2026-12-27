import { useCallback, useEffect, useState } from "react";
import AiLog from "./AiLog";
import { api, auth, AuthState, Upload } from "./api";
import { useT } from "./i18n";
import Library from "./Library";
import Login from "./Login";
import Print from "./Print";
import Scan from "./Scan";
import Settings from "./Settings";
import { Err, Seg } from "./ui";
import Uploads from "./Uploads";
import { onOpenWith, takeShared } from "./shared";

type Tab = "print" | "scan" | "library" | "ai" | "settings";
const ICON: Record<Tab, string> = { print: "🖨️", scan: "📷", library: "🗂️", ai: "🤖", settings: "⚙️" };

export default function App() {
  const { t, lang, setLang } = useT();
  const [tab, setTab] = useState<Tab>(() => (location.hash.slice(1) in ICON ? (location.hash.slice(1) as Tab) : "print"));
  const [printersVer, setPrintersVer] = useState(0);
  const [ver, setVer] = useState(0);
  const [shelf, setShelf] = useState("scans");
  const [incoming, setIncoming] = useState<Upload | null>(null);
  const [state, setState] = useState<AuthState | null>(null);
  const [health, setHealth] = useState<{ ok: boolean; escl: string } | null>(null);

  const loadAuth = useCallback(() => auth.state().then(setState).catch(() => setTimeout(loadAuth, 3000)), []);
  useEffect(() => {
    loadAuth();
    window.addEventListener("printhub:login", loadAuth);
    return () => window.removeEventListener("printhub:login", loadAuth);
  }, [loadAuth]);
  useEffect(() => {
    const f = () => api.health().then(setHealth).catch(() => setHealth({ ok: false, escl: "unreachable" }));
    f(); const i = setInterval(f, 15000); return () => clearInterval(i);
  }, []);
  useEffect(() => { history.replaceState(null, "", `#${tab}`); window.scrollTo(0, 0); }, [tab]);

  const toPrint = (u: Upload) => { setIncoming(u); setTab("print"); };
  const locked = state?.enabled && !state.authed;

  // a file from the phone's share sheet / "Open with": upload it (after login) and show the preview
  const [opened, setOpened] = useState<File | null>(null);
  const [openErr, setOpenErr] = useState("");
  useEffect(() => { onOpenWith(setOpened); takeShared().then((f) => f && setOpened(f)); }, []);
  useEffect(() => {
    if (!opened || !state || locked) return;
    setOpened(null); setOpenErr("");
    api.upload(opened).then(toPrint).catch((e) => setOpenErr(e.message));
  }, [opened, state, locked]); // eslint-disable-line
  const status = health?.ok ? t("ok") : health?.escl === "unreachable" ? `${t("scanner")} ✕` : "…";

  return (
    <div className="mx-auto flex min-h-dvh max-w-xl flex-col md:max-w-5xl">
      <header className="flex items-center justify-between px-4 pt-[max(env(safe-area-inset-top),1rem)] pb-3">
        <h1 className="text-xl font-extrabold">Print<span className="text-indigo-500">Hub</span></h1>
        <div className="flex items-center gap-3 text-xs">
          <span className="flex items-center gap-1">
            <i className={`h-2.5 w-2.5 rounded-full ${health?.ok ? "bg-emerald-500" : "bg-amber-500"}`} />{status}
          </span>
          <button className="min-h-10 min-w-10 rounded-lg bg-slate-200 px-3 font-semibold dark:bg-slate-800"
            onClick={() => setLang(lang === "en" ? "hi" : "en")}>{lang === "en" ? "हिं" : "EN"}</button>
        </div>
      </header>
      <main className="flex-1 space-y-4 px-4 pb-28">
        {!state ? <div className="card text-center">…</div> : locked ? <Login setup={state.needs_setup} onDone={loadAuth} /> : (
          <>
            <div hidden={tab !== "print"} className="space-y-4"><Err text={openErr} /><Print incoming={incoming} version={printersVer} /></div>
            <div hidden={tab !== "scan"}><Scan onSaved={() => setVer((v) => v + 1)} onPrint={toPrint} /></div>
            {tab === "library" && (
              <div className="space-y-4">
                <Seg v={shelf} set={setShelf} opts={[["scans", t("shelfScans")], ["uploads", t("shelfUploads")]]} />
                {shelf === "scans" ? <Library version={ver} onPrint={toPrint} /> : <Uploads onPrint={toPrint} />}
              </div>
            )}
            {tab === "ai" && <div className="space-y-3"><AiLog /></div>}
            {tab === "settings" && <Settings state={state} onPrinters={() => setPrintersVer((v) => v + 1)} />}
          </>
        )}
      </main>
      {state && !locked && (
        <nav className="fixed inset-x-0 bottom-0 border-t border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
          <div className="mx-auto grid max-w-xl grid-cols-5 md:max-w-5xl pb-[env(safe-area-inset-bottom)]">
            {(Object.keys(ICON) as Tab[]).map((k) => (
              <button key={k} onClick={() => setTab(k)} aria-current={tab === k}
                className={`flex flex-col items-center gap-0.5 py-2.5 text-xs font-semibold ${tab === k ? "text-indigo-500" : "text-slate-500"}`}>
                <span className="text-xl">{ICON[k]}</span>{t(k)}
              </button>
            ))}
          </div>
        </nav>
      )}
    </div>
  );
}
