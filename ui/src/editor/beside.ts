// Scripts that are fetched when they are first needed, from beside editor-lazy.js (P12).
const HERE = (document.currentScript as HTMLScriptElement | null)?.src ?? "";

/** Loads ``name``, then goes on; if that fails, the next wish tries again. */
export function beside(name: string, then: () => void): void {
  const script = document.createElement("script");
  script.src = HERE.replace("editor-lazy.js", name);
  script.onload = then;
  script.onerror = () => script.remove();
  document.head.appendChild(script);
}
