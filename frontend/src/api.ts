/** fetch + CSRF header; tells the app to show the login screen on 401. */
async function call(url: string, init: RequestInit = {}) {
  const r = await fetch(url, { ...init, headers: { ...init.headers, "X-PrintHub": "1" } });
  if (r.status === 401 && !url.startsWith("/api/auth/")) window.dispatchEvent(new Event("printhub:login"));
  return r;
}

export interface Upload { id: string; name: string; kind: string; pages: number }
export interface Msg { level: "warn" | "error"; text: string; code?: string }
export interface Progress { total: number; page: number; page_percent: number; percent: number; eta: number; late: boolean }
export interface PrinterState { state: string; reasons: string[]; messages: Msg[]; ink: Record<string, number>; queue?: string }
export interface Job { id: number; cups_job: string; title: string; color: number; copies: number; pages: string;
  state: string; created_at: string; upload_id: string; reprintable: boolean }

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error((await r.json().catch(() => ({ detail: r.statusText }))).detail || r.statusText);
  return r.json();
}
export const api = {
  upload: (f: File) => { const fd = new FormData(); fd.append("file", f); return call("/api/print/upload", { method: "POST", body: fd }).then(j<Upload>); },
  submit: (id: string, o: { color: boolean; copies: number; pages: string; orientation: string; fit: boolean; dark: number; reverse: boolean; sides: string; media: string }) => {
    const fd = new FormData();
    Object.entries(o).forEach(([k, v]) => fd.append(k, String(v)));
    return call(`/api/print/${id}/submit`, { method: "POST", body: fd }).then(j<{ job: string; sheets: number }>);
  },
  printer: (color: boolean) => call(`/api/print/printer?color=${color}`).then(j<PrinterState>),
  jobs: () => call("/api/print/jobs").then(j<Job[]>),
  job: (id: string) => call(`/api/print/job/${id}`).then(j<{ state: string; printer: PrinterState; progress: Progress }>),
  cancel: (id: string) => call(`/api/print/job/${id}`, { method: "DELETE" }).then(j<{ canceled: boolean }>),
  health: () => call("/healthz").then(j<{ ok: boolean; escl: string; queues: Record<string, boolean> }>),
  pageUrl: (id: string, n: number, gray: boolean, dark = 0) => `/api/print/${id}/page/${n}?gray=${gray}&dark=${gray ? dark : 0}`,
};

export interface Caps { max_width_mm: number; max_height_mm: number; color_modes: string[]; resolutions: number[]; formats: string[]; make: string }
export interface Sess { pages: string[]; dpi: number; mode: string }
export interface Scan { id: number; title: string; path: string; fmt: string; pages: number; dpi: number; mode: string; size: number; created_at: string; deleted_at: string | null }
const form = (o: Record<string, unknown>) => { const fd = new URLSearchParams(); Object.entries(o).forEach(([k, v]) => fd.append(k, String(v))); return fd; };
const post = (u: string, o: Record<string, unknown> = {}) => call(u, { method: "POST", body: form(o) });
export const scan = {
  caps: (refresh = false) => call(`/api/scan/capabilities?refresh=${refresh}`).then(j<Caps>),
  status: () => call("/api/scan/status").then(j<{ scanner: string; busy: boolean; current: string | null }>),
  preview: async (mode: string) => { const r = await post("/api/scan/preview", { mode }); if (!r.ok) await j(r); return URL.createObjectURL(await r.blob()); },
  newSession: () => post("/api/scan/session").then(j<{ id: string }>),
  page: (sid: string, o: Record<string, unknown>) => post(`/api/scan/session/${sid}/page`, o).then(j<Sess>),
  rotate: (sid: string, i: number, deg: 90 | 270) => post(`/api/scan/session/${sid}/page/${i}/rotate`, { deg }).then(j<Sess>),
  remove: (sid: string, i: number) => call(`/api/scan/session/${sid}/page/${i}`, { method: "DELETE" }).then(j<Sess>),
  reorder: (sid: string, order: number[]) => post(`/api/scan/session/${sid}/reorder`, { order: order.join(",") }).then(j<Sess>),
  discard: (sid: string) => call(`/api/scan/session/${sid}`, { method: "DELETE" }),
  finish: (sid: string, o: Record<string, unknown>) => post(`/api/scan/session/${sid}/finish`, o).then(j<Scan>),
  thumb: (sid: string, name: string, i: number) => `/api/scan/session/${sid}/page/${i}?thumb=true&v=${name}`,
  full: (sid: string, name: string, i: number) => `/api/scan/session/${sid}/page/${i}?v=${name}`,
};
export const lib = {
  list: (q = "", trash = false) => call(`/api/library?q=${encodeURIComponent(q)}&trash=${trash}`).then(j<Scan[]>),
  rename: (id: number, title: string) => post(`/api/library/${id}/rename`, { title }).then(j<{ ok: boolean }>),
  del: (id: number) => call(`/api/library/${id}`, { method: "DELETE" }).then(j<{ ok: boolean }>),
  restore: (id: number) => post(`/api/library/${id}/restore`).then(j<{ ok: boolean }>),
  thumb: (id: number) => `/api/library/${id}/thumb`,
  file: (id: number, inline = false) => `/api/library/${id}/file?inline=${inline}`,
};

