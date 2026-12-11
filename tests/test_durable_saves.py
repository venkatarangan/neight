"""A save that is refused must be queued and retried, never lost or announced.

This covers the machinery added after one user's Store build could not save
into OneDrive: the errno-based classification that decides whether a failure is
a refusal, the retries that absorb a sync client or a virus scanner holding a
file for a moment, the strategy chain that prefers a granted folder's atomic
write, and DocumentSaver, which turns a refusal into a queued retry instead of
a dialog.

The two things most worth guarding here are the two that were wrong before:

  * A refusal must arrive as PermissionError.  The old code asked Qt, whose
    FileError names the operation and not the reason, and so never recognised
    one -- see test_sandbox_qt_io.py, which provokes real denials.
  * Nothing may interrupt the writer.  The failure path is asserted to produce
    no dialog, keep exactly one copy, leave autosave running, and catch up.
"""
import errno
import os
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from _harness import check, equal, main as harness_main, report  # noqa: E402, F401

CORPUS = "அழகு தமிழ்\n\nand English\n"


def _win_error(winerror: int) -> OSError:
    """An OSError shaped like the Windows ones that matter here.

    Built two ways because neither works on both platforms.  On Windows the
    four-argument form is how the interpreter itself builds one, and
    ``winerror`` is a read-only descriptor there -- assigning to it raises
    AttributeError, which would crash this file for the one developer most
    likely to run it on Windows.  Off Windows the fourth argument is ignored
    and the attribute is an ordinary one, so assignment is the way.
    """
    exc = OSError(errno.EACCES, "Access is denied", None, winerror)
    if getattr(exc, "winerror", None) == winerror:
        return exc
    exc = PermissionError(errno.EACCES, "Access is denied")
    exc.winerror = winerror
    return exc


