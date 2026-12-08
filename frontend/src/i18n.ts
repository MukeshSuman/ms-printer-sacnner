import { useSyncExternalStore } from "react";

const dict = {
  en: {
    print: "Print", scan: "Scan", library: "Library", chooseFile: "Choose PDF / photo",
    drop: "Tap to choose a file (PDF, JPG, PNG)", bw: "Black & White", color: "Colour",
    copies: "Copies", pages: "Pages", pagesHint: "e.g. 1-3,5 (blank = all)",
    orientation: "Orientation", auto: "Auto", portrait: "Portrait", landscape: "Landscape",
    fit: "Fit to page", printNow: "Print", printing: "Sending…", cancel: "Cancel job",
    history: "Recent prints", reprint: "Print again", preview: "Preview",
    pagesTotal: "pages", sheets: "sheets", soon: "Coming in the next step",
    pending: "Waiting", processing: "Printing…", completed: "Done ✓", canceled: "Canceled",
    aborted: "Failed", unknown: "…", printer: "Printer", scanner: "Scanner", ok: "Ready",
    confirmColor: "Colour print uses more ink", newFile: "Different file",
    pDoc: "Document", pColor: "Colour doc", pPhoto: "Photo", pSmall: "Small file", retry: "Retry",
    saveAndPrint: "Save & print (copy)", settings: "Settings", password: "Password", newPassword: "New password",
    currentPassword: "Current password", login: "Log in", setup: "Create a password", setupHint: "At least 6 characters. This protects printing and your scans.",
    logout: "Log out", logoutAll: "Log out all devices", changePassword: "Change password", changed: "Password changed",
    storage: "Storage", savedScans: "Saved scans", inTrash: "In trash", diskFree: "Disk free", keep: "Data keeping",
    keepScans: "Scans are kept until you delete them (then they stay in Trash).", keepUploads: "Print uploads are removed after (hours)",
    keepLogin: "Login stays valid for (days)", language: "Language", install: "Add to phone",
    installHint: "Open this page on your phone and choose “Add to Home Screen” in the browser menu.", passwordOff: "Password login is off (APP_AUTH_MODE=none).",
    scanOpts: "Scan settings", dpi: "Quality (DPI)", mode: "Colour mode", gray: "Grayscale", rgb: "Colour",
    area: "Area", full: "Full glass", a4: "A4", crop: "Crop", previewScan: "Quick preview", scanPage: "Scan page",
    scanNext: "Scan next page", scanning: "Scanning… (up to 30 s)", pagesScanned: "Scanned pages",
    finish: "Finish & save", format: "Format", title: "Title", titleHint: "Optional name", size: "File size",
    original: "Original", balanced: "Balanced", small: "Small", rotate: "Rotate", remove: "Remove",
    busy: "Scanner busy", putPage: "Place the page face-down on the glass, then tap Scan.",
    cropHint: "Drag on the preview to select the area", saved: "Saved to Library", download: "Download",
    rename: "Rename", delete: "Delete", restore: "Restore", trash: "Trash", search: "Search…",
    empty: "Nothing here yet", discard: "Start over", open: "Open", cropSet: "Crop set", clearCrop: "Clear crop",
  },
  hi: {
    print: "प्रिंट", scan: "स्कैन", library: "लाइब्रेरी", chooseFile: "PDF / फ़ोटो चुनें",
    drop: "फ़ाइल चुनने के लिए टैप करें (PDF, JPG, PNG)", bw: "ब्लैक एंड व्हाइट", color: "रंगीन",
    copies: "कॉपी", pages: "पेज", pagesHint: "जैसे 1-3,5 (खाली = सभी)",
    orientation: "दिशा", auto: "ऑटो", portrait: "खड़ा", landscape: "आड़ा",
    fit: "पेज में फ़िट करें", printNow: "प्रिंट करें", printing: "भेज रहे हैं…", cancel: "जॉब रद्द करें",
    history: "हाल के प्रिंट", reprint: "दोबारा प्रिंट", preview: "प्रीव्यू",
    pagesTotal: "पेज", sheets: "शीट", soon: "अगले चरण में आएगा",
    pending: "इंतज़ार", processing: "प्रिंट हो रहा है…", completed: "हो गया ✓", canceled: "रद्द",
    aborted: "फ़ेल", unknown: "…", printer: "प्रिंटर", scanner: "स्कैनर", ok: "तैयार",
    confirmColor: "रंगीन प्रिंट में ज़्यादा इंक लगती है", newFile: "दूसरी फ़ाइल",
    pDoc: "दस्तावेज़", pColor: "रंगीन पेज", pPhoto: "फ़ोटो", pSmall: "छोटी फ़ाइल", retry: "फिर कोशिश",
    saveAndPrint: "सेव करके प्रिंट (कॉपी)", settings: "सेटिंग", password: "पासवर्ड", newPassword: "नया पासवर्ड",
    currentPassword: "मौजूदा पासवर्ड", login: "लॉग इन", setup: "पासवर्ड बनाएँ", setupHint: "कम से कम 6 अक्षर। इससे प्रिंट और आपके स्कैन सुरक्षित रहते हैं।",
    logout: "लॉग आउट", logoutAll: "सभी डिवाइस से लॉग आउट", changePassword: "पासवर्ड बदलें", changed: "पासवर्ड बदल गया",
    storage: "स्टोरेज", savedScans: "सेव स्कैन", inTrash: "कचरे में", diskFree: "खाली जगह", keep: "डेटा कब तक रहेगा",
    keepScans: "स्कैन तब तक रहते हैं जब तक आप न हटाएँ (हटाने पर कचरे में रहते हैं)।", keepUploads: "प्रिंट के लिए डाली फ़ाइलें हटती हैं (घंटे बाद)",
    keepLogin: "लॉगिन चलता है (दिन)", language: "भाषा", install: "फ़ोन में जोड़ें",
    installHint: "फ़ोन में यह पेज खोलें और ब्राउज़र मेनू से “होम स्क्रीन में जोड़ें” चुनें।", passwordOff: "पासवर्ड लॉगिन बंद है (APP_AUTH_MODE=none)।",
    scanOpts: "स्कैन सेटिंग", dpi: "क्वालिटी (DPI)", mode: "रंग मोड", gray: "ग्रे", rgb: "रंगीन",
    area: "क्षेत्र", full: "पूरा काँच", a4: "A4", crop: "क्रॉप", previewScan: "झटपट प्रीव्यू", scanPage: "पेज स्कैन करें",
    scanNext: "अगला पेज स्कैन करें", scanning: "स्कैन हो रहा है… (30 सेकंड तक)", pagesScanned: "स्कैन किए पेज",
    finish: "पूरा करें और सेव करें", format: "फ़ॉर्मेट", title: "नाम", titleHint: "वैकल्पिक नाम", size: "फ़ाइल साइज़",
    original: "ओरिजिनल", balanced: "बैलेंस्ड", small: "छोटा", rotate: "घुमाएँ", remove: "हटाएँ",
    busy: "स्कैनर व्यस्त है", putPage: "पेज को काँच पर उल्टा रखें, फिर स्कैन दबाएँ।",
    cropHint: "क्षेत्र चुनने के लिए प्रीव्यू पर खींचें", saved: "लाइब्रेरी में सेव हो गया", download: "डाउनलोड",
    rename: "नाम बदलें", delete: "हटाएँ", restore: "वापस लाएँ", trash: "कचरा", search: "खोजें…",
    empty: "अभी कुछ नहीं है", discard: "फिर से शुरू करें", open: "खोलें", cropSet: "क्रॉप सेट", clearCrop: "क्रॉप हटाएँ",
  },
} as const;

export type Key = keyof typeof dict.en;
type Lang = keyof typeof dict;
let lang: Lang = (localStorage.getItem("lang") as Lang) || (navigator.language.startsWith("hi") ? "hi" : "en");
const subs = new Set<() => void>();
export const setLang = (l: Lang) => { lang = l; localStorage.setItem("lang", l); subs.forEach((f) => f()); };
export function useT() {
  const l = useSyncExternalStore((f) => { subs.add(f); return () => subs.delete(f); }, () => lang);
  return { t: (k: Key) => dict[l][k], lang: l, setLang };
}
