/** Optional "scan / print finished" sound. Off by default; the choice is remembered on this device. */
let ctx: AudioContext | null = null;
const KEY = "sound";

export const soundOn = () => localStorage.getItem(KEY) === "1";
export const setSoundOn = (on: boolean) => {
  localStorage.setItem(KEY, on ? "1" : "0");
  window.dispatchEvent(new Event("soundchange")); // keeps every toggle on screen in step
};

/** Must run inside a click: browsers only allow audio after a tap. */
export function unlockSound() {
  const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AC) return;
  ctx ??= new AC();
  void ctx.resume();
}

function tone(freq: number, at: number, len: number, vol = 0.25) {
  if (!ctx) return;
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.frequency.value = freq;
  g.gain.setValueAtTime(0, ctx.currentTime + at);
  g.gain.linearRampToValueAtTime(vol, ctx.currentTime + at + 0.02);
  g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + at + len);
  o.connect(g).connect(ctx.destination);
  o.start(ctx.currentTime + at);
  o.stop(ctx.currentTime + at + len + 0.05);
}

/** A rising two-note chime, or a low double beep for a problem; then the sentence, if the device can speak. */
export function announce(text: string, lang: string, ok = true) {
  if (!soundOn()) return;
  if (ok) { tone(660, 0, 0.25); tone(880, 0.18, 0.4); } else { tone(220, 0, 0.3); tone(220, 0.4, 0.3); }
  navigator.vibrate?.(ok ? 150 : [200, 100, 200]);
  if ("speechSynthesis" in window && text) {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === "hi" ? "hi-IN" : "en-IN";
    setTimeout(() => { speechSynthesis.cancel(); speechSynthesis.speak(u); }, ok ? 700 : 900);
  }
}
