// What happens in the page, step by step: evidence.py keeps the last of it, and shows it below a failure. Never the texts
// of a note, only how long they are.
(() => {
  const say = (what, about = "") => console.info(`EVENT ${Date.now()} ${what} ${about}`);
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

  // What Anki's page asks Python for, and which note it has in that moment. `asks`: before our script (editor/svelte.ts) has
  // had its turn; what it holds back is never `sent`.
  const note = () => {
    try {
      const { id, fields } = window.getNoteInfo();
      return `note ${id}, ${fields.map((text) => text.length).join("+")} characters`;
    } catch {
      return "no note";
    }
  };
  let count = 0;
  const logged = (how, ask) => function (what, more) {
    const [, method] = /\/_anki\/(\w+)$/.exec(String(what?.url ?? what)) ?? [];
    if (!method) return ask.call(window, what, more);
    const began = performance.now();
    const about = `${method} #${(count += 1)}`;
    say(how, `${about}, ${note()}`);
    const answer = ask.call(window, what, more);
    const after = (end) => () => say(`${end} after ${Math.round(performance.now() - began)} ms`, `${how} ${about}`);
    answer.then(after("answer"), after(more?.signal?.aborted ? "called off" : "error"));
    return answer;
  };
  const watched = (key, now, wrap) =>
    Object.defineProperty(window, key, { configurable: true, enumerable: true, get: () => now, set: (then) => (now = wrap(then)) });
  watched("fetch", logged("sent", window.fetch), (ours) => logged("asks", ours));
  watched("loadNote", undefined, (load) => typeof load !== "function" ? load : function (args, ...more) {
    say("loadNote", `${args?.nid ?? "without a number"}, ${note()} there`);
    return load.call(this, args, ...more);
  });

  let last = performance.now();
  setInterval(() => {
    const now = performance.now();
    if (now - last > 150 && !document.hidden) say("the page stood still", `${Math.round(now - last)} ms`);
    last = now;
  }, 25);
})();
