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

export const AUTO = "auto";

/** The languages by their names, in the order of the user's alphabet. */
export function byName(codes: readonly string[], locale: string): Array<readonly [string, string]> {
  return codes.map((code) => [code, languageName(code, locale)] as const).sort((a, b) => a[1].localeCompare(b[1], locale.replace("_", "-")));
}

/** To choose one: the user's own first, and before them, if there are several, that the add-on finds out which it is. */
export function languageOptions({ languages, mine, locale }: SpeechSettings): Array<readonly [string, string]> {
  const own = byName(mine, locale);
  const others = languages.filter((code) => !mine.includes(code));
  return [...(own.length > 1 ? [[AUTO, t`Automatic (one of your languages)`] as const] : []), ...own, ...byName(others, locale)];
}
