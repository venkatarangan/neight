"""The sandboxed Qt I/O path must behave exactly like the Python one.

Inside the Mac App Store sandbox, Qt's security-scoped file engine holds the
grant the Open/Save panel produced, so every read and write of a user file
goes through QFile there (see the sandbox section in neight.py).
Nothing in a test environment is sandboxed, which is precisely why this needs
guarding: the Qt branch would otherwise only ever run in the one build nobody
here can sign.  Off-sandbox QFile is an ordinary file, so the helpers can be
exercised directly and compared byte for byte against the Python path.

Tamil is the point of the parity check.  ASCII-safe shortcuts break on
multi-codepoint clusters (vowel signs are Unicode Mc/Mn), so any divergence
between the two paths shows up here first, not in a user's manuscript.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from _harness import check, equal, report  # noqa: E402

# Mixed corpus: Tamil with vowel signs and puḷḷi, English, blank lines.
CORPUS = (
    "இது ஒரு சோதனை.\n"
    "நெய்த் தமிழில் எழுதுவதற்கான ஒரு எடிட்டர்.\n"
    "\n"
    "Plain English line, with punctuation — and a dash.\n"
    "கடைசி வரி, முற்றுப்புள்ளி இல்லாமல்"
)


def sandbox_qt_io() -> None:
    """Sandboxed Qt file I/O parity"""
    import neight

    workdir = pathlib.Path(tempfile.mkdtemp())

    # --- reads -------------------------------------------------------------
    # The Qt read must hand back the same bytes Python reads, including a BOM,
    # which the decode pipeline downstream inspects byte-by-byte.
    for name, payload in [
        ("plain.txt", CORPUS.encode("utf-8")),
        ("bom.txt", b"\xef\xbb\xbf" + CORPUS.encode("utf-8")),
        ("crlf.txt", CORPUS.replace("\n", "\r\n").encode("utf-8")),
        ("empty.txt", b""),
    ]:
        sample = workdir / name
        sample.write_bytes(payload)
        equal(neight._sandbox_read_bytes(str(sample)), sample.read_bytes(),
              f"Qt read of {name} differs from the Python read")

    missing = workdir / "no-such-file.txt"
    try:
        neight._sandbox_read_bytes(str(missing))
        check(False, "reading a nonexistent file through Qt did not raise")
    except OSError as exc:
        check(bool(str(exc)), "the Qt read error carries no message")

    # --- writes ------------------------------------------------------------
    # On POSIX both paths must produce identical bytes.  On Windows they are
    # allowed to differ (_atomic_write_text translates \n to \r\n there) and
    # the comparison would be meaningless anyway: the Qt path is unreachable
    # off macOS.  Round-trip fidelity still holds everywhere.
    qt_target = workdir / "qt-write.txt"
    committed = neight._sandbox_write_text(str(qt_target), CORPUS)
    check(committed, "the Qt write did not report a commit")
    equal(qt_target.read_bytes().decode("utf-8"), CORPUS,
          "the Qt write did not round-trip the corpus")
    if os.linesep == "\n":
        py_target = workdir / "py-write.txt"
        neight._atomic_write_text(py_target, CORPUS)
        equal(qt_target.read_bytes(), py_target.read_bytes(),
              "Qt write bytes differ from _atomic_write_text bytes")

    # Overwriting must fully replace, not append or truncate short.
    neight._sandbox_write_text(str(qt_target), "short")
    equal(qt_target.read_bytes(), b"short", "the Qt overwrite left stale bytes")

    # A withdrawn should_commit must leave the target untouched -- this is the
    # contract the autosave generation check depends on.
    committed = neight._sandbox_write_text(
        str(qt_target), CORPUS, should_commit=lambda: False)
    equal(committed, False, "a withdrawn write still reported a commit")
    equal(qt_target.read_bytes(), b"short",
          "a withdrawn write modified the target anyway")

    # A write into a nonexistent directory must raise with Qt's message.
    # Unlike _atomic_write_text this deliberately does not mkdir the parent:
    # every real caller writes to a path a panel handed back.
    try:
        neight._sandbox_write_text(str(workdir / "no-dir" / "x.txt"), "x")
        check(False, "writing into a missing directory through Qt did not raise")
    except OSError as exc:
        check(bool(str(exc)), "the Qt write error carries no message")

    # An exception out of should_commit must propagate rather than being
    # swallowed, and must not leave the QFile open -- the try/finally in the
    # helper is what makes the second half true.
    def _explode():
        raise RuntimeError("should_commit blew up")

    guard_target = workdir / "guard.txt"
    guard_target.write_bytes(b"before")
    try:
        neight._sandbox_write_text(str(guard_target), CORPUS, should_commit=_explode)
        check(False, "a raising should_commit was swallowed")
    except RuntimeError:
        check(True, "")
    equal(guard_target.read_bytes(), b"before",
          "a raising should_commit still modified the target")

    # A directory is not a file: Qt must refuse and the helper must translate
    # that into an OSError rather than reporting a phantom success.
    try:
        neight._sandbox_write_text(str(workdir), CORPUS)
        check(False, "writing over a directory through Qt did not raise")
    except OSError as exc:
        check(bool(str(exc)), "the Qt directory-write error carries no message")

    # A refusal has to arrive as PermissionError: that is what the queue, the
    # retry and every message key on.  This is *the* bug the save rewrite
    # exists for, so it is tested the only way that cannot lie -- by having the
    # operating system refuse a real file.
    #
    # Qt is no help in classifying one.  QFile.error() is OpenError for any
    # failed open, EACCES and EPERM alike, and PermissionsError is a value a
    # denied open never produces.  The previous version of this test asserted
    # against a fake QFile that returned PermissionsError anyway, so it passed
    # for a year while the shipped code could not classify a single real
    # denial -- 24 of 24 in one user's logs arrived as plain OSError, and the
    # recovery that existed for them was never offered.  Never mock the thing
    # under test into agreeing with you.
    #
    # chmod gives EACCES; the immutable flag gives EPERM, which is the errno a
    # macOS sandbox denial actually returns.
    denied_file = workdir / "denied.txt"
    denied_file.write_bytes(b"old")
    os.chmod(denied_file, 0o400)
    try:
        neight._sandbox_write_text(str(denied_file), CORPUS)
        check(False, "an EACCES write did not raise at all")
    except PermissionError:
        check(True, "")
    except OSError as exc:
        check(False, f"an EACCES write raised {type(exc).__name__} rather than "
                     "PermissionError, so it would never be queued or retried")
    finally:
        os.chmod(denied_file, 0o600)

    if sys.platform == "darwin":
        subprocess.run(["chflags", "uchg", str(denied_file)], check=False)
        try:
            neight._sandbox_write_text(str(denied_file), CORPUS)
            check(False, "an EPERM write did not raise at all")
        except PermissionError:
            check(True, "")
        except OSError as exc:
            check(False, f"an EPERM write raised {type(exc).__name__} rather than "
                         "PermissionError -- EPERM is the sandbox's own errno")
        finally:
            subprocess.run(["chflags", "nouchg", str(denied_file)], check=False)
    equal(denied_file.read_bytes(), b"old", "a refused write still changed the file")

    # The recovery hook gets exactly one attempt.  More would spin on a grant
    # that is genuinely gone (observed: 30 episodes, none ever recovered on
    # their own); none would throw away the one silent repair available.
    revive_calls = []
    os.chmod(denied_file, 0o400)
    try:
        neight._sandbox_write_text(
            str(denied_file), CORPUS,
            revive=lambda: (revive_calls.append("tried"), False)[1])
        check(False, "a refused write whose revive failed did not raise")
    except PermissionError:
        check(True, "")
    finally:
        os.chmod(denied_file, 0o600)
    equal(revive_calls, ["tried"], "the revive hook was not tried exactly once")

    # And when revive reports that access is back, the write is retried once
    # and lands -- which is what makes a refusal invisible to the user.
    recovered = workdir / "recovered.txt"
    recovered.write_bytes(b"old")
    os.chmod(recovered, 0o400)
    route = []

    def _unlock():
        os.chmod(recovered, 0o600)
        return True

    try:
        committed = neight._sandbox_write_text(
            str(recovered), CORPUS, route=route, revive=_unlock)
    finally:
        os.chmod(recovered, 0o600)
    check(committed, "a write did not land after revive restored access")
    equal(route, ["qfile-revived"],
          "a revived write did not record itself as such in the log")
    equal(recovered.read_text(encoding="utf-8"), CORPUS,
          "the revived write did not write the document")

    # --- the app data folder ----------------------------------------------
    # Sandboxed, presets and recovery copies must land in Application Support:
    # ~/Documents there is the container's, invisible to the user and deleted
    # with the app.  Off the sandbox nothing may move.
    #
    # _get_app_data_dir creates what it returns, so home is redirected first --
    # a test must not leave folders in the real one.  neight.Path is pathlib's,
    # so this patches it process-wide and the finally is load-bearing.
    fake_home = pathlib.Path(tempfile.mkdtemp())
    original_home = neight.Path.home
    original_gate = neight._macos_is_sandboxed
    try:
        neight.Path.home = staticmethod(lambda: fake_home)
        neight._macos_is_sandboxed = lambda: True
        equal(str(neight.Notepad._get_app_data_dir()),
              str(fake_home / "Library" / "Application Support" / "Neight"),
              "the sandboxed app data folder is not in Application Support")
        # The panels must not open inside the container either.
        start = neight._default_start_directory()
        check(not neight._is_container_path(start),
              f"the sandboxed panel start directory is inside the container: {start}")

        neight._macos_is_sandboxed = original_gate
        equal(str(neight.Notepad._get_app_data_dir()),
              str(fake_home / "Documents" / "Neight"),
              "the unsandboxed app data folder moved")
    finally:
        neight.Path.home = original_home
        neight._macos_is_sandboxed = original_gate

    # --- the gate ----------------------------------------------------------
    # With detection forced on, the window-level open and save must run the Qt
    # branch end to end and agree with the plain path on content.
    original = neight._macos_is_sandboxed
    try:
        neight._macos_is_sandboxed = lambda: True
        window = neight.Notepad(initial_file=None, restore_last_session=False)
        sample = workdir / "gated.txt"
        sample.write_bytes(CORPUS.encode("utf-8"))
        check(window._open_file_path(str(sample), notify_errors=False),
              "the gated open failed on an ordinary file")
        equal(window.editor.documentText(), CORPUS,
              "the gated open decoded different text")
        check(window._write_to_path(str(sample)), "the gated save failed")
        equal(sample.read_bytes(),
              window.editor.documentText().encode("utf-8"),
              "the gated save wrote bytes that differ from the document")

        # Qt looks its bookmark up by the *incoming* fileName, so the sandboxed
        # branch must hand the path string over untouched.  A redundant "//" is
        # exactly what Path() would quietly normalise away.
        seen = []
        original_read = neight._sandbox_read_bytes
        try:
            neight._sandbox_read_bytes = lambda p: (seen.append(p),
                                                    original_read(p))[1]
            odd = str(sample.parent) + "//" + sample.name
            check(window._open_file_path(odd, notify_errors=False),
                  "the gated open failed on a path with a redundant separator")
        finally:
            neight._sandbox_read_bytes = original_read
        equal(seen, [odd], "the sandboxed read normalised the path before Qt saw it")

        # The autosave worker runs the same Qt branch off the UI thread.  Drive
        # it synchronously rather than waiting on the timer.
        autosaved = workdir / "autosaved.txt"
        autosaved.write_bytes(b"old")
        window.current_path = str(autosaved)
        window.editor.setPlainText(CORPUS)
        window.editor.document().setModified(True)
        window._autosave()
        # The worker reports back through a queued signal, so the flag only
        # clears once the event loop delivers it -- there is no loop running
        # here, hence the explicit pump.
        for _ in range(200):
            neight.QApplication.processEvents()
            if not window.saver.writing():
                break
            time.sleep(0.01)
        equal(window.saver.writing(), False, "the autosave worker never finished")
        equal(autosaved.read_bytes().decode("utf-8"), CORPUS,
              "the sandboxed autosave did not write the document")

        # --- the grant key survives the open -------------------------------
        # The read is keyed on the exact string the panel returned; every later
        # save has to present that same string.  Storing only the Path()-
        # normalised current_path meant a file opened fine and could then never
        # be written -- the shipped 2026.086 bug.
        keyed = workdir / "keyed.txt"
        keyed.write_bytes(CORPUS.encode("utf-8"))
        odd_open = str(keyed.parent) + "//" + keyed.name
        check(window._open_file_path(odd_open, notify_errors=False),
              "the gated open failed on the grant-key path")
        equal(window._grant_path, odd_open,
              "the exact path the read was keyed on was not kept")
        check(window.current_path != odd_open,
              "current_path is expected to hold the normalised form")

        written = []
        original_write = neight._sandbox_write_text
        try:
            neight._sandbox_write_text = lambda pth, txt, **kw: (
                written.append(pth), original_write(pth, txt, **kw))[1]
            check(window.save_file(), "the save after the gated open failed")
        finally:
            neight._sandbox_write_text = original_write
        equal(written, [odd_open],
              "the save was keyed on the normalised path, not the grant's")

        window.close()
    finally:
        neight._macos_is_sandboxed = original

    # --- handing a file to another application -----------------------------
    # openUrl does not go through a file engine, so LaunchServices checks this
    # process's own access.  Inside the sandbox the file is opened through Qt
    # first, both to wake the dormant grant and as a detector: no grant means
    # no openUrl call, so macOS never gets to post its own alert.
    original = neight._macos_is_sandboxed
    original_open_url = neight.QDesktopServices.openUrl
    try:
        neight._macos_is_sandboxed = lambda: True
        target = workdir / "\u0b8f\u0bb1\u0bcd\u0bb1\u0bc1\u0bae\u0ba4\u0bbf.pdf"
        target.write_bytes(b"%PDF-1.4\n")
        odd = str(target.parent) + "//" + target.name

        seen = []
        live = []

        def _fake_open_url(url):
            seen.append(url.toLocalFile())
            # The scoped access has to be live *while* LaunchServices looks:
            # the handle must still be open at this point, not closed on the
            # way out of the helper.
            live.append(all(h.isOpen() for h in neight._sandbox_external_open_handles)
                        and bool(neight._sandbox_external_open_handles))
            return True

        neight.QDesktopServices.openUrl = _fake_open_url
        check(neight._sandbox_open_externally(odd),
              "the sandboxed external open reported failure on a readable file")
        equal(seen, [odd],
              "the external open resolved the path before Qt saw it")
        equal(live, [True],
              "the file handle was not open while openUrl ran")

        # No grant, no call: Neight reports it rather than letting macOS do it.
        seen.clear()
        missing = str(workdir / "\u0b87\u0bb2\u0bcd\u0bb2\u0bc8.pdf")
        check(not neight._sandbox_open_externally(missing),
              "the external open claimed success on an unreadable file")
        equal(seen, [], "openUrl was called for a file with no grant")
    finally:
        neight.QDesktopServices.openUrl = original_open_url
        neight._macos_is_sandboxed = original
        del neight._sandbox_external_open_handles[:]

    # --- a refused autosave must be quiet, kept, and retried ---------------
    # The old behaviour here was a modal dialog plus autosave switching itself
    # off.  For the condition that actually occurs in the field -- a permission
    # Neight can get back by itself seconds later -- that was the wrong trade:
    # it interrupted someone mid-sentence to report something recoverable, and
    # then stopped protecting the document it had just warned about.
    fake_home = pathlib.Path(tempfile.mkdtemp())
    original_home = neight.Path.home
    original = neight._macos_is_sandboxed
    original_write = neight._sandbox_write_text
    original_exec = neight.QMessageBox.exec
    try:
        neight.Path.home = staticmethod(lambda: fake_home)
        neight._macos_is_sandboxed = lambda: True
        exec_calls = []
        neight.QMessageBox.exec = lambda self: (exec_calls.append(True), 0)[1]

        window = neight.Notepad(initial_file=None, restore_last_session=False)
        doomed = workdir / "\u0b95\u0bc8\u0baf\u0bc6\u0bb4\u0bc1\u0ba4\u0bcd\u0ba4\u0bc1.txt"
        doomed.write_bytes(b"old")
        window.current_path = str(doomed)
        window._grant_path = str(doomed)
        window.saver.configure(str(doomed), str(doomed))
        window.editor.setPlainText(CORPUS)
        window.editor.document().setModified(True)
        window._start_autosave()

        refuse = [True]

        def _maybe_denied(pth, txt, **kw):
            if refuse[0]:
                raise PermissionError(1, "Operation not permitted", str(pth))
            return original_write(pth, txt, **kw)

        neight._sandbox_write_text = _maybe_denied
        window._autosave()
        for _ in range(200):
            neight.QApplication.processEvents()
            if not window.saver.writing():
                break
            time.sleep(0.01)
        equal(window.saver.writing(), False,
              "the refused autosave worker never reported back")

        equal(exec_calls, [],
              "a refused autosave still interrupted the user with a dialog")
        check(window.saver.has_pending(),
              "a refused write was not queued for another attempt")
        equal(window.editor.document().isModified(), True,
              "a refused autosave left the document looking saved")
        equal(window.autosave_enabled, True,
              "autosave switched itself off after a refusal instead of retrying")
        check("(not saved yet)" in window.windowTitle(),
              f"the title does not say the file is behind: {window.windowTitle()!r}")
        equal(doomed.read_bytes(), b"old",
              "the refused write reached the target after all")

        app_dir = fake_home / "Library" / "Application Support" / "Neight"
        copies = sorted(app_dir.glob("unsaved-*"))
        equal(len(copies), 1,
              f"expected exactly one emergency copy, found {[c.name for c in copies]}")
        equal(copies[0].read_text(encoding="utf-8"), CORPUS,
              "the emergency copy does not hold the document text")

        # A second refusal must reuse that one copy rather than litter the
        # folder the user can open from the File menu.
        window.editor.document().setModified(True)
        window.saver.flush()
        equal(len(sorted(app_dir.glob("unsaved-*"))), 1,
              "a second refusal created a second copy instead of refreshing one")

        # Now let the write through, the way a restored grant would: the queued
        # text lands, the queue empties, and the copy is cleaned up.
        refuse[0] = False
        check(window.saver.flush(), "the catch-up write did not land")
        check(not window.saver.has_pending(), "the queue did not empty after catching up")
        equal(doomed.read_text(encoding="utf-8"), CORPUS,
              "the catch-up write did not write the document")
        equal(sorted(app_dir.glob("unsaved-*")), [],
              "the emergency copy outlived the save it was protecting")
        check("(not saved yet)" not in window.windowTitle(),
              "the title still says the file is behind after catching up")

        window.editor.document().setModified(False)
        window.close()
    finally:
        neight.QMessageBox.exec = original_exec
        neight._sandbox_write_text = original_write
        neight._macos_is_sandboxed = original
        neight.Path.home = original_home

    # --- a refused manual save does not drag the user into a panel ----------
    # The shipped behaviour was to open the Save panel on the user's behalf the
    # moment a save was refused, on the reasoning that re-picking the file was
    # the only way back.  It is not any more -- Neight recovers its own
    # permission now -- and a panel that appears while somebody is typing is
    # exactly the interruption this editor exists to avoid.  The question is
    # asked once, at closing time, and nowhere else.
    fake_home = pathlib.Path(tempfile.mkdtemp())
    original_home = neight.Path.home
    original = neight._macos_is_sandboxed
    original_write = neight._sandbox_write_text
    original_get_save = neight.QFileDialog.getSaveFileName
    original_exec = neight.QMessageBox.exec
    try:
        neight.Path.home = staticmethod(lambda: fake_home)
        neight._macos_is_sandboxed = lambda: True
        exec_calls = []
        neight.QMessageBox.exec = lambda self: (exec_calls.append(True), 0)[1]

        window = neight.Notepad(initial_file=None, restore_last_session=False)
        target = workdir / "\u0bae\u0bc0\u0ba3\u0bcd\u0b9f\u0bc1\u0bae\u0bc0\u0ba3\u0bcd\u0b9f\u0bc1\u0bae\u0bcd.txt"
        target.write_bytes(b"old")
        window.current_path = str(target)
        window._grant_path = str(target)
        window.saver.configure(str(target), str(target))
        window.editor.setPlainText(CORPUS)
        window.editor.document().setModified(True)

        refuse = [True]

        def _maybe_denied(pth, txt, **kw):
            if refuse[0]:
                raise PermissionError(1, "Operation not permitted", str(pth))
            return original_write(pth, txt, **kw)

        neight._sandbox_write_text = _maybe_denied

        save_as_calls = []

        def _fake_get_save(parent, caption, initial_path, filt):
            save_as_calls.append(initial_path)
            return initial_path, filt

        neight.QFileDialog.getSaveFileName = _fake_get_save

        equal(window.save_file(), False,
              "a refused manual save claimed the bytes were on the disk")
        equal(save_as_calls, [],
              "a refused manual save opened a Save panel in the user's face")
        equal(exec_calls, [],
              "a refused manual save interrupted the user with a dialog")
        check(window.saver.has_pending(), "the refused manual save was not queued")
        equal(target.read_bytes(), b"old", "the refused manual save wrote anyway")

        # Closing is where it becomes a question -- and if the retry works at
        # that moment, there is still nothing to ask.
        refuse[0] = False
        check(window._maybe_save_changes(),
              "closing was refused even though the queued write could land")
        equal(exec_calls, [],
              "a dialog was shown at closing time for a write that then landed")
        equal(target.read_text(encoding="utf-8"), CORPUS,
              "the queued write did not land when the window closed")

        window.editor.document().setModified(False)
        window.close()
    finally:
        neight.QMessageBox.exec = original_exec
        neight.QFileDialog.getSaveFileName = original_get_save
        neight._sandbox_write_text = original_write
        neight._macos_is_sandboxed = original
        neight.Path.home = original_home


def main() -> None:
    import neight

    # Point settings at a throwaway file before any window exists: Notepad
    # persists preferences as a side effect of ordinary operation (see
    # tests/_harness.py, which does the same for the harness runner).
    store = pathlib.Path(tempfile.mkdtemp()) / "settings.json"
    neight.SettingsManager._determine_active_path = lambda self: store
    # And home, for the same reason: _get_app_data_dir() builds on Path.home(),
    # and opening a file takes an advisory lock under it.  Sections below
    # redirect it again to assert on the resolved paths; they restore to this.
    run_home = pathlib.Path(tempfile.mkdtemp())
    neight.Path.home = staticmethod(lambda: run_home)

    app = neight.NeightApplication(sys.argv)  # noqa: F841 -- Qt needs one alive
    sandbox_qt_io()
    sys.exit(report(sandbox_qt_io.__doc__ or "sandbox_qt_io"))


if __name__ == "__main__":
    main()
