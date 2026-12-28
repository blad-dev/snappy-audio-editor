// What happens in the page, printed as it happens (SNAPPY_EVENT_LOG=1): for a scenario that fails now and then.
// Anki prints the console's messages, and pytest shows them for the runs that failed.
(() => {
  const say = (what, about = "") => console.info(`EVENT ${Date.now() % 1e7} ${what} ${about}`);
  const name = (target) => {
    if (!(target instanceof Element)) return String(target?.constructor?.name ?? target);
    const id = target.dataset?.saeCommand ?? target.dataset?.testid ?? target.id;
    return `${target.tagName.toLowerCase()}${id ? `[${id}]` : ""}${target.isConnected ? "" : " (gone)"}`;
  };
  for (const type of ["pointerdown", "pointerup", "click", "keydown", "focusin", "focusout"]) {
    addEventListener(type, (event) => {
      const [first] = event.composedPath();
      say(type, `${event.key ?? ""} ${name(first)}${event.isTrusted ? "" : " (by code)"}`);
    }, { capture: true, passive: true });
  }
  for (const type of ["focus", "blur"]) addEventListener(type, (event) => event.target === window && say(`window ${type}`));
  document.addEventListener("visibilitychange", () => say(document.visibilityState));

  const heard = new WeakSet();
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    if (!heard.has(this)) {
      heard.add(this);
      for (const type of ["playing", "pause", "seeking", "seeked", "waiting", "stalled", "ended", "error"]) {
        this.addEventListener(type, () => say(`audio ${type}`, `at ${Math.round(this.currentTime * 1000)} ms`));
      }
    }
    say("audio play()", `at ${Math.round(this.currentTime * 1000)} ms, ${this.getAttribute("src") ?? ""}`);
    return play.call(this);
  };

  let last = performance.now();
  setInterval(() => {
    const now = performance.now();
    if (now - last > 150 && !document.hidden) say("the page stood still", `${Math.round(now - last)} ms`);
    last = now;
  }, 25);
})();
