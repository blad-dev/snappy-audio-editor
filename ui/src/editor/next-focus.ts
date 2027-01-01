/**
 * Anki puts the caret of an input that gets the focus by the keyboard, or with its window, where it was when the input was
 * left. ``then`` comes right after that; not if the user clicks into it, where the caret goes by itself.
 */
export function atNextFocus(input: HTMLElement, then: () => void, over?: () => void): void {
  const done = new AbortController();
  const end = (): void => {
    done.abort();
    over?.();
  };
  input.addEventListener("focusin", () => (end(), then()), { signal: done.signal }); // it comes after "focus", Anki's
  input.addEventListener("pointerdown", end, { signal: done.signal });
}
