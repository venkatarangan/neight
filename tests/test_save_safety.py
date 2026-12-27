"""A save must never freeze the window, lose newer text or loosen a file.

An autosave can be stuck for minutes on a dead network or cloud disk.  Ctrl+S
used to wait for it without a limit.  Giving up is only safe if the stuck write,
when it finally finishes with old text, is not mistaken for the current save.
"""
import os
import pathlib
import stat
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import neight  # noqa: E402
from _harness import check, equal, main  # noqa: E402


def run(app, win):
    """Save safety"""
    folder = pathlib.Path(tempfile.mkdtemp())
    note = folder / "note.txt"
    note.write_text("first", encoding="utf-8")
    win._open_file_path(note, show_status=False)
    saver = win.saver
    release, entered = threading.Event(), threading.Event()
    real = neight._write_user_text

    def stuck(path, text, **kwargs):
        """Past the point of no return, so its old text will land."""
        entered.set()
        release.wait(30)
        kwargs["should_commit"] = None
        return real(path, text, **kwargs)

    neight._write_user_text = stuck
    win.editor.setPlainText("old தமிழ்")
    win.editor.document().setModified(True)
    win._autosave()
    check(entered.wait(5), "autosave did not start")
    neight._write_user_text = real

    win.editor.setPlainText("new தமிழ்")
    started = time.monotonic()
    saved = win.save_file()
    took = time.monotonic() - started
    check(took < 8, f"Ctrl+S waited {took:.1f}s for a stuck autosave")
    check(not saved and saver.has_pending(), "the save should be queued")
    copy = saver.pending_copy()
    equal(copy and pathlib.Path(copy).read_text(encoding="utf-8"), "new தமிழ்", "emergency copy")

    release.set()
    deadline = time.monotonic() + 10
    while saver.writing() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    equal(note.read_text(encoding="utf-8"), "old தமிழ்", "the stuck write landed")
    check(saver.has_pending(), "an old write cancelled the queued save")
    check(win.editor.document().isModified(), "an old write marked the document saved")
    check(copy and pathlib.Path(copy).exists(), "an old write deleted the emergency copy")
    saver._retry_now()
    equal(note.read_text(encoding="utf-8"), "new தமிழ்", "the retry must write the newest text")
    check(not saver.has_pending(), "still queued after the retry")

    if os.name == "posix":
        for mode in (0o600, 0o640, 0o644):
            os.chmod(note, mode)
            win.editor.insertPlainText("x")
            check(win.save_file(), "save failed")
            equal(oct(stat.S_IMODE(note.stat().st_mode)), oct(mode), "file mode after saving")
        link = folder / "link.txt"
        link.symlink_to(note)
        win._open_file_path(link, show_status=False)
        win.editor.setPlainText("through the link")
        check(win.save_file(), "save through a link failed")
        check(link.is_symlink(), "saving replaced a symlink with a file")
        equal(note.read_text(encoding="utf-8"), "through the link", "link target")
        equal([p.name for p in folder.iterdir() if p.name.endswith("~")], [], "temp files left")

    # Granting a folder again must keep the new permission, not the old one.
    grants = neight._SandboxGrants()
    grants.active = lambda: True
    grants.activate_folders = lambda: None
    grants._save = lambda: None
    grants._folders = [{"path": "/d/notes", "bookmark": b"old", "access": None,
                        "verified": False, "note": "bookmark did not resolve"}]
    make = neight._macos_bookmark_create
    neight._macos_bookmark_create = lambda path, is_dir: b"new"
    grants.remember_folder("/d")
    neight._macos_bookmark_create = make
    equal([(f["path"], f["bookmark"]) for f in grants._folders], [(str(pathlib.Path("/d")), b"new")],
          "folder remembered after granting its parent")
    win.editor.document().setModified(False)


if __name__ == "__main__":
    main(run)
