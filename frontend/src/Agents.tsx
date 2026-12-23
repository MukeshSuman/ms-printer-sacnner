import { useEffect, useState } from "react";
import { AccessToken, tokens } from "./api";
import { useT } from "./i18n";
import { Err } from "./ui";

/** The text a person pastes into their AI assistant. English on purpose: it is read by the AI. */
const instructions = (url: string, token: string) => `You can print and scan on my home printer through PrintHub.
Server: ${url}
Token (secret, do not repeat it or store it in files): ${token}

If you can add MCP servers (Claude Code):
claude mcp add --transport http printhub ${url}/mcp --header "Authorization: Bearer ${token}"

Otherwise use curl, always with -H "Authorization: Bearer ${token}":
- Help:    curl ${url}/agent
- Status:  curl ${url}/agent/status
- Preview: curl -F file=@doc.pdf -F dry_run=true ${url}/agent/print
- Print:   curl -F upload_id=ID -F color=false -F copies=1 ${url}/agent/print
- Scan:    curl -F color=false -F format=pdf ${url}/agent/scan   (then download the "download" path)

Printing uses real paper: tell me the sheet count and ask before printing. Scan only when I say the page is on the glass.`;

export default function Agents() {
  const { t } = useT();
  const [list, setList] = useState<AccessToken[]>([]);
  const [name, setName] = useState("Claude");
  const [print, setPrint] = useState(true);
  const [scan, setScan] = useState(true);
  const [made, setMade] = useState("");
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState("");
  const load = () => tokens.list().then(setList).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  const run = async (f: () => Promise<unknown>) => { setErr(""); try { await f(); await load(); } catch (x) { setErr((x as Error).message); } };
  const text = made && instructions(location.origin, made);
  // navigator.clipboard needs https; on plain-http LAN the textarea is selected instead
  const copy = () => navigator.clipboard?.writeText(text).then(() => setCopied(true));

  return (
    <section className="card space-y-3 md:col-span-2">
      <h2 className="font-bold">🤖 {t("aiAccess")}</h2>
      <p className="text-sm text-slate-500">{t("aiHint")}</p>
      <form className="flex flex-wrap items-center gap-3" onSubmit={(e) => { e.preventDefault(); setCopied(false);
        run(async () => setMade((await tokens.create(name, [print && "print", scan && "scan"].filter(Boolean).join(","))).token)); }}>
        <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={40} aria-label={t("tokenName")} placeholder={t("tokenName")}
          className="min-w-0 flex-1 rounded-xl bg-slate-200 px-3 py-3 dark:bg-slate-800" />
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" className="h-5 w-5" checked={print} onChange={(e) => setPrint(e.target.checked)} />{t("allowPrint")}</label>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" className="h-5 w-5" checked={scan} onChange={(e) => setScan(e.target.checked)} />{t("allowScan")}</label>
        <button className="btn btn-primary" disabled={!print && !scan}>{t("createToken")}</button>
      </form>
      {made && (
        <div className="space-y-2">
          <p className="text-sm font-semibold text-amber-600">{t("tokenOnce")}</p>
          <textarea readOnly rows={12} value={text} onFocus={(e) => e.target.select()}
            className="w-full rounded-xl bg-slate-100 p-3 font-mono text-xs dark:bg-slate-800" />
          <div className="grid grid-cols-2 gap-2">
            <button className="btn btn-primary" onClick={copy}>{copied ? `✅ ${t("copied")}` : t("copyText")}</button>
            <button className="btn btn-ghost" onClick={() => setMade("")}>{t("hide")}</button>
          </div>
        </div>
      )}
      {list.map((k) => (
        <div key={k.id} className="flex items-center justify-between gap-3 text-sm">
          <div className="min-w-0"><b>{k.name}</b> <span className="text-slate-500">{k.scopes} · {t("lastUsed")}: {k.last_used ?? "—"}</span></div>
          <button className="btn btn-ghost text-sm" onClick={() => { if (confirm(`${t("revoke")}: ${k.name}?`)) run(() => tokens.revoke(k.id)); }}>{t("revoke")}</button>
        </div>
      ))}
      <Err text={err} />
    </section>
  );
}
