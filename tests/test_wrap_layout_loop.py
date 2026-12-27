"""Word wrap must settle, whatever the window size.

Text that only just overflows the window needs a vertical scrollbar when wrapped
and none when unwrapped.  The wrap refresh used to unwrap for a moment, so the
scrollbar came and went, the viewport width changed each time, and every change
started the next refresh: the app hung on launch with the last file reopened.

A hang cannot be asserted on afterwards, so resize events are counted and the
process exits as soon as one window size produces implausibly many.
"""
import itertools
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from _harness import check, main  # noqa: E402

PARAGRAPH = "இது ஒரு நீண்ட வரி this is a long line of mixed text " * 8
LIMIT = 500  # A settled resize takes a handful.


def run(app, win):
    """Wrap layout settles"""
    editor = win.editor
    cls = type(editor)
    original = cls.resizeEvent
    state = {"count": 0, "case": ""}

    def counting(self, event):
        state["count"] += 1
        if state["count"] > LIMIT:
            print(f"::error::Layout never settled: {state['case']}", flush=True)
            os._exit(1)
        original(self, event)

    cls.resizeEvent = counting

    def pump():
        for _ in range(30):
            app.processEvents()

    win.show()
    pump()

    for paragraphs, numbers, spacing in itertools.product(
            (1, 3, 6, 10), (False, True), (100, 150)):
        editor.setLineNumbersVisible(numbers)
        editor.setLineSpacingPercent(spacing)
        editor.setPlainText("\n".join([PARAGRAPH] * paragraphs))
        pump()
        for height, width in itertools.product(range(250, 800, 7), (500, 800, 1100)):
            state["count"] = 0
            state["case"] = (f"{paragraphs} paragraphs, line numbers {numbers}, "
                             f"spacing {spacing}, window {width}x{height}")
            win.resize(width, height)
            pump()

            # Without the unwrap step, wrapping must still follow the width.
            block = editor.document().firstBlock()
            while block.isValid():
                layout = block.layout()
                widest = max((layout.lineAt(i).naturalTextWidth()
                              for i in range(layout.lineCount())), default=0)
                if widest > editor.viewport().width():
                    check(False, f"Line wider than the viewport: {state['case']}")
                    return
                block = block.next()

    check(True, "")


if __name__ == "__main__":
    main(run)
