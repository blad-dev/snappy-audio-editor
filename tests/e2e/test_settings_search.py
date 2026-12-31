"""The search in the Settings window, with real keys (SPEC C76)."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from tests.e2e.dialog_helpers import open_settings_dialog
from tests.e2e.helpers import wait_for_js_condition

SEEN = "[...document.querySelectorAll('.sae-found .sae-card:not(.sae-unmatched) h4')].map((node) => node.textContent)"


def test_keys_search_all_tabs_and_escape_ends_the_search_not_the_window(anki_mw) -> None:
    dialog = open_settings_dialog(anki_mw)
    try:
        page = dialog.web.focusProxy() or dialog.web
        page.setFocus()
        wait_for_js_condition(dialog, "document.querySelectorAll('.sae-card').length > 20")
        QTest.keyClick(page, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        wait_for_js_condition(dialog, "document.activeElement.dataset.testid === 'settings-search'")
        QTest.keyClicks(page, "volume step")
        wait_for_js_condition(dialog, f"JSON.stringify({SEEN}) === JSON.stringify(['Volume -'])")
        QTest.keyClick(page, Qt.Key.Key_Escape)
        wait_for_js_condition(dialog, "!document.querySelector('.sae-found') && !!document.querySelector('.sae-card')")
        QTest.qWait(200)
        assert dialog.isVisible()
        slowest = (
            "(() => { const field = document.querySelector('[data-testid=settings-search]'); let slowest = 0;"
            " for (const typed of ['v', 'vo', 'volmue', 'xqzwvxqz', 'xqzwvxqz playbakc', 'a']) {"
            " const start = performance.now(); field.value = typed;"
            " field.dispatchEvent(new Event('input', { bubbles: true })); document.body.offsetHeight;"
            " slowest = Math.max(slowest, performance.now() - start); } window.slowest = slowest; return slowest; })()"
        )
        took = wait_for_js_condition(dialog, slowest, lambda value: isinstance(value, int | float))
        print("slowest key", took)
    finally:
        dialog.close()