def durable_saves(app, window) -> None:
    """Durable saves"""
    import neight

    workdir = pathlib.Path(tempfile.mkdtemp())

    # --- classification ----------------------------------------------------
    check(neight._is_denied(PermissionError(errno.EACCES, "nope")),
          "EACCES was not recognised as a refusal")
    check(neight._is_denied(PermissionError(errno.EPERM, "nope")),
          "EPERM was not recognised as a refusal -- the sandbox's own errno")
    check(neight._is_denied(OSError(errno.EPERM, "Operation not permitted")),
          "a hand-built EPERM OSError was not recognised as a refusal")
    check(not neight._is_denied(OSError(errno.ENOSPC, "No space left")),
          "a full disk was misreported as a permission problem")
    # A Windows refusal is a refusal, and saying so is what gets a read-only
    # file or one held open by another program its own message back rather than
    # a bare errno -- the point of the 2026.087 fix.  What that release had to
    # undo was treating it as *the macOS sandbox withdrawing a grant*, which is
    # a separate question every caller asks _macos_is_sandboxed() about; and
    # whether it is worth retrying is a third, which _is_transient answers.
    check(neight._is_denied(_win_error(5)),
          "a Windows read-only file was not recognised as a refusal, so it "
          "loses the message that names the likely cause")
    check(neight._is_transient(_win_error(32)),
          "a Windows sharing violation was not treated as worth retrying")
    check(neight._is_transient(_win_error(5)),
          "ERROR_ACCESS_DENIED was not treated as worth retrying")
    check(not neight._is_transient(_win_error(1234)),
          "an unrelated Windows error was retried")
    # Proven by 30 recorded episodes: a sandbox refusal never recovers on its
    # own, so sleeping on one only delays the repair that does work.
    check(not neight._is_transient(PermissionError(errno.EPERM, "nope")),
          "a sandbox refusal was treated as transient")

    # --- the retry helper --------------------------------------------------
    attempts = []

    def _fails_twice():
        attempts.append(len(attempts))
        if len(attempts) < 3:
            raise _win_error(32)
        return "landed"

    equal(neight._retry_briefly(_fails_twice, first_delay=0.001), "landed",
          "a transient failure was not retried to success")
    equal(len(attempts), 3, "the retry count is wrong")

    hard = []

    def _hard_failure():
        hard.append(1)
        raise OSError(errno.ENOSPC, "No space left")

    try:
        neight._retry_briefly(_hard_failure, first_delay=0.001)
        check(False, "a non-transient failure was retried instead of raised")
    except OSError:
        check(True, "")
    equal(len(hard), 1, "a non-transient failure was attempted more than once")

    # --- the atomic write, and the rename that had no second chance --------
    target = workdir / "atomic.txt"
    target.write_text("old", encoding="utf-8")
    real_replace = os.replace
    calls = []

    def _replace_once_busy(src, dst):
        calls.append(src)
        if len(calls) == 1:
            raise _win_error(32)
        return real_replace(src, dst)

    os.replace = _replace_once_busy
    try:
        check(neight._atomic_write_text(target, CORPUS),
              "an atomic write did not survive one busy rename")
    finally:
        os.replace = real_replace
    equal(len(calls), 2, "the busy rename was not retried exactly once")
    equal(target.read_text(encoding="utf-8"), CORPUS,
          "the retried atomic write did not land")
    equal(sorted(p.name for p in workdir.glob("*.tmp~")), [],
          "the atomic write left its temp file behind")

    # A refusal is not retried, and must not leave a temp file either.
    def _replace_denied(src, dst):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    os.replace = _replace_denied
    try:
        neight._atomic_write_text(target, "x")
        check(False, "a refused rename did not raise")
    except PermissionError:
        check(True, "")
    finally:
        os.replace = real_replace
    equal(sorted(p.name for p in workdir.glob("*.tmp~")), [],
          "a failed atomic write left its temp file behind")
    equal(target.read_text(encoding="utf-8"), CORPUS,
          "a failed atomic write damaged the previous contents")

    # --- folder containment ------------------------------------------------
    check(neight._is_within("/Users/x/Docs/a.txt", "/Users/x/Docs"),
          "a file inside a granted folder was not recognised")
    check(neight._is_within("/Users/x/Docs", "/Users/x/Docs"),
          "a folder does not contain itself")
    check(not neight._is_within("/Users/x/Documents/a.txt", "/Users/x/Docs"),
          "a prefix match leaked across two different folders")
    check(not neight._is_within("/Users/x", "/Users/x/Docs"),
          "a parent was reported as being inside its own child")

    # --- which strategy a write takes --------------------------------------
    # Off the sandbox there is only one: the plain atomic write.
    route = []
    plain = workdir / "plain.txt"
    check(neight._write_user_text(plain, CORPUS, route=route),
          "an ordinary write did not land")
    equal(route, ["atomic"], "an ordinary write took an unexpected route")

    # Sandboxed, with the file inside a granted folder, it is atomic again --
    # the compromise the Store build has carried since 2026.086 is lifted for
    # exactly the folders the user granted.
    granted = workdir / "granted"
    granted.mkdir()
    inside = granted / "file.txt"
    inside.write_text("old", encoding="utf-8")
    original_sandboxed = neight._macos_is_sandboxed
    original_folders = neight._sandbox_grants._folders
    try:
        neight._macos_is_sandboxed = lambda: True
        neight._sandbox_grants._folders = [
            {"path": str(granted), "bookmark": b"x", "access": None,
             "verified": True, "note": "live"}
        ]
        equal(neight._sandbox_grants.writable_folder_for(inside), str(granted),
              "a granted folder did not claim a file inside it")
        route = []
        check(neight._write_user_text(inside, CORPUS, route=route),
              "a write into a granted folder did not land")
        equal(route, ["folder-grant"],
              "a write into a granted folder did not take the atomic route")
        equal(inside.read_text(encoding="utf-8"), CORPUS,
              "the folder-granted write did not write the document")

        # An unverified folder must never be used: claiming it and then failing
        # every save would be worse than not having it.
        neight._sandbox_grants._folders[0]["verified"] = False
        equal(neight._sandbox_grants.writable_folder_for(inside), None,
              "an unverified folder was offered to the writer anyway")

        # Longest match wins, so a narrow grant inside a broad one is the one
        # that is used.
        deeper = granted / "deeper"
        deeper.mkdir()
        neight._sandbox_grants._folders = [
            {"path": str(granted), "bookmark": b"x", "access": None,
             "verified": True, "note": ""},
            {"path": str(deeper), "bookmark": b"y", "access": None,
             "verified": True, "note": ""},
        ]
        equal(neight._sandbox_grants.writable_folder_for(deeper / "f.txt"),
              str(deeper), "the narrower granted folder did not win")
    finally:
        neight._sandbox_grants._folders = original_folders
        neight._macos_is_sandboxed = original_sandboxed

    # --- the grants store round-trips --------------------------------------
    store = workdir / "grants.json"
    grants = neight._SandboxGrants()
    grants.attach(lambda: store)
    grants._folders = [{"path": "/tmp/a", "bookmark": b"\x00\x01folder",
                        "access": None, "verified": True, "note": ""}]
    grants._files = {f"/tmp/f{n}.txt": {"bookmark": b"file", "seen": float(n)}
                     for n in range(80)}
    grants._save()
    reloaded = neight._SandboxGrants()
    reloaded.attach(lambda: store)
    original_sandboxed = neight._macos_is_sandboxed
    try:
        # load() only does anything in the sandboxed build, which is the only
        # place any of this is used.
        neight._macos_is_sandboxed = lambda: True
        reloaded.load()
    finally:
        neight._macos_is_sandboxed = original_sandboxed
    equal([f["path"] for f in reloaded._folders], ["/tmp/a"],
          "the granted folder did not survive a round trip")
    equal(reloaded._folders[0]["bookmark"], b"\x00\x01folder",
          "the folder bookmark bytes were damaged in the store")
    equal(len(reloaded._files), neight._SandboxGrants._MAX_REMEMBERED_FILES,
          "the remembered-file list is not bounded")
    check("/tmp/f79.txt" in reloaded._files,
          "the bounded list dropped the most recently used entry")
    check("/tmp/f0.txt" not in reloaded._files,
          "the bounded list kept the least recently used entry")

    # Off the sandbox every entry point is inert, so Windows pays nothing.
    equal(grants.pin("/tmp/anything"), False, "pinning did something off the sandbox")
    equal(grants.revive_file("/tmp/anything"), False,
          "a revival was attempted off the sandbox")
    equal(grants.writable_folder_for("/tmp/a/x.txt"), None,
          "a folder grant was honoured off the sandbox")

    # --- DocumentSaver: a refusal is queued, kept, retried, caught up ------
    doc = workdir / "doc.txt"
    doc.write_text("old", encoding="utf-8")
    text = [CORPUS]
    copies = []
    logged = []
    refuse = [True]
    events = []

    real_write = neight._write_user_text

    def _maybe_refuse(path, body, **kwargs):
        if refuse[0]:
            raise PermissionError(errno.EPERM, "Operation not permitted", str(path))
        return real_write(path, body, **kwargs)

    def _keep_copy(body, previous):
        where = pathlib.Path(previous) if previous else workdir / "kept.txt"
        where.write_text(body, encoding="utf-8")
        copies.append(str(where))
        return where

    saver = neight.DocumentSaver(
        text=lambda: text[0],
        log=logged.append,
        owns_document=lambda: True,
        keep_copy=_keep_copy,
    )
    saver.wrote.connect(lambda kind: events.append(f"wrote:{kind}"))
    saver.deferred.connect(lambda exc: events.append("deferred"))
    saver.settled.connect(lambda: events.append("settled"))
    saver.configure(str(doc), str(doc))

    neight._write_user_text = _maybe_refuse
    try:
        equal(saver.save_now(), False,
              "a refused save claimed the bytes were on the disk")
        check(saver.has_pending(), "a refused save was not queued")
        equal(events, ["deferred"], "a refused save emitted the wrong signals")
        equal(doc.read_text(encoding="utf-8"), "old",
              "the refused save wrote to the file anyway")
        equal(len(copies), 1, "the text was not kept anywhere")
        equal(pathlib.Path(copies[0]).read_text(encoding="utf-8"), CORPUS,
              "the kept copy does not hold the text")

        # Autosave must stand aside while a retry is already scheduled rather
        # than queueing a second write of the same text.
        saver.save_background()
        equal(saver.writing(), False,
              "an autosave tick started a second write while one was queued")

        # The copy follows the text as the user keeps typing, and stays one
        # file rather than one per attempt.
        text[0] = CORPUS + "more\n"
        saver.flush()
        equal(len(set(copies)), 1, "a second refusal created a second copy")
        equal(pathlib.Path(copies[0]).read_text(encoding="utf-8"), text[0],
              "the kept copy was not refreshed with the newer text")

        # Access comes back -- as a granted folder or a revived bookmark would
        # provide -- and the queued write lands by itself.
        refuse[0] = False
        events.clear()
        check(saver.flush(), "the catch-up write did not land")
        check(not saver.has_pending(), "the queue did not empty after catching up")
        equal(events, ["wrote:catch-up", "settled"],
              "catching up emitted the wrong signals")
        equal(doc.read_text(encoding="utf-8"), text[0],
              "the catch-up write did not write the current text")

        # writes-since-grant is the counter that found the bug: it must survive
        # ordinary saves and reset only when a genuinely new grant arrives.
        before = saver._writes
        saver.configure(str(doc), str(doc))
        equal(saver._writes, before,
              "re-configuring the same document reset the write counter")
        saver.save_now()
        equal(saver._writes, before + 1, "a save did not count itself")
        saver.configure(str(workdir / "other.txt"), str(workdir / "other.txt"))
        equal(saver._writes, 0, "a new document did not reset the write counter")

        # A document that is replaced must not leave a retry running against
        # the file the window no longer shows.
        refuse[0] = True
        saver.configure(str(doc), str(doc))
        saver.save_now()
        check(saver.has_pending(), "the refused save was not queued")
        saver.configure(str(workdir / "elsewhere.txt"), None)
        check(not saver.has_pending(),
              "a queued write survived the document being replaced")
    finally:
        neight._write_user_text = real_write

    # --- a window that does not own the document must not write it ---------
    # Two windows on one file already coordinate through an advisory lock; a
    # retry loop must respect it too, or the queue becomes a way to overwrite
    # the other window a few seconds later.
    owned = [False]
    guard = neight.DocumentSaver(
        text=lambda: CORPUS,
        log=logged.append,
        owns_document=lambda: owned[0],
        keep_copy=_keep_copy,
    )
    guard.configure(str(workdir / "shared.txt"), None)
    guard.save_background()
    equal(guard.writing(), False,
          "an autosave wrote a document this window does not own")

    # --- the modified flag must never claim a write that did not happen ----
    # Three ways this went wrong, all of them silent: the flag is what
    # _maybe_save_changes consults, so a document wrongly marked saved is one
    # that File > New, File > Open and closing the window all walk past
    # without asking, leaving the text only in a copy nobody mentioned.
    real_write = neight._write_user_text
    refuse_all = [True]

    def _refuse_all(path, body, **kwargs):
        if refuse_all[0]:
            raise PermissionError(errno.EPERM, "Operation not permitted", str(path))
        return real_write(path, body, **kwargs)

    flagged = workdir / "flagged.txt"
    flagged.write_text("old", encoding="utf-8")
    try:
        neight._write_user_text = _refuse_all
        window.current_path = str(flagged)
        window._grant_path = str(flagged)
        window.saver.configure(str(flagged), str(flagged))
        window.editor.setPlainText(CORPUS)
        window.editor.document().setModified(True)

        equal(window._write_to_path(str(flagged)), False,
              "a queued manual save reported the bytes as written")
        equal(window.editor.document().isModified(), True,
              "a queued manual save marked the document saved, so closing it "
              "would not ask")

        # An autosave tick that cannot start a write must leave the flag alone.
        window.saver.clear_pending()
        window.editor.document().setModified(True)
        window.saver._writing = True          # as if a slow write were in flight
        try:
            window._autosave()
            equal(window.editor.document().isModified(), True,
                  "an autosave tick that started no write still cleared the "
                  "modified flag")
        finally:
            window.saver._writing = False

        # And a landed *background* write must not clear a flag that typing
        # during the write set again -- those characters are not in the
        # snapshot that was written.
        refuse_all[0] = False
        window.editor.document().setModified(True)
        window._on_save_landed("autosave")
        equal(window.editor.document().isModified(), True,
              "a background autosave cleared a flag set by typing mid-write, "
              "so those characters would never be written or asked about")
        # A synchronous one does settle it: nothing can be typed between
        # reading the text and writing it.
        window._on_save_landed("catch-up")
        equal(window.editor.document().isModified(), False,
              "a catch-up write left the document looking unsaved")
    finally:
        neight._write_user_text = real_write
        window.saver.clear_pending()
        window.editor.document().setModified(False)

    # --- a manual save must not interleave with the autosave worker --------
    # On the sandboxed route a write is open-truncate-write on the final path,
    # and should_commit is consulted before the open -- so bumping the
    # generation cannot stop a worker already inside its write loop.  Two
    # writers there interleave from offset zero and the older snapshot can be
    # the one that finishes last.
    serial = workdir / "serial.txt"
    serial.write_text("old", encoding="utf-8")
    order = []
    real_write = neight._write_user_text

    def _slow_write(path, body, **kwargs):
        order.append(("start", body[:5]))
        time.sleep(0.15)
        result = real_write(path, body, **kwargs)
        order.append(("end", body[:5]))
        return result

    try:
        neight._write_user_text = _slow_write
        saver2 = neight.DocumentSaver(
            text=lambda: "SECOND-text",
            log=logged.append,
            owns_document=lambda: True,
            keep_copy=_keep_copy,
        )
        saver2.configure(str(serial), str(serial))
        saver2._text = lambda: "FIRST-text"
        saver2.save_background()
        time.sleep(0.02)                       # the worker is inside its write
        saver2._text = lambda: "SECOND-text"
        saver2.save_now()                      # Ctrl+S during that write
        for _ in range(300):
            neight.QApplication.processEvents()
            if not saver2.writing():
                break
            time.sleep(0.01)
        equal([step for step, _ in order], ["start", "end", "start", "end"],
              f"the two writes interleaved rather than serialising: {order}")
        equal(serial.read_text(encoding="utf-8"), "SECOND-text",
              "the older snapshot was the one left on disk")
    finally:
        neight._write_user_text = real_write

    # --- closing a window whose save was queued ----------------------------
    # The user answers Save in the unsaved-changes prompt and the write is
    # queued rather than refused.  The window must then *ask* about it -- the
    # first version of this simply declined to close, with nothing said, which
    # is the one outcome worse than a dialog.
    titles = []
    original_exec = neight.QMessageBox.exec
    original_question = neight.QMessageBox.question
    real_write = neight._write_user_text
    try:
        # Two different stubs, because they are two different calls: the
        # unsaved-changes prompt is the *static* QMessageBox.question, which
        # runs its own event loop in C++ and never reaches a Python-level
        # exec() override -- stubbing only exec() hangs the run offscreen.
        neight.QMessageBox.question = staticmethod(
            lambda *args, **kwargs: (titles.append("Unsaved Changes"),
                                     neight.QMessageBox.Yes)[1])
        # Identified by its text, not its title: macOS ignores a message
        # box's window title outright, so windowTitle() is empty there.
        neight.QMessageBox.exec = lambda self: (
            titles.append("Not Saved Yet"
                          if "have not reached this file" in self.text()
                          else f"other: {self.text()[:40]}"), 0)[1]

        def _always_refuse(path, body, **kwargs):
            raise PermissionError(errno.EPERM, "Operation not permitted", str(path))

        neight._write_user_text = _always_refuse
        closing = workdir / "closing.txt"
        closing.write_text("old", encoding="utf-8")
        window.current_path = str(closing)
        window._grant_path = str(closing)
        window.saver.configure(str(closing), str(closing))
        window.editor.setPlainText(CORPUS)
        window.editor.document().setModified(True)

        proceed = window._maybe_save_changes()
        equal(titles, ["Unsaved Changes", "Not Saved Yet"],
              "closing with a queued write did not ask about it")
        equal(proceed, False,
              "closing went ahead even though the dialog was dismissed")
        check(window.saver.has_pending(),
              "the queued write was dropped by the closing prompt")
    finally:
        neight._write_user_text = real_write
        neight.QMessageBox.exec = original_exec
        neight.QMessageBox.question = original_question
        window.saver.clear_pending()
        window.editor.document().setModified(False)

    # --- a file that did not exist when its permission arrived -------------
    # Save As creates the file, so at the moment the panel's grant lands there
    # is nothing to open and nothing to mint a bookmark from.  It has to be
    # pinned once the write has created it -- and this is the case that needs
    # it most: in the field it was the first grant on a newly created file that
    # was withdrawn, 24 times out of 41.
    original_sandboxed = neight._macos_is_sandboxed
    try:
        neight._macos_is_sandboxed = lambda: True
        fresh = workdir / "freshly-created.txt"
        window.current_path = str(fresh)
        window._grant_path = str(fresh)
        window.saver.configure(str(fresh), str(fresh))
        check(not neight._sandbox_grants.pinned(str(fresh)),
              "a file that does not exist yet was somehow already pinned")
        window.editor.setPlainText(CORPUS)
        check(window._write_to_path(str(fresh)), "the first write of a new file failed")
        check(neight._sandbox_grants.pinned(str(fresh)),
              "a newly created file was never pinned, so its permission could "
              "not be recovered later")
    finally:
        neight._sandbox_grants.unpin(str(fresh))
        neight._macos_is_sandboxed = original_sandboxed
        window.editor.document().setModified(False)


if __name__ == "__main__":
    harness_main(durable_saves)
