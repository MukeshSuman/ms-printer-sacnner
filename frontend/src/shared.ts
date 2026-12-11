/** Files handed to the installed app by the operating system: share sheet or "Open with". */
export async function takeShared(): Promise<File | null> {
  if (!("caches" in window)) return null;
  const cache = await caches.open("printhub-share");
  const r = await cache.match("/__shared");
  if (!r) return null;
  const blob = await r.blob();
  if (!(await cache.delete("/__shared"))) return null; // someone else already took it
  return new File([blob], decodeURIComponent(r.headers.get("X-Name") ?? "shared"), { type: blob.type });
}

type Launch = { files: { getFile(): Promise<File> }[] };
export function onOpenWith(use: (f: File) => void) {
  const q = (window as unknown as { launchQueue?: { setConsumer(f: (p: Launch) => void): void } }).launchQueue;
  q?.setConsumer((p) => { p.files?.[0]?.getFile().then(use); });
}
