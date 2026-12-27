"""Opening someone else's file must not hang, launch programs or call out.

Markdown can name images and links on other machines.  On Windows, merely
looking for //server/share/x.png signs in to that server, so the preview and the
PDF export must drop such names before Qt sees them -- refusing them in
loadResource() is not enough, which the "drawn although refused" check proves.
"""
import json
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QUrl  # noqa: E402
from PySide6.QtGui import QImage, QTextDocument  # noqa: E402

import neight  # noqa: E402
from _harness import check, equal, main  # noqa: E402

UNSAFE = [
    "//evil.example/s/x.png", "file://evil.example/s/x.png",
    "file:////evil.example/s/x.png", r"\\evil.example\s\x.png",
    "%5C%5Cevil.example/s/x.png", "%2F%2Fevil.example/s/x.png",
    "file:///%5C%5Cevil.example/s/x.png", "//?/UNC/evil.example/s/x.png",
    "file://%5C%5Cevil.example/s/x.png", "%252F%252Fevil.example/s/x.png",
    " //evil.example/s/x.png", "/\\evil.example/s/x.png", "FILE://evil.example/s/x.png",
    "http://evil.example/x.png", "https://evil.example/x.png", "smb://evil.example/x",
]
SAFE = ["p.png", "img/p.png", "/tmp/p.png", "file:///tmp/p.png",
        "C:/pics/p.png", "file:///C:/pics/p.png", "data:image/png;base64,AAAA"]


def image_names(doc):
    names, block = [], doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            if fmt.isImageFormat():
                names.append(fmt.toImageFormat().name())
            it += 1
        block = block.next()
    return names


def run(app, win):
    """Untrusted documents"""
    folder = pathlib.Path(tempfile.mkdtemp())

    for name in SAFE:
        check(neight._is_safe_document_resource(QUrl(name)), f"local image refused: {name}")

    for name in UNSAFE + SAFE:
        for source in (f'<img src="{name}">', f'<p>a <img align="left" src="{name}"> b</p>',
                       f'<table><tr><td><img src="{name}"></td></tr></table>'):
            doc = QTextDocument()
            doc.setHtml(source)
            neight._remove_unsafe_images(doc)
            left = [n for n in image_names(doc) if n]
            if name in SAFE:
                equal(len(left), 1, f"safe image dropped from {source}")
            else:
                equal(left, [], f"unsafe image left in {source}")

    # End to end, through the window: nothing remote is ever asked for.
    asked = []
    original = neight.MarkdownPreview.loadResource
    neight.MarkdownPreview.loadResource = (
        lambda self, kind, url: (asked.append(url.toString()), original(self, kind, url))[1])
    page = folder / "page.md"
    page.write_text("# Top\n\n" + "\n\n".join(f'![x]({n})\n\n<img src="{n}">' for n in UNSAFE)
                    + "\n\nதமிழ் [t](#top)\n", encoding="utf-8")
    win.show()
    check(win._open_file_path(page), "Markdown file did not open")
    win._toggle_markdown_preview(True)
    for _ in range(5):
        app.processEvents()
    check("தமிழ்" in win.preview.toPlainText(), "preview did not render")
    # Markdown eats one of two backslashes; a single one is a local path.
    equal([u for u in asked if "evil" in u and not u.startswith(("%5Cevil", "\\evil"))], [],
          "remote images requested")
    for _ in range(30):
        win._refresh_markdown_preview()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    check(len(win.preview.findChildren(QTextDocument)) < 5, "old preview documents pile up")

    # The refusal really stops a picture being drawn, on this Qt.
    picture = QImage(100, 100, QImage.Format.Format_RGB32)
    picture.fill(0xFF0000)
    picture.save(str(folder / "red.png"))

    def red():
        win.preview.showHtml(f'<img src="{(folder / "red.png").as_posix()}">')
        app.processEvents()
        shot = win.preview.viewport().grab().toImage()
        return any(shot.pixelColor(x, y).red() > 200 and shot.pixelColor(x, y).green() < 50
                   for x in range(0, min(120, shot.width()), 5)
                   for y in range(0, min(120, shot.height()), 5))
    check(red(), "a local image is no longer shown")
    predicate = neight._is_safe_document_resource
    neight._is_safe_document_resource = lambda url: False
    check(not red(), "an image was drawn although refused")
    neight._is_safe_document_resource = predicate

    # Links: web and mail open, headings scroll, everything else is refused.
    opened, blocked = [], []
    services = neight.QDesktopServices
    neight.QDesktopServices = type("Fake", (), {
        "openUrl": staticmethod(lambda url: opened.append(url.toString()))})
    win.preview.blocked.connect(blocked.append)
    for link in ("https://a.example/", "mailto:a@b.example", "#top", "file:///etc/hosts",
                 "smb://evil.example/s", "ms-msdt:/id", "other.md", "//evil.example/x"):
        win.preview.anchorClicked.emit(QUrl(link))
    neight.QDesktopServices = services
    equal(opened, ["https://a.example/", "mailto:a@b.example"], "links opened")
    equal(len(blocked), 5, "links refused")
    win._toggle_markdown_preview(False)

    # Zero-filled files (left by a power cut) used to hang every launch.
    zeros = folder / "zeros.txt"
    zeros.write_bytes(b"\0" * 20_000_000)
    started = time.monotonic()
    check(not win._open_file_path(zeros, notify_errors=False), "zero-filled file opened")
    check(time.monotonic() - started < 5, "zero-filled file took too long to refuse")
    stray = folder / "stray.txt"
    stray.write_bytes("தமிழ்\0 text".encode("utf-8"))
    check(win._open_file_path(stray, notify_errors=False), "a stray NUL must still open")

    # Damaged settings values crashed the constructor, so every launch.
    for key, raw in (("font_size", "Infinity"), ("font_size", "NaN"), ("font_size", "1e999"),
                     ("autosave_interval", "Infinity"), ("word_index_top_margin", '"\\u00b2"')):
        try:
            win._apply_settings_dict(json.loads(f'{{"{key}": {raw}}}'))
        except Exception as exc:
            check(False, f"settings {key}={raw} raised {exc!r}")
        else:
            check(True, "")


if __name__ == "__main__":
    main(run)
