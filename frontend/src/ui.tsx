import { ReactNode } from "react";

export function Seg<T extends string | number>({ v, set, opts }: { v: T; set: (x: T) => void; opts: [T, ReactNode][] }) {
  return (
    <div className="grid auto-cols-fr grid-flow-col gap-1 rounded-xl bg-slate-200 p-1 dark:bg-slate-800">
      {opts.map(([k, l]) => (
        <button type="button" key={k} onClick={() => set(k)} aria-pressed={v === k}
          className={`rounded-lg px-2 py-2 text-sm font-semibold ${v === k ? "bg-white shadow dark:bg-slate-600" : "text-slate-500 dark:text-slate-400"}`}>{l}</button>
      ))}
    </div>
  );
}
export const Err = ({ text }: { text: string }) => (text ? <div role="alert" className="card !bg-red-50 text-red-700 dark:!bg-red-950 dark:text-red-300">⚠️ {text}</div> : null);
export const bytes = (n: number) => (n > 1073741824 ? `${(n / 1073741824).toFixed(1)} GB` : n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.round(n / 1024)} KB`);