export interface AuthState { enabled: boolean; authed: boolean; needs_setup: boolean }
export interface Info { scans: number; scans_bytes: number; trash: number; disk_free: number; disk_total: number; upload_retention_hours: number; session_days: number; max_upload_mb: number; password_from_env: boolean }
export const auth = {
  state: () => call("/api/auth/state").then(j<AuthState>),
  setup: (password: string) => post("/api/auth/setup", { password }).then(j<{ ok: boolean }>),
  login: (password: string) => post("/api/auth/login", { password }).then(j<{ ok: boolean }>),
  logout: (everywhere = false) => post("/api/auth/logout", { everywhere }).then(j<{ ok: boolean }>),
  change: (current: string, next: string) => post("/api/auth/password", { current, new: next }).then(j<{ ok: boolean }>),
  info: () => call("/api/info").then(j<Info>),
};
export const session = (sid: string) => call(`/api/scan/session/${sid}`).then(j<Sess>);
export const printScan = (id: number) => post(`/api/library/${id}/print`).then(j<Upload>);
export const uploadMeta = (id: string) => call(`/api/print/${id}`).then(j<Upload>);

export interface DuplexJob { id: number; title: string; sheets: number; back_pages: string; front_job: string; front_state: string }
export const duplex = {
  start: (uid: string, o: { color: boolean; pages: string; flip: string; dark: number }) => post(`/api/print/${uid}/duplex`, o).then(j<{ id: number; job: string; sheets: number }>),
  pending: () => call("/api/print/duplex").then(j<DuplexJob[]>),
  back: (id: number) => post(`/api/print/duplex/${id}/back`).then(j<{ job: string }>),
  dismiss: (id: number) => call(`/api/print/duplex/${id}`, { method: "DELETE" }).then(j<{ ok: boolean }>),
};

export interface AccessToken { id: number; name: string; scopes: string; created_at: string; last_used: string | null }
export const tokens = {
  list: () => call("/api/tokens").then(j<AccessToken[]>),
  create: (name: string, scopes: string) => post("/api/tokens", { name, scopes }).then(j<{ token: string }>),
  revoke: (id: number) => call(`/api/tokens/${id}`, { method: "DELETE" }).then(j<{ ok: boolean }>),
};

export interface AiEntry { id: number; at: string; actor: string; client: string; action: "print" | "scan"; title: string;
  detail: { color: boolean; copies?: number; pages?: string; sheets?: number; dpi?: number; format?: string };
  job: string | null; state: string | null; error: string | null; has_file: boolean }
export const ai = {
  list: (trash = false) => call(`/api/ai?trash=${trash}`).then(j<AiEntry[]>),
  del: (id: number) => call(`/api/ai/${id}`, { method: "DELETE" }).then(j<{ ok: boolean }>),
  restore: (id: number) => post(`/api/ai/${id}/restore`).then(j<{ ok: boolean }>),
  thumb: (id: number) => `/api/ai/${id}/thumb`,
  file: (id: number) => `/api/ai/${id}/file`,
};

export interface UploadEntry { id: string; at: string; name: string; pages: number; actor: string; error: string | null;
  status: "uploaded" | "failed" | "printing" | "printed" | "cancelled" | "back_pending" | "sent" }
export const uploads = {
  list: (trash = false) => call(`/api/uploads?trash=${trash}`).then(j<UploadEntry[]>),
  print: (id: string) => post(`/api/uploads/${id}/print`).then(j<Upload>),
  del: (id: string, forever = false) => call(`/api/uploads/${id}?forever=${forever}`, { method: "DELETE" }).then(j<{ ok: boolean }>),
  restore: (id: string) => post(`/api/uploads/${id}/restore`).then(j<{ ok: boolean }>),
  thumb: (id: string) => `/api/uploads/${id}/thumb`,
  file: (id: string) => `/api/uploads/${id}/file`,
};

export interface QueueConf { queue: string; face_up: boolean; auto_duplex: boolean }
export interface Queue { name: string; model: string; state: string; color: boolean; duplex: boolean; media: string[]; known: string | null; face_up: boolean; duplex_hint: boolean }
export interface Model { id: string; brand: string; name: string; kind: "ink" | "laser" | "copier"; color: boolean; a3: boolean; duplex: boolean; adf: boolean;
  conn: string[]; how: "ipp" | "debian" | "maker" | "hard"; scan: string; note: { en: string; hi: string } }
export type InUse = QueueConf & { media: string[] };
export const printers = {
  catalog: () => call("/api/printers/catalog").then(j<Model[]>),
  queues: () => call("/api/printers/queues").then(j<{ queues: Queue[]; config: { bw: QueueConf; color: QueueConf } }>),
  current: () => call("/api/printers/current").then(j<{ bw: InUse; color: InUse | null }>),
  setup: (id: string, conn: string, host: string) => call(`/api/printers/setup/${id}?${new URLSearchParams({ conn, host })}`).then(j<{ commands: string[] }>),
  save: (bw: QueueConf, color: QueueConf) => post("/api/printers/config", { bw: bw.queue, color: color.queue, bw_face_up: bw.face_up,
    color_face_up: color.face_up, bw_duplex: bw.auto_duplex, color_duplex: color.auto_duplex }).then(j<unknown>),
};
