"""A file that hung Neight must not be reopened at the next launch.

A hang cannot be staged inside the test, so the marker a hung launch leaves
behind is: what matters is that it is there while a file is being reopened, goes
once the window responds, and is honoured exactly once.
"""
import json
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import neight  # noqa: E402
from _harness import check, equal, main  # noqa: E402


def run(app, win):
    """Reopen guard"""
    folder = pathlib.Path(tempfile.mkdtemp())
    note = folder / "குறிப்பு.txt"
    note.write_text("தமிழ் text", encoding="utf-8")
    store = win.settings.path
    marker = win._reopen_marker_path()
    explained = []
    neight.Notepad._explain_file_not_reopened = lambda self, path: explained.append(path)
    neight.Notepad._REOPEN_SETTLE_MS = 300

    def launch():
        data = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
        data.update(last_opened_file=str(note), reopen_last_file_on_launch=True)
        store.write_text(json.dumps(data), encoding="utf-8")
        return neight.Notepad()

    def settle(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)

    check(not marker.exists(), "a window with nothing to reopen left a marker")

    first = launch()
    equal(first.current_path, str(note), "the last file is reopened normally")
    check(marker.exists(), "no marker while the file is being reopened")
    settle(0.8)
    check(not marker.exists(), "marker not removed once the window responds")
    first.close()

    marker.write_text("1", encoding="utf-8")  # a launch that never finished
    second = launch()
    equal(second.current_path, None, "a file that hung the last launch was reopened")
    check(not marker.exists(), "the marker must be honoured only once")
    settle(0.2)
    equal(explained, [str(note)], "the user was not told which file")
    equal(note.read_text(encoding="utf-8"), "தமிழ் text", "the file was changed")
    second.close()

    third = launch()
    equal(third.current_path, str(note), "reopening must work again afterwards")
    third.close()  # sooner than the timer
    check(not marker.exists(), "closing quickly left a marker behind")

    marker.write_text("1", encoding="utf-8")  # another window's marker
    win._clear_reopen_marker()
    check(marker.exists(), "removed a marker that belongs to another window")
    marker.unlink()

    about = neight.Notepad._whats_new_html()
    check(neight.VERSION in about, f"About does not list what is new in {neight.VERSION}")


if __name__ == "__main__":
    main(run)
