/** One mute/unmute button shared by Scan and Print. The choice lives only in this device's localStorage. */
import { useEffect, useState } from "react";
import { announce, setSoundOn, soundOn, unlockSound } from "./sound";
import { useT } from "./i18n";

export default function SoundToggle() {
  const { t, lang } = useT();
  const [on, setOn] = useState(soundOn);
  useEffect(() => {
    const sync = () => setOn(soundOn());
    window.addEventListener("soundchange", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("soundchange", sync); window.removeEventListener("storage", sync); };
  }, []);
  return (
    <button className={`btn w-full text-sm ${on ? "btn-primary" : "btn-ghost"}`} aria-pressed={on} onClick={() => {
      const next = !on; setSoundOn(next);
      if (next) { unlockSound(); announce(t("soundTest"), lang); }  // the tap itself lets the browser play sound
    }}>{on ? `🔊 ${t("soundOn")}` : `🔇 ${t("soundOff")}`}</button>
  );
}
