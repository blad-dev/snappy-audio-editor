// The languages that can be recognized, as the user calls them.
import type { SpeechSettings } from "../shared/contracts";
import { t } from "../shared/t";

// Names the browser does not know, or not as people say them: the code it does know, and what is special.
const NAMES: Readonly<Record<string, readonly [string, string?]>> = {
  "ar-Gulf": ["ar", t`Gulf`],
  "ar-Levantine": ["ar", t`Levantine`],
  "ku-Kurmanji": ["ku", "Kurmancî"],
  "ku-Sorani": ["ku", "سۆرانی"],
  "no-Nynorsk": ["nn"],
};

export function languageName(code: string, locale: string): string {
  const [known, special] = NAMES[code] ?? [code];
  let name = known;
  try {
    name = new Intl.DisplayNames([locale.replace("_", "-"), "en"], { type: "language" }).of(known) ?? known;
  } catch {
    // an unknown locale or code: the code says it, too
  }
  return special ? `${name} (${special})` : name;
}

/** The languages by their names, in the order of the user's alphabet. */
export function languageOptions({ languages, locale }: SpeechSettings): Array<readonly [string, string]> {
  return languages.map((code) => [code, languageName(code, locale)] as const).sort((a, b) => a[1].localeCompare(b[1], locale.replace("_", "-")));
}
