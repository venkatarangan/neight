# python -m pip install --upgrade pip
# python -m pip install PySide6
# python -m pip install pyinstaller
# ./venv/bin/activate    

import sys
import os
import json
import re
import math
import time
import unicodedata
import ctypes
import hashlib
import html
import threading
import random
import shutil
import stat
# subprocess, webbrowser and urllib.request are deliberately NOT imported here.
# Each serves one rare action (New Window, Open Folder, a web search, an image-URL
# check) and is imported inside it.  urllib.request is the costly one: it pulls in
# ssl, http.client and email, which in the frozen Windows build means loading
# _ssl.pyd, libcrypto, libssl and _socket.pyd on every launch for nothing.
import platform
import base64
import errno
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus, unquote

# Version information
VERSION = "2026.091"

DEFAULT_GOOGLE_SEARCH_URL_PREFIX = "https://www.google.com/search?q="
DEFAULT_SORKUVAI_SEARCH_URL_PREFIX = "https://sorkuvai.tn.gov.in/?q="

# Characters illegal in filenames on Windows (and macOS disallows / and :).
# Also strips ASCII control characters (0x00–0x1f).
_FILENAME_ILLEGAL_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


from PySide6.QtWidgets import (
    QApplication, QMainWindow, QPlainTextEdit, QFileDialog, QMessageBox,
    QStatusBar, QWidget, QLabel, QFontDialog, QInputDialog, QDialog,
    QLineEdit, QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout,
    QProgressBar, QDialogButtonBox, QButtonGroup, QRadioButton, QTextEdit, QComboBox,
    QMenu, QCheckBox, QStyle, QSpinBox, QColorDialog, QPlainTextDocumentLayout, QToolTip,
    QSplitter, QTextBrowser, QListWidget, QListWidgetItem
)
# In Qt6/PySide6, QAction and QShortcut live in QtGui (moved from QtWidgets in Qt5)
from PySide6.QtGui import QKeySequence, QPainter, QFont, QFontDatabase, QTextCursor, QTextBlockFormat, QAction, QShortcut, QColor, QPalette, QGuiApplication, QTextDocument, QDesktopServices, QIcon, QFileOpenEvent
from PySide6.QtCore import Qt, QRect, QFile, QFileInfo, QIODevice, QTimer, Signal, QUrl, QRectF, QPoint, QPointF, QEvent, QLockFile, QObject
QT_LIB = "PySide6"

# PDF print-support imports (optional — export features require QtPrintSupport)
try:
    from PySide6.QtPrintSupport import QPrinter
    from PySide6.QtGui import QPageSize, QPageLayout
    from PySide6.QtCore import QMarginsF
    HAS_PRINT_SUPPORT = True
except ImportError:
    HAS_PRINT_SUPPORT = False

# Qt6/PySide6 uses scoped enum QPageLayout.Unit.Millimeter
if HAS_PRINT_SUPPORT:
    _MARGIN_UNIT_MM = QPageLayout.Unit.Millimeter

# ------------------------------------
# Keyboard layout switching (Windows)
# ------------------------------------
if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    KLF_ACTIVATE = 0x00000001
    KLF_REORDER = 0x00000008
    KLF_SETFORPROCESS = 0x00000100
    HKL_NEXT = 1
    HKL_PREV = 0

    def load_hkl(klid: str) -> int:
        """Load a keyboard layout by its identifier string."""
        hkl = user32.LoadKeyboardLayoutW(ctypes.c_wchar_p(klid), KLF_ACTIVATE | KLF_REORDER)
        if not hkl:
            error = ctypes.get_last_error()
            raise OSError(f"LoadKeyboardLayoutW failed with error {error}")
        return hkl

    def activate_hkl(hkl: int) -> None:
        """Activate a keyboard layout."""
        # Use KLF_SETFORPROCESS to set for the entire process
        # Note: ActivateKeyboardLayout returns the previous HKL, not an error code
        result = user32.ActivateKeyboardLayout(hkl, KLF_SETFORPROCESS)
        # The function returns the previously active HKL, so result could be any value
        # We don't check for error here as the function typically succeeds

    def switch_to_tamil_anjal():
        """Switch to the detected Tamil keyboard layout."""
        if TAMIL_CHOICE:
            hkl = load_hkl(TAMIL_CHOICE)
            activate_hkl(hkl)

    def switch_to_english_india():
        """Switch to the detected English keyboard layout."""
        if ENGLISH_CHOICE:
            hkl = load_hkl(ENGLISH_CHOICE)
            activate_hkl(hkl)

    def get_current_layout() -> int:
        """Return 1 if the active keyboard layout matches the detected Tamil choice, else 0.
        Does NOT switch anything — read-only."""
        if not TAMIL_CHOICE:
            return 0
        buf = ctypes.create_unicode_buffer(9)  # KL_NAMELENGTH = 9
        if user32.GetKeyboardLayoutNameW(buf):
            return 1 if buf.value.upper().zfill(8) == TAMIL_CHOICE else 0
        return 0

    def get_current_layout_label() -> str:
        """Return a display string for the currently active keyboard layout."""
        buf = ctypes.create_unicode_buffer(9)  # KL_NAMELENGTH = 9
        if user32.GetKeyboardLayoutNameW(buf):
            klid = buf.value.upper().zfill(8)
            if TAMIL_CHOICE and klid == TAMIL_CHOICE:
                return f"Keyboard: {TAMIL_CHOICE_NAME}"
            if ENGLISH_CHOICE and klid == ENGLISH_CHOICE:
                return f"Keyboard: {ENGLISH_CHOICE_NAME}"
        return "Keyboard: System Default"

    def get_installed_ime_list() -> list:
        """Return list of (klid, name) for all keyboard layouts installed for the current user.
        Reads from the registry without activating or changing any layout."""
        import winreg
        results = []
        try:
            # Resolve substitutes: some preload entries point to a substitute KLID (e.g. IMEs)
            substitutes: dict[str, str] = {}
            try:
                sub_key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Keyboard Layout\Substitutes")
                i = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(sub_key, i)
                        substitutes[name.upper().zfill(8)] = value.upper().zfill(8)
                        i += 1
                    except OSError:
                        break
                winreg.CloseKey(sub_key)
            except Exception:
                pass

            # Enumerate preloaded layouts for the current user
            preload_key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Keyboard Layout\Preload")
            i = 0
            while True:
                try:
                    _, klid_raw, _ = winreg.EnumValue(preload_key, i)
                    klid = klid_raw.upper().zfill(8)
                    actual_klid = substitutes.get(klid, klid)
                    # Look up display name in HKLM
                    try:
                        layout_key = winreg.OpenKey(
                            winreg.HKEY_LOCAL_MACHINE,
                            rf"SYSTEM\CurrentControlSet\Control\Keyboard Layouts\{actual_klid}"
                        )
                        layout_name, _ = winreg.QueryValueEx(layout_key, "Layout Text")
                        winreg.CloseKey(layout_key)
                    except Exception:
                        layout_name = "Unknown"
                    results.append((actual_klid, layout_name))
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(preload_key)
        except Exception:
            pass
        return results

elif sys.platform == "darwin":
    # ------------------------------------
    # Keyboard layout switching (macOS)
    # Uses Text Input Services (TIS) via Carbon framework through ctypes.
    # No extra packages required.
    # ------------------------------------

    _kCFStringEncodingUTF8 = 0x08000100
    _macos_cf = None
    _macos_carbon = None

    def _macos_libs():
        """Lazily load and cache CoreFoundation and Carbon frameworks."""
        global _macos_cf, _macos_carbon
        if _macos_cf is not None:
            return _macos_cf, _macos_carbon
        try:
            import ctypes.util
            _cf_path = ctypes.util.find_library('CoreFoundation')
            _carbon_path = ctypes.util.find_library('Carbon')
        except Exception:
            _cf_path = None
            _carbon_path = None
        cf = ctypes.CDLL(
            _cf_path or '/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'
        )
        carbon = ctypes.CDLL(
            _carbon_path or '/System/Library/Frameworks/Carbon.framework/Carbon'
        )
        cf.CFArrayGetCount.restype = ctypes.c_long
        cf.CFArrayGetCount.argtypes = [ctypes.c_void_p]
        cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
        cf.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32
        ]
        cf.CFRelease.restype = None
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        carbon.TISCreateInputSourceList.restype = ctypes.c_void_p
        carbon.TISCreateInputSourceList.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        carbon.TISSelectInputSource.restype = ctypes.c_int32
        carbon.TISSelectInputSource.argtypes = [ctypes.c_void_p]
        carbon.TISGetInputSourceProperty.restype = ctypes.c_void_p
        carbon.TISGetInputSourceProperty.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        carbon.TISCopyCurrentKeyboardInputSource.restype = ctypes.c_void_p
        carbon.TISCopyCurrentKeyboardInputSource.argtypes = []
        _macos_cf = cf
        _macos_carbon = carbon
        return cf, carbon

    def _macos_cfstr_to_str(cf, cfstr) -> str:
        """Convert a CFStringRef (integer/pointer) to a Python str."""
        if not cfstr:
            return ""
        buf = ctypes.create_string_buffer(512)
        if cf.CFStringGetCString(cfstr, buf, 512, _kCFStringEncodingUTF8):
            return buf.value.decode('utf-8', errors='replace')
        return ""

    def _macos_get_source_prop(cf, carbon, source, prop_name: str) -> str:
        """Read a TIS input source string property by its exported symbol name."""
        try:
            key = ctypes.c_void_p.in_dll(carbon, prop_name).value
            if not key:
                return ""
            val = carbon.TISGetInputSourceProperty(source, key)
            return _macos_cfstr_to_str(cf, val)
        except Exception:
            return ""

    def _macos_select_source(source_id: str) -> bool:
        """Find and activate a macOS input source by its bundle ID."""
        try:
            cf, carbon = _macos_libs()
            sources = carbon.TISCreateInputSourceList(None, True)
            if not sources:
                return False
            count = cf.CFArrayGetCount(sources)
            ok = False
            for i in range(count):
                src = cf.CFArrayGetValueAtIndex(sources, i)
                if not src:
                    continue
                sid = _macos_get_source_prop(cf, carbon, src, 'kTISPropertyInputSourceID')
                if sid == source_id:
                    carbon.TISSelectInputSource(src)
                    ok = True
                    break
            cf.CFRelease(sources)
            return ok
        except Exception:
            return False

    def _macos_current_source_id() -> str:
        """Return the bundle ID of the currently active macOS input source."""
        try:
            cf, carbon = _macos_libs()
            src = carbon.TISCopyCurrentKeyboardInputSource()
            if not src:
                return ""
            sid = _macos_get_source_prop(cf, carbon, src, 'kTISPropertyInputSourceID')
            cf.CFRelease(src)
            return sid
        except Exception:
            return ""

    def switch_to_tamil_anjal():
        """Switch to the detected Tamil input source."""
        if TAMIL_CHOICE:
            _macos_select_source(TAMIL_CHOICE)

    def switch_to_english_india():
        """Switch to the detected English input source."""
        if ENGLISH_CHOICE:
            _macos_select_source(ENGLISH_CHOICE)

    def get_current_layout() -> int:
        sid = _macos_current_source_id()
        return 1 if (TAMIL_CHOICE and sid == TAMIL_CHOICE) else 0

    def get_current_layout_label() -> str:
        sid = _macos_current_source_id()
        if TAMIL_CHOICE and sid == TAMIL_CHOICE:
            return f"Keyboard: {TAMIL_CHOICE_NAME}"
        if ENGLISH_CHOICE and sid == ENGLISH_CHOICE:
            return f"Keyboard: {ENGLISH_CHOICE_NAME}"
        return "Keyboard: System Default"

    def get_installed_ime_list() -> list:
        """Return list of (source_id, name) for all enabled macOS input sources."""
        try:
            cf, carbon = _macos_libs()
            # includeAllInstalled=False → only user-enabled (menu-visible) sources
            sources = carbon.TISCreateInputSourceList(None, False)
            if not sources:
                return []
            count = cf.CFArrayGetCount(sources)
            results = []
            for i in range(count):
                src = cf.CFArrayGetValueAtIndex(sources, i)
                if not src:
                    continue
                sid = _macos_get_source_prop(cf, carbon, src, 'kTISPropertyInputSourceID')
                name = _macos_get_source_prop(
                    cf, carbon, src, 'kTISPropertyLocalizedName'
                )
                if sid:
                    results.append((sid, name or sid))
            cf.CFRelease(sources)
            return results
        except Exception:
            return []

else:
    def switch_to_tamil_anjal():
        pass

    def switch_to_english_india():
        pass

    def get_current_layout() -> int:
        return 0

    def get_current_layout_label() -> str:
        return "Keyboard: System Default"

    def get_installed_ime_list() -> list:
        return []


# ------------------------------------
# Cross-platform keyboard helpers
# ------------------------------------

# Auto-detected keyboard choices — populated at startup by _init_keyboard_choices().
# Platform-native identifiers: KLID string on Windows, bundle-ID string on macOS.
TAMIL_CHOICE: Optional[str] = None
ENGLISH_CHOICE: Optional[str] = None
TAMIL_CHOICE_NAME: str = "Tamil"
ENGLISH_CHOICE_NAME: str = "English"


def _is_tamil_ime(klid: str) -> bool:
    """Return True if the given platform-native keyboard ID belongs to a Tamil layout."""
    if sys.platform == "darwin":
        return "tamil" in klid.lower()
    if sys.platform == "win32":
        try:
            # KLID format: 8 hex digits; last 4 are the LANGID.
            # Primary language bits (low 10 bits of LANGID): 0x049 = Tamil.
            return (int(klid[-4:], 16) & 0x3FF) == 0x049
        except Exception:
            return False
    return False


def _is_english_ime(klid: str) -> bool:
    """Return True if the given platform-native keyboard ID belongs to an English layout."""
    if sys.platform == "darwin":
        # Any non-Tamil layout is considered English-family for our purposes.
        return not _is_tamil_ime(klid)
    if sys.platform == "win32":
        try:
            # Primary language bits: 0x009 = English.
            return (int(klid[-4:], 16) & 0x3FF) == 0x009
        except Exception:
            return False
    return False


def _init_keyboard_choices(installed_imes: Optional[list] = None) -> None:
    """Scan installed IMEs and set TAMIL_CHOICE / ENGLISH_CHOICE module globals.

    Accepts an already-fetched list to avoid a second call to get_installed_ime_list().
    If omitted the list is fetched internally.
    """
    global TAMIL_CHOICE, ENGLISH_CHOICE, TAMIL_CHOICE_NAME, ENGLISH_CHOICE_NAME
    if installed_imes is None:
        try:
            installed_imes = get_installed_ime_list()
        except Exception:
            return
    tamil_id = tamil_name = english_id = english_name = None
    for klid, name in installed_imes:
        if tamil_id is None and _is_tamil_ime(klid):
            tamil_id, tamil_name = klid, name
        elif english_id is None and _is_english_ime(klid):
            english_id, english_name = klid, name
        if tamil_id and english_id:
            break
    if tamil_id:
        TAMIL_CHOICE = tamil_id
        TAMIL_CHOICE_NAME = tamil_name
    if english_id:
        ENGLISH_CHOICE = english_id
        ENGLISH_CHOICE_NAME = english_name


def _get_current_klid() -> str:
    """Return the active keyboard layout identifier in a platform-native format.

    Windows: 8-character uppercase hex KLID (e.g. "00030449")
    macOS:   bundle-ID string  (e.g. "com.apple.inputmethod.Tamil.AnjalIM")
    Other:   empty string
    """
    if sys.platform == "win32":
        try:
            buf = ctypes.create_unicode_buffer(9)
            return buf.value.upper().zfill(8) if user32.GetKeyboardLayoutNameW(buf) else ""
        except Exception:
            return ""
    if sys.platform == "darwin":
        return _macos_current_source_id()
    return ""


def _normalize_klid(klid: str) -> str:
    """Normalise a KLID for comparison.

    On Windows KLIDs are zero-padded to 8 uppercase hex digits.
    On macOS (and other platforms) the identifier is already canonical.
    """
    if sys.platform == "win32":
        return klid.upper().zfill(8)
    return klid


def _activate_klid(klid: str) -> None:
    """Activate a keyboard input source by its platform-native identifier."""
    if sys.platform == "win32":
        hkl = load_hkl(klid)
        activate_hkl(hkl)
    elif sys.platform == "darwin":
        _macos_select_source(klid)


# ----------------------------------------------------------
# Windows packaging identity (MSIX / Microsoft Store)
# ----------------------------------------------------------
# What the app-model APIs return when the caller is not inside a package.  There
# are two: GetCurrentPackageFullName answers NO_PACKAGE, while
# GetCurrentApplicationUserModelId answers NO_APPLICATION.  Both mean the same
# thing to us, and treating only the first as "unpackaged" is a real trap.
_APPMODEL_ERROR_NO_PACKAGE = 15700
_APPMODEL_ERROR_NO_APPLICATION = 15703
_ERROR_INSUFFICIENT_BUFFER = 122


def _win_appmodel_string(func_name: str) -> str:
    """Call a kernel32 app-model getter that follows the (length, buffer) pattern.

    Returns "" when unpackaged, when running off Windows, or when the API is
    unavailable — every caller treats those the same way.

    Note the exact export names: these APIs are Unicode-only and exported
    *without* a trailing "W".  Asking for "GetCurrentPackageFullNameW" raises
    AttributeError, which this would swallow — leaving every build looking
    unpackaged and the Store branch permanently dead.
    """
    if sys.platform != "win32":
        return ""
    try:
        func = getattr(ctypes.windll.kernel32, func_name)
    except (AttributeError, OSError):
        return ""
    try:
        length = ctypes.c_uint32(0)
        # First call sizes the buffer; unpackaged short-circuits here.
        rc = func(ctypes.byref(length), None)
        if rc in (_APPMODEL_ERROR_NO_PACKAGE, _APPMODEL_ERROR_NO_APPLICATION):
            return ""
        if rc != _ERROR_INSUFFICIENT_BUFFER or length.value == 0:
            return ""
        buf = ctypes.create_unicode_buffer(length.value)
        if func(ctypes.byref(length), buf) != 0:
            return ""
        return buf.value or ""
    except Exception:
        return ""


# Packaging identity cannot change within a process, so both answers are
# resolved once.  None means "not asked yet".
_win_package_identity_cache: dict[str, str] = {}


def _win_package_full_name() -> str:
    """Package full name of the running app, or "" when unpackaged."""
    if "full_name" not in _win_package_identity_cache:
        _win_package_identity_cache["full_name"] = _win_appmodel_string(
            "GetCurrentPackageFullName"
        )
    return _win_package_identity_cache["full_name"]


def _win_is_packaged() -> bool:
    """True when running from an MSIX package — i.e. a Microsoft Store install.

    This matters because a packaged app and a plain .exe get their file
    associations from completely different places: the package manifest for the
    former, the registry for the latter.
    """
    return bool(_win_package_full_name())


def _win_package_aumid() -> str:
    """Application User Model ID of the running package, or "" when unpackaged.

    Used to deep-link Settings straight to Neight's own Default apps page
    instead of dropping the user at the top of an alphabetical list.
    """
    if "aumid" not in _win_package_identity_cache:
        _win_package_identity_cache["aumid"] = _win_appmodel_string(
            "GetCurrentApplicationUserModelId"
        )
    return _win_package_identity_cache["aumid"]


# ----------------------------------------------------------
# Windows HKCU file-association helpers (no elevation needed)
# ----------------------------------------------------------
_NEIGHT_PROGID = "Neight.txt"
_NEIGHT_MD_PROGID = "Neight.md"

# File kinds Neight can register itself as an "Open With" handler for.
#   kind -> (ProgID, friendly name, extensions)
# Markdown uses its own ProgID so Explorer shows "Markdown Document" rather than
# "Plain Text Document", and so the two registrations can be toggled separately.
_WIN_FILE_KINDS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "text": (_NEIGHT_PROGID, "Plain Text Document", (".txt",)),
    "markdown": (_NEIGHT_MD_PROGID, "Markdown Document", (".md", ".markdown")),
}


def _win_progid_defined(progid: str) -> bool:
    """True if the ProgID subtree exists — i.e. it actually has an open command.

    An extension can name a ProgID that no longer exists.  Explorer then shows a
    dead 'Open With' entry, which is exactly the state Neight's own registration
    left behind on Store installs.
    """
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, rf"Software\Classes\{progid}\shell\open\command"
        ):
            return True
    except (FileNotFoundError, OSError):
        return False


def _win_extension_names_progid(ext: str, progid: str) -> bool:
    """True if `ext` lists `progid` under OpenWithProgids."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, rf"Software\Classes\{ext}\OpenWithProgids"
        ) as key:
            winreg.QueryValueEx(key, progid)
        return True
    except (FileNotFoundError, OSError):
        return False


def _win_repair_orphaned_associations() -> int:
    """Remove Neight 'Open With' entries whose ProgID no longer exists.

    Neight used to register itself by writing HKCU directly.  That is a valid
    mechanism for a plain .exe but not for an MSIX build, where the writes do
    not survive and the open command would name a versioned WindowsApps path
    that disappears at the next Store update.  What was left behind is an
    extension pointing at a ProgID with no definition: a dead entry in the
    user's Open With menu.

    Only *dangling* entries are removed.  A complete registration from an older
    direct .exe build still works and was chosen deliberately, so it is left
    alone — Windows' own Open With management is where it can be removed.

    Returns the number of entries cleaned up.
    """
    if sys.platform != "win32":
        return 0
    import winreg
    removed = 0
    for progid, _label, extensions in _WIN_FILE_KINDS.values():
        if _win_progid_defined(progid):
            continue  # complete registration — not ours to undo
        for ext in extensions:
            if not _win_extension_names_progid(ext, progid):
                continue
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    rf"Software\Classes\{ext}\OpenWithProgids",
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    winreg.DeleteValue(key, progid)
                removed += 1
            except (FileNotFoundError, OSError):
                pass

    # Sweep up any partial ProgID subtree left behind (leaf-to-root order).
    for progid, _label, _extensions in _WIN_FILE_KINDS.values():
        if _win_progid_defined(progid):
            continue
        for sub in (
            rf"Software\Classes\{progid}\shell\open\command",
            rf"Software\Classes\{progid}\shell\open",
            rf"Software\Classes\{progid}\shell",
            rf"Software\Classes\{progid}",
        ):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            except (FileNotFoundError, OSError):
                pass

    if removed:
        _win_notify_shell_assoc_changed()
    return removed


def _win_notify_shell_assoc_changed() -> None:
    """Tell Explorer associations changed so the change is visible immediately."""
    if sys.platform != "win32":
        return
    SHCNE_ASSOCCHANGED = 0x08000000
    SHCNF_IDLIST = 0x0000
    try:
        ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    except Exception:
        pass


# ----------------------------------------------------------
# macOS Launch Services file-association helpers
# ----------------------------------------------------------
# Uniform Type Identifier for Markdown.  Declared in CFBundleDocumentTypes in
# packaging/Neight.macos.spec, which is what lets Launch Services accept Neight
# as a handler at all.
_MACOS_MARKDOWN_UTI = "net.daringfireball.markdown"
_MACOS_TEXT_UTI = "public.plain-text"
_LS_ROLES_ALL = 0xFFFFFFFF


def _macos_launch_services():
    """Load CoreFoundation and LaunchServices, or return (None, None)."""
    if sys.platform != "darwin":
        return None, None
    try:
        import ctypes.util
        cf_path = ctypes.util.find_library("CoreFoundation")
        ls_path = ctypes.util.find_library("CoreServices")
        cf = ctypes.CDLL(
            cf_path or "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        ls = ctypes.CDLL(
            ls_path or "/System/Library/Frameworks/CoreServices.framework/CoreServices"
        )
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32
        ]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32
        ]
        cf.CFRelease.restype = None
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFBundleGetMainBundle.restype = ctypes.c_void_p
        cf.CFBundleGetMainBundle.argtypes = []
        cf.CFBundleGetIdentifier.restype = ctypes.c_void_p
        cf.CFBundleGetIdentifier.argtypes = [ctypes.c_void_p]
        ls.LSSetDefaultRoleHandlerForContentType.restype = ctypes.c_int32
        ls.LSSetDefaultRoleHandlerForContentType.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p
        ]
        ls.LSCopyDefaultRoleHandlerForContentType.restype = ctypes.c_void_p
        ls.LSCopyDefaultRoleHandlerForContentType.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32
        ]
        return cf, ls
    except Exception:
        return None, None


def _macos_bundle_identifier() -> str:
    """Bundle identifier of the running app, or "" when not running from a bundle.

    Launch Services identifies handlers by bundle ID, so this is empty — and the
    association cannot be set — when Neight is run from source rather than from
    the built Neight.app.
    """
    cf, _ls = _macos_launch_services()
    if cf is None:
        return ""
    try:
        bundle = cf.CFBundleGetMainBundle()
        if not bundle:
            return ""
        ident = cf.CFBundleGetIdentifier(ctypes.c_void_p(bundle))
        if not ident:
            return ""
        buf = ctypes.create_string_buffer(512)
        if cf.CFStringGetCString(ctypes.c_void_p(ident), buf, 512, 0x08000100):
            return buf.value.decode("utf-8", "replace")
    except Exception:
        pass
    return ""


def _macos_default_handler(uti: str) -> str:
    """Bundle ID currently registered as the default handler for `uti`."""
    cf, ls = _macos_launch_services()
    if cf is None or ls is None:
        return ""
    cf_uti = None
    handler = None
    try:
        cf_uti = cf.CFStringCreateWithCString(None, uti.encode("utf-8"), 0x08000100)
        handler = ls.LSCopyDefaultRoleHandlerForContentType(
            ctypes.c_void_p(cf_uti), _LS_ROLES_ALL
        )
        if not handler:
            return ""
        buf = ctypes.create_string_buffer(512)
        if cf.CFStringGetCString(ctypes.c_void_p(handler), buf, 512, 0x08000100):
            return buf.value.decode("utf-8", "replace")
    except Exception:
        pass
    finally:
        for ref in (cf_uti, handler):
            if ref:
                try:
                    cf.CFRelease(ctypes.c_void_p(ref))
                except Exception:
                    pass
    return ""


def _macos_set_default_handler(uti: str, bundle_id: str) -> bool:
    """Make `bundle_id` the default application for `uti`.  True on success.

    Unlike Windows, macOS lets an application set itself as the default handler
    through Launch Services, so this genuinely changes the default rather than
    only adding an "Open With" entry.

    Except inside the App Sandbox, where writing the Launch Services handler
    database is not permitted -- so the Mac App Store build refuses here rather
    than calling and failing opaquely.  Reading the current handler
    (_macos_default_handler) is allowed and still works, which is why the
    dialog can report the state it cannot change.
    """
    if _macos_is_sandboxed():
        return False
    cf, ls = _macos_launch_services()
    if cf is None or ls is None or not bundle_id:
        return False
    cf_uti = cf_bundle = None
    try:
        cf_uti = cf.CFStringCreateWithCString(None, uti.encode("utf-8"), 0x08000100)
        cf_bundle = cf.CFStringCreateWithCString(
            None, bundle_id.encode("utf-8"), 0x08000100
        )
        status = ls.LSSetDefaultRoleHandlerForContentType(
            ctypes.c_void_p(cf_uti), _LS_ROLES_ALL, ctypes.c_void_p(cf_bundle)
        )
        return status == 0
    except Exception:
        return False
    finally:
        for ref in (cf_uti, cf_bundle):
            if ref:
                try:
                    cf.CFRelease(ctypes.c_void_p(ref))
                except Exception:
                    pass


def _macos_markdown_is_default() -> bool:
    """True when this Neight bundle is the default handler for Markdown."""
    bundle_id = _macos_bundle_identifier()
    if not bundle_id:
        return False
    return _macos_default_handler(_MACOS_MARKDOWN_UTI).lower() == bundle_id.lower()


# ----------------------------------------------------------
# macOS App Sandbox — reading and writing user-picked files
# ----------------------------------------------------------
# Inside the Mac App Store build Neight runs sandboxed, and the only files it
# may touch are ones the user pointed at through the native Open/Save panel (or
# handed over from Finder).  On Qt 6.11, *Qt itself* owns that access: when the
# sandbox is active QtCore registers a security-scoped file engine
# (qt.core.io.security-scoped-fileengine) which consumes the Powerbox grant the
# moment the panel closes, converts it into a bookmark in its own store
# (SecurityScopedBookmarks.plist in the container), and thereafter re-opens the
# grant transparently — but only for I/O that goes through Qt's file classes.
#
# Python's open()/pathlib bypass Qt's file engines entirely, so a plain read of
# a just-picked file is denied with EPERM, while the very same path opens fine
# through QFile.  A signed diagnostic run (2026-08-23, see
# CHANGELOG.md under 2026.086)
# proved this end to end: at the second Python's open() was denied, QtCore had
# already minted and stored a valid bookmark for that exact path.
#
# The rule that follows, and that this section implements: inside the sandbox,
# every read or write of a user file goes through QFile, keyed by the
# *exact* path string the dialog returned — Qt looks its bookmark up by the
# incoming fileName, so canonicalising or resolving the path first would miss
# it.  Outside the sandbox (Windows, Linux, the unsigned direct download, a
# development run) nothing here is used and file I/O is the plain Python it
# always was.  Qt's bookmark store persists across launches, which is what
# keeps "reopen last file" working in the Store build.
#
# The rule reaches further than the two I/O calls, and both extensions were
# bugs in the shipped 2026.086:
#
#   * **The key has to be *kept*, not just used once.**  current_path is stored
#     in its Path()-normalised form, so a file opened with the exact string and
#     saved with the normalised one opens fine and can then never be written.
#     _grant_path holds the spelling the grant is under; _io_path() is what
#     every sandboxed write goes through.
#   * **Handing a path to another process needs the access *live*.**
#     QDesktopServices.openUrl does not go through a file engine at all — it
#     asks LaunchServices, which checks this process's own access first, and
#     Qt is holding the grant dormant as a bookmark.  _sandbox_open_externally
#     opens the file through QFile to wake the grant and keeps the handle open
#     across the call.

_macos_sandbox_state: Optional[bool] = None


def _macos_is_sandboxed() -> bool:
    """True when running inside a macOS App Sandbox container.

    Asks the OS via sandbox_check(getpid(), NULL, 0), the supported probe.
    The APP_SANDBOX_CONTAINER_ID environment variable is only a fallback: it
    is present under a Terminal launch but absent under LaunchServices — a
    double-click, which is how every Store user launches — so keying off it
    alone silently disabled all of this for exactly the people it exists for.
    (expanduser("~") is not a valid probe either: the sandbox redirects HOME
    into the container, so the value looks ordinary from in here.)
    """
    global _macos_sandbox_state
    if _macos_sandbox_state is not None:
        return _macos_sandbox_state
    if sys.platform != "darwin":
        _macos_sandbox_state = False
        return False
    try:
        libsandbox = ctypes.CDLL("/usr/lib/system/libsystem_sandbox.dylib")
        libsandbox.sandbox_check.restype = ctypes.c_int
        libsandbox.sandbox_check.argtypes = [
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
        ]
        # With a NULL operation this returns nonzero iff the process is inside
        # a sandbox, independent of how it was launched.
        _macos_sandbox_state = bool(libsandbox.sandbox_check(os.getpid(), None, 0))
    except Exception:
        _macos_sandbox_state = bool(os.environ.get("APP_SANDBOX_CONTAINER_ID"))
    return _macos_sandbox_state


# Inside the sandbox HOME is redirected into the app container, so Path.home()
# is ~/Library/Containers/<id>/Data.  That is the right place for app state and
# the wrong place for anything a person is meant to find, which is why the
# helpers below exist and are deliberately used in different places.

_CONTAINER_PATH_MARKER = "/Library/Containers/"


def _macos_real_home() -> Path:
    """The user's actual home directory, not the sandbox container.

    The passwd database is not redirected by the sandbox, so getpwuid is the
    way back to the real path when HOME has been rewritten.
    """
    if sys.platform == "darwin":
        try:
            import pwd
            real = pwd.getpwuid(os.getuid()).pw_dir
            if real:
                return Path(real)
        except Exception:
            pass
    return Path.home()


def _is_container_path(path) -> bool:
    """True for a path inside a macOS app container."""
    try:
        return _CONTAINER_PATH_MARKER in str(path)
    except Exception:
        return False


def _default_start_directory() -> Path:
    """Where the Open and Save panels should start.

    Seeded from Path.home() this used to be the container root in the Store
    build: a folder the user does not recognise, and where a file they saved
    effectively disappeared.  Point at their real Documents instead.  The panel
    can still navigate anywhere, and Powerbox grants whatever they actually
    pick, so this only decides where they land first.

    Metadata reads are permitted in the sandbox even without a grant, so the
    is_dir() probe here does not need one.

    Only the sandboxed build changes: Windows, Linux and the direct macOS
    download keep the plain Path.home() they have always started from, where
    it means what the user expects.
    """
    if not _macos_is_sandboxed():
        return Path.home()
    home = _macos_real_home()
    documents = home / "Documents"
    try:
        if documents.is_dir():
            return documents
    except OSError:
        pass
    return home


# Opt-in diagnostics for the sandboxed I/O path.
#
# Every build that can exercise this code end to end is signed on someone
# else's machine — reproducing it locally needs an Apple developer identity (a
# plain Developer ID or Apple Development signature is enough; the 2026-08-23
# diagnostic run established that Powerbox does vend grants to such a build,
# no provisioning profile required).  Until such an identity is available
# here, this log is how a signed run elsewhere reports what actually happened.
#
# With NEIGHT_SANDBOX_DIAG set, the file-open and save paths narrate
# themselves into a log inside the app container.  Unset — which is every
# user's build — nothing is written and nothing is read from disk; the whole
# cost is an environment lookup.
_sandbox_diag_header_written = False


def _sandbox_diag_enabled() -> bool:
    return bool(os.environ.get("NEIGHT_SANDBOX_DIAG"))


def _sandbox_diag(message: str) -> None:
    """Append one timestamped line to the sandbox diagnostics log.

    Best-effort and silent on failure: a diagnostic that can break the thing it
    is diagnosing is worse than no diagnostic.  Inside the sandbox Path.home()
    is the container, so this lands somewhere writable without any grant.
    """
    global _sandbox_diag_header_written
    if not _sandbox_diag_enabled():
        return
    try:
        target = (
            Path.home() / "Library" / "Application Support" / "Neight"
            / "sandbox-diagnostics.log"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as handle:
            if not _sandbox_diag_header_written:
                # Identify the build in the log itself: the file is read by
                # someone who was not at the keyboard when it was written.
                _sandbox_diag_header_written = True
                handle.write(
                    f"\n=== Neight {VERSION} — {datetime.now():%Y-%m-%d %H:%M:%S} — "
                    f"sandboxed={_macos_is_sandboxed()} "
                    f"container={os.environ.get('APP_SANDBOX_CONTAINER_ID')!r} ===\n"
                )
            handle.write(f"{datetime.now():%H:%M:%S.%f}"[:-3] + f"  {message}\n")
    except Exception:
        pass


# ----------------------------------------------------------
# Telling a refusal apart from an accident
# ----------------------------------------------------------
# This reads like a detail and was the whole bug.  The write path decided "the
# sandbox has withdrawn this grant" by comparing QFile.error() with
# QFileDevice::PermissionsError -- and that comparison can never be true.  Qt's
# FileError names the *operation* that failed, not the reason: a denied open()
# is OpenError whatever errno sits behind it.  Verified directly against Qt 6 on
# macOS, both ways a write can be refused:
#
#     chmod 400      -> EACCES -> QFile.error() == OpenError, 'Permission denied'
#     chflags uchg   -> EPERM  -> QFile.error() == OpenError, 'Operation not permitted'
#
# EPERM is the errno a sandbox denial returns (the same fact that stops
# QSaveFile's setDirectWriteFallback firing, noted in _sandbox_write_text).
# Python's own open() raises PermissionError for both, carrying the errno.
#
# What that cost in the field, from one user's logs: 24 of 24 autosave failures
# arrived as a plain OSError, so neither _report_save_failure nor
# _on_autosave_failure ever took its "withdrawn grant" branch, and the only
# recovery that works was never offered.  Hence: classify by errno, never by
# Qt's enum.
_DENIED_ERRNOS = frozenset((errno.EACCES, errno.EPERM))

# Windows reports a file briefly held open by a sync client, the search indexer
# or an antivirus scanner as ERROR_ACCESS_DENIED (5), ERROR_SHARING_VIOLATION
# (32) or ERROR_LOCK_VIOLATION (33).  Those are worth another go a moment
# later; nothing in Neight used to try twice, so one unlucky millisecond was a
# reported save failure.  That is the Windows half of this change.
_WINDOWS_BUSY_WINERRORS = frozenset((5, 32, 33))
_TRANSIENT_ERRNOS = frozenset((errno.EBUSY, errno.EAGAIN, errno.EINTR, errno.ETXTBSY))


def _is_denied(exc: BaseException) -> bool:
    """True when the system refused permission to write.

    True on Windows too, which is what gets a read-only file or one held open
    by another program its own message back ("may be read-only, or open in
    another program") instead of a bare errno -- the point of the 2026.087
    fix.  What that release actually had to undo was treating such a failure as
    *the macOS sandbox withdrawing a grant*, and that is a separate question:
    every caller that acts on a withdrawn grant asks _macos_is_sandboxed() as
    well, and the sandboxed write path this feeds is macOS-only to begin with.

    Transience is also a separate question -- a Windows sharing violation is
    worth retrying and a read-only file is not, which is _is_transient's job.
    """
    if isinstance(exc, PermissionError):
        return True
    if getattr(exc, "winerror", None) in _WINDOWS_BUSY_WINERRORS:
        return True
    return getattr(exc, "errno", None) in _DENIED_ERRNOS


def _is_transient(exc: BaseException) -> bool:
    """True when the identical operation is likely to succeed shortly.

    A macOS sandbox denial is pointedly *not* transient: across 30 recorded
    episodes a grant that had been refused once never worked again, so waiting
    on one only delays the recovery that does work.
    """
    if getattr(exc, "errno", None) in _TRANSIENT_ERRNOS:
        return True
    # Keyed on the attribute rather than on sys.platform: winerror only exists
    # on exceptions Windows raised, so the two are equivalent in production,
    # and this way the behaviour can be tested from any machine -- which
    # matters for a retry that only ever runs on the platform the person
    # fixing it is least likely to be sitting at.
    return getattr(exc, "winerror", None) in _WINDOWS_BUSY_WINERRORS


def _retry_briefly(operation, *, attempts: int = 6, first_delay: float = 0.05,
                   on_retry=None):
    """Run ``operation``, trying again while it fails for a passing reason.

    Delays double from ``first_delay`` with a little jitter, so six attempts
    span roughly a second and a half: long enough to outlast an antivirus scan
    or a sync client's handle, short enough that a manual save still feels
    immediate.  Anything that is not transient is re-raised at once -- there is
    no sense sleeping on a full disk or on a withdrawn grant.

    ``on_retry(attempt, exc)`` is called before each wait, for the log.
    """
    delay = first_delay
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except OSError as exc:
            if attempt == attempts or not _is_transient(exc):
                raise
            if on_retry is not None:
                try:
                    on_retry(attempt, exc)
                except Exception:
                    pass
            time.sleep(delay * (1.0 + random.random() * 0.25))
            delay *= 2


# Where a retried write reports itself.  The module-level writers cannot reach
# a window, and a retry that leaves no trace is how a filesystem that is slowly
# going wrong stays invisible until it loses something -- so the window installs
# its own logger here at startup and the note lands in the always-on autosave
# log, next to the saves it explains.
_retry_logger = None


def _set_retry_logger(hook) -> None:
    global _retry_logger
    _retry_logger = hook


def _retry_note(attempt: int, exc: BaseException) -> None:
    """Record that a write is being tried again."""
    message = f"RETRY: attempt {attempt} hit {exc!r}; waiting, then trying again"
    _sandbox_diag(message)
    hook = _retry_logger
    if hook is not None:
        try:
            hook(message)
        except Exception:
            pass


def _sandbox_read_bytes(path) -> bytes:
    """Read a user-picked file through Qt so its sandbox grant applies.

    Only for the sandboxed macOS build; callers gate on _macos_is_sandboxed().
    ``path`` must be the string the file dialog (or QFileOpenEvent) returned,
    untouched — Qt's security-scoped file engine looks its bookmark up by the
    incoming fileName, and a resolved or canonicalised variant misses it.

    Raises PermissionError when Qt reports the open was denied, OSError for
    anything else, both carrying Qt's own errorString().
    """
    qfile = QFile(str(path))
    if not qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        error = qfile.errorString()
        _sandbox_diag(f"read: QFile open FAILED for {path} ({error})")
        if qfile.error() == QFile.FileError.PermissionsError:
            raise PermissionError(1, error, str(path))
        raise OSError(f"{error}: {path}")
    try:
        raw = bytes(qfile.readAll().data())
    finally:
        qfile.close()
    _sandbox_diag(f"read: QFile ok for {path} ({len(raw)} bytes)")
    return raw


def _qt_access_lost(path) -> bool:
    """True when Qt can no longer even open ``path`` for reading.

    This exists to classify a write that failed *after* a successful open.  Qt
    reports which operation failed and not why, and inside the sandbox a POSIX
    probe is worthless -- plain open() is denied for a perfectly writable file
    whenever Qt is the one holding the grant, which is the premise of this
    whole section.  So the question has to be asked through the same engine the
    write went through: can this process still open the file at all?
    """
    # A file that has been deleted or renamed underneath us cannot be opened
    # either, and reporting that as "macOS withheld permission" would send the
    # user looking for a permission problem that does not exist.  Metadata
    # reads need no grant in the sandbox, so this question is always answerable.
    if not QFileInfo(str(path)).exists():
        return False
    probe = QFile(str(path))
    if probe.open(QIODevice.OpenModeFlag.ReadOnly):
        probe.close()
        return False
    return True


def _sandbox_try_revive(revive, path) -> bool:
    """Give ``revive`` one chance to restore access, never raising.

    A recovery attempt that throws must not replace the save failure it was
    meant to fix: the caller still has an honest exception to report, and a
    broken recovery path belongs in the log as a bug to find, not on screen as
    a crash.
    """
    try:
        restored = bool(revive())
    except Exception as exc:
        _sandbox_diag(f"save: revive raised for {path} ({exc!r})")
        return False
    _sandbox_diag(
        f"save: revive {'restored access' if restored else 'could not help'} for {path}"
    )
    return restored


def _sandbox_write_text(path, text: str, should_commit=None, route=None,
                        revive=None) -> bool:
    """Write a user file through Qt so its sandbox grant applies.

    The sandboxed counterpart of _atomic_write_text, with the same contract:
    returns True when committed, False when ``should_commit`` withdrew the
    write, raises on failure.

    ``path`` must be the string the file dialog returned, untouched — Qt's
    security-scoped file engine looks its bookmark up by the incoming
    fileName, and a resolved or canonicalised variant misses it.

    **Not QSaveFile, deliberately.**  QSaveFile cannot work inside the App
    Sandbox, for two compounding reasons in Qt's own qsavefile.cpp:

      * It writes to a temp file beside the target, created through a
        QTemporaryFileEngine it constructs *directly* — bypassing
        QAbstractFileEngine::create(), so the security-scoped engine is never
        consulted and could not redirect it anyway.  The panel's grant covers
        the chosen file, not its directory, so that creation is denied.
      * setDirectWriteFallback(True) is the documented escape hatch, and it
        does reach the engine handler, but Qt guards it on `errno == EACCES`.
        macOS sandbox denials return EPERM, so the fallback never fires.

    QFile has neither problem: QFilePrivate::engine() goes through
    QAbstractFileEngine::create(fileName), which iterates registered handlers.
    That is why the read path works, and this is the same door.  It is what
    QSaveFile's own openDirectly() would have done had it been reached.

    **This write is not atomic**, and cannot be: the sandbox forbids the
    sibling-temp-then-rename pattern _atomic_write_text relies on.  A crash
    mid-write can leave the file truncated.  Consequently ``should_commit`` is
    consulted once, immediately before the destructive open — after that there
    is nothing left to withdraw.

    Unlike _atomic_write_text this does not create the parent directory: every
    caller here writes to a path a panel handed back, whose directory exists.

    UTF-8, no newline translation — identical bytes to what _atomic_write_text
    produces on macOS, where newline=None translates nothing.

    ``route`` is an optional list the chosen door is appended to -- "qfile",
    "qfile-revived", "python-fallback", "superseded", or "denied (...)".
    Callers own the list, so nothing is shared between the UI thread and the
    autosave worker; it exists so a save failure in the field can be told apart
    from a bookmark that resolved but a write that failed for an ordinary
    reason.

    ``revive``, when given, is called once if the write is refused and may try
    to restore this process's access to ``path`` -- by resolving Neight's own
    security-scoped bookmark, which needs no panel and no user present.  It
    returns True when it believes access is back, and the write is attempted
    once more.  This is what makes a denial recoverable without interrupting
    anybody; see _SandboxGrants.

    A refusal raises PermissionError and anything else raises OSError, decided
    by errno and never by Qt's FileError -- see the section comment above
    _DENIED_ERRNOS for why that distinction is the entire bug this fixes.
    """
    def _route(name: str) -> None:
        if route is not None:
            route.append(name)

    if should_commit is not None and not should_commit():
        _route("superseded")
        return False

    payload = text.encode("utf-8")
    revived = False

    while True:
        qfile = QFile(str(path))
        mode = QIODevice.OpenModeFlag.WriteOnly | QIODevice.OpenModeFlag.Truncate
        if not qfile.open(mode):
            error = qfile.errorString()
            _sandbox_diag(f"save: QFile open FAILED for {path} ({error})")
            # A file delivered by Finder "Open With" carries a process-wide
            # grant that POSIX open() honours directly, without any bookmark
            # for Qt's engine to redeem.  Costs nothing when the Qt path works
            # -- and its exception is the only thing in reach that carries an
            # errno, so it is also how the refusal gets classified.
            try:
                with open(str(path), "w", encoding="utf-8", newline="") as handle:
                    handle.write(text)
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                _sandbox_diag(f"save: python fallback FAILED for {path} ({exc})")
                if _is_denied(exc) and revive is not None and not revived:
                    revived = True
                    if _sandbox_try_revive(revive, path):
                        continue
                _route(f"denied ({error})")
                if _is_denied(exc):
                    raise PermissionError(exc.errno or errno.EPERM, error, str(path))
                raise OSError(f"{error}: {path}")
            _sandbox_diag(f"save: python fallback ok for {path} ({len(payload)} bytes)")
            _route("python-fallback")
            return True

        # The open succeeded, so a failure from here on cannot be classified by
        # the fallback's errno.  Record which stage failed, let the handle
        # close, and only then ask the engine whether any access survives --
        # the probe is meaningless while this process still holds the file open.
        stage = ""
        error = ""
        try:
            offset = 0
            while offset < len(payload):
                # QIODevice.write can be short; the loop almost always runs once.
                written = qfile.write(payload[offset:])
                if written <= 0:
                    stage, error = "write", qfile.errorString()
                    break
                offset += written
            if not stage and not qfile.flush():
                stage, error = "flush", qfile.errorString()
        finally:
            # close() flushes but swallows the error, so the check below is the
            # one that can see a write that failed on the way out.
            qfile.close()
        if not stage and qfile.error() != QFile.FileError.NoError:
            stage, error = "close", qfile.errorString()

        if stage:
            _sandbox_diag(f"save: QFile {stage} FAILED for {path} ({error})")
            if _qt_access_lost(path):
                if revive is not None and not revived:
                    revived = True
                    if _sandbox_try_revive(revive, path):
                        continue
                _route(f"denied ({error})")
                raise PermissionError(errno.EPERM, error, str(path))
            raise OSError(f"{error}: {path}")

        _sandbox_diag(f"save: QFile ok for {path} ({len(payload)} bytes)")
        _route("qfile-revived" if revived else "qfile")
        return True


# Handles kept alive across an external open; see _sandbox_open_externally.
_sandbox_external_open_handles: list = []


def _sandbox_open_externally(path) -> bool:
    """Hand a user file to its default application.

    QDesktopServices.openUrl does not go through a file engine -- it passes the
    URL to LaunchServices, which checks whether *this* process may read the
    file before it will hand it to another app.  Inside the sandbox Qt is
    holding the panel's grant as a dormant bookmark, so the process has no live
    access and macOS refuses with its own alert ("The application Neight does
    not have permission to open ...").  openUrl still returns True, so the
    failure is invisible to the caller.

    Opening the file through QFile first solves both halves: it makes Qt's
    security-scoped engine resolve its bookmark and *start* the access, so the
    grant is live for LaunchServices, and a failed open is a reliable signal
    that no grant exists -- in which case openUrl is never called and Neight
    reports the problem itself instead of letting macOS do it.

    ``path`` must be the string the file dialog returned, untouched: Qt looks
    its bookmark up by the incoming fileName, so a resolved or canonicalised
    variant misses it.

    Off the sandbox this is the plain openUrl it has always been.
    """
    url = QUrl.fromLocalFile(str(path))
    if not _macos_is_sandboxed():
        return QDesktopServices.openUrl(url)

    qfile = QFile(str(path))
    if not qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        _sandbox_diag(f"open-external: QFile open FAILED for {path} ({qfile.errorString()})")
        return False

    # Registered before the call, not after: the handle has to be alive *during*
    # openUrl, and this way it still is if openUrl raises.  Deliberately not
    # closed on the way out either -- Qt may dispatch the open asynchronously,
    # and closing stops the scoped access, which would race LaunchServices'
    # permission check.  A read-only handle held for ten seconds costs nothing.
    _sandbox_external_open_handles.append(qfile)

    def _release():
        qfile.close()
        try:
            _sandbox_external_open_handles.remove(qfile)
        except ValueError:
            pass

    QTimer.singleShot(10_000, _release)
    opened = QDesktopServices.openUrl(url)
    _sandbox_diag(f"open-external: openUrl returned {opened} for {path}")
    return opened


# ----------------------------------------------------------
# macOS App Sandbox — keeping access alive, and making it durable
# ----------------------------------------------------------
# The section above gets a user's file open.  Keeping it writable turned out to
# be a separate problem, and this is it.
#
# What one user's logs showed across three months and 631 recorded sandboxed
# writes (584 fine, 47 refused):
#
#   * Every refusal was a file under ~/Library/CloudStorage -- OneDrive or
#     Dropbox.  Not one of the 72 writes to ordinary local folders was ever
#     refused.
#   * When a grant died it had served exactly one write.  Thirty episodes,
#     thirty times exactly one, a median of 109 seconds after that write.
#   * It never came back on its own.  In thirty episodes, not one later write
#     on the same grant succeeded; only re-picking the file through a panel
#     helped.  Retrying on a timer -- the obvious fix -- would have failed
#     thirty times out of thirty.
#   * The file was not being replaced underneath us: an inode probe in the same
#     OneDrive folder held its identity across the sync that follows a write.
#
# So it is the access check that fails, not the file.  Those folders are File
# Provider volumes, and once the provider has reconciled an item the bookmark
# Qt holds no longer resolves for it.  Qt's security-scoped file engine
# resolves, starts access, performs one operation and stops again -- on every
# single write -- so the first save after a sync is the one that gets EPERM.
#
# Two things follow, and both live here:
#
#   * **Keep the access live.**  While a QFile is open, Qt has started the
#     scoped access and this process holds it, so a write that never has to
#     re-resolve a bookmark cannot be refused for failing to.  Neight already
#     depends on exactly this to hand a file to LaunchServices
#     (_sandbox_open_externally), where it fixed a real, reported failure.  So
#     every open document keeps one read-only handle open for as long as it is
#     open: an *access pin*.  Read-only on purpose -- it costs nothing, it
#     keeps the grant awake, and it does not make the sync client treat the
#     file as busy the way a held write handle would.
#
#   * **Make the access durable.**  A pin dies with the process, and Qt's
#     bookmark store is not something Neight can inspect or repair.  A folder
#     the user picks once, remembered as Neight's *own* app-scoped
#     security-scoped bookmark, outlives both: it covers every file inside it,
#     including ones the provider has re-identified and ones that do not exist
#     yet, and it brings back write-temp-then-rename -- so saves in that folder
#     become atomic again, which the sandbox otherwise forbids.
#
# The 2026.086 attempt at the second half failed for one reason: it tried to
# mint a bookmark with no live access, because Qt had already consumed the
# panel's grant.  Here a folder is minted the instant the panel returns, and a
# file while its pin holds access open -- the window that attempt never had.
#
# None of this is reachable off the sandboxed build: every entry point returns
# a benign default on Windows, Linux and the direct macOS download.

_CF_PATH_STYLE_POSIX = 0
_CF_STRING_ENCODING_UTF8 = 0x08000100
# CFURLBookmarkCreationOptions and CFURLBookmarkResolutionOptions, from CFURL.h.
_CF_BOOKMARK_CREATE_SECURITY_SCOPE = 1 << 11
_CF_BOOKMARK_RESOLVE_WITHOUT_UI = 1 << 8
_CF_BOOKMARK_RESOLVE_WITHOUT_MOUNTING = 1 << 9
_CF_BOOKMARK_RESOLVE_SECURITY_SCOPE = 1 << 10

_cf_library = None


def _cf():
    """CoreFoundation with the CFURL bookmark calls declared, or None.

    ctypes rather than a new dependency, in the style _macos_default_handler
    already established here.  Declared once and cached.  Any failure means
    "no durable grants" and never a crash: every caller treats None as "fall
    back to whatever Qt can do on its own".
    """
    global _cf_library
    if _cf_library is None:
        if sys.platform != "darwin":
            _cf_library = False
            return None
        try:
            cf = ctypes.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
            cf.CFRelease.argtypes = [ctypes.c_void_p]
            cf.CFRelease.restype = None
            cf.CFStringCreateWithCString.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
            cf.CFStringCreateWithCString.restype = ctypes.c_void_p
            cf.CFStringGetCString.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
            cf.CFStringGetCString.restype = ctypes.c_ubyte
            cf.CFURLCreateWithFileSystemPath.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long, ctypes.c_ubyte]
            cf.CFURLCreateWithFileSystemPath.restype = ctypes.c_void_p
            cf.CFURLCopyFileSystemPath.argtypes = [ctypes.c_void_p, ctypes.c_long]
            cf.CFURLCopyFileSystemPath.restype = ctypes.c_void_p
            cf.CFURLCreateBookmarkData.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            cf.CFURLCreateBookmarkData.restype = ctypes.c_void_p
            cf.CFURLCreateByResolvingBookmarkData.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_ubyte),
                ctypes.POINTER(ctypes.c_void_p)]
            cf.CFURLCreateByResolvingBookmarkData.restype = ctypes.c_void_p
            cf.CFURLStartAccessingSecurityScopedResource.argtypes = [ctypes.c_void_p]
            cf.CFURLStartAccessingSecurityScopedResource.restype = ctypes.c_ubyte
            cf.CFURLStopAccessingSecurityScopedResource.argtypes = [ctypes.c_void_p]
            cf.CFURLStopAccessingSecurityScopedResource.restype = None
            cf.CFDataCreate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long]
            cf.CFDataCreate.restype = ctypes.c_void_p
            cf.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
            cf.CFDataGetBytePtr.restype = ctypes.c_void_p
            cf.CFDataGetLength.argtypes = [ctypes.c_void_p]
            cf.CFDataGetLength.restype = ctypes.c_long
            _cf_library = cf
        except Exception as exc:
            _sandbox_diag(f"grants: CoreFoundation unavailable ({exc!r})")
            _cf_library = False
    return _cf_library or None


def _cf_make_url(path, is_directory: bool):
    """A CFURLRef for ``path``, or None.  The caller releases it."""
    cf = _cf()
    if cf is None:
        return None
    text = None
    try:
        text = cf.CFStringCreateWithCString(
            None, str(path).encode("utf-8"), _CF_STRING_ENCODING_UTF8)
        if not text:
            return None
        return cf.CFURLCreateWithFileSystemPath(
            None, ctypes.c_void_p(text), _CF_PATH_STYLE_POSIX,
            ctypes.c_ubyte(1 if is_directory else 0))
    except Exception:
        return None
    finally:
        if text:
            try:
                cf.CFRelease(ctypes.c_void_p(text))
            except Exception:
                pass


def _cf_url_path(url) -> Optional[str]:
    """The POSIX path a CFURLRef points at."""
    cf = _cf()
    if cf is None or not url:
        return None
    text = None
    try:
        text = cf.CFURLCopyFileSystemPath(ctypes.c_void_p(url), _CF_PATH_STYLE_POSIX)
        if not text:
            return None
        buffer = ctypes.create_string_buffer(4096)
        if not cf.CFStringGetCString(
                ctypes.c_void_p(text), buffer, len(buffer), _CF_STRING_ENCODING_UTF8):
            return None
        return buffer.value.decode("utf-8", "replace")
    except Exception:
        return None
    finally:
        if text:
            try:
                cf.CFRelease(ctypes.c_void_p(text))
            except Exception:
                pass


def _macos_bookmark_create(path, is_directory: bool) -> Optional[bytes]:
    """Mint an app-scoped security-scoped bookmark for ``path``.

    Requires this process to have live access to ``path`` right now -- which
    is the one condition the 2026.086 attempt could not meet.  Returns the
    bookmark bytes, or None when macOS will not vend one (no access, no
    entitlement, not sandboxed, or an unsigned build).
    """
    cf = _cf()
    if cf is None:
        return None
    url = _cf_make_url(path, is_directory)
    if not url:
        return None
    error = ctypes.c_void_p()
    data = None
    try:
        data = cf.CFURLCreateBookmarkData(
            None, ctypes.c_void_p(url), _CF_BOOKMARK_CREATE_SECURITY_SCOPE,
            None, None, ctypes.byref(error))
        if not data:
            _sandbox_diag(f"grants: no bookmark vended for {path}")
            return None
        length = cf.CFDataGetLength(ctypes.c_void_p(data))
        pointer = cf.CFDataGetBytePtr(ctypes.c_void_p(data))
        if not pointer or length <= 0:
            return None
        return ctypes.string_at(pointer, length)
    except Exception as exc:
        _sandbox_diag(f"grants: bookmark creation raised for {path} ({exc!r})")
        return None
    finally:
        for ref in (data, error.value, url):
            if ref:
                try:
                    cf.CFRelease(ctypes.c_void_p(ref))
                except Exception:
                    pass


class _ScopedAccess:
    """A resolved security-scoped URL whose access has been started.

    Access must be started on the URL the bookmark *resolved to*.  A URL built
    afresh from the same path string is a different object as far as
    CFURLStartAccessingSecurityScopedResource is concerned, and starting access
    on one of those quietly does nothing at all -- which is the kind of failure
    that looks like it works.  So the CFURLRef is held here for exactly as long
    as the access is meant to last, and that is why this is an object rather
    than a function.
    """

    def __init__(self, url, path: str, stale: bool):
        self._url = url
        self.path = path
        self.stale = stale
        self.started = False

    def start(self) -> bool:
        cf = _cf()
        if cf is None or not self._url or self.started:
            return self.started
        try:
            self.started = bool(cf.CFURLStartAccessingSecurityScopedResource(
                ctypes.c_void_p(self._url)))
        except Exception:
            self.started = False
        return self.started

    def stop(self) -> None:
        cf = _cf()
        if cf is None or not self._url:
            return
        try:
            if self.started:
                cf.CFURLStopAccessingSecurityScopedResource(ctypes.c_void_p(self._url))
            cf.CFRelease(ctypes.c_void_p(self._url))
        except Exception:
            pass
        self.started = False
        self._url = None


def _macos_bookmark_resolve(bookmark: bytes) -> Optional[_ScopedAccess]:
    """Resolve a stored bookmark back into a startable scoped URL."""
    cf = _cf()
    if cf is None or not bookmark:
        return None
    data = None
    error = ctypes.c_void_p()
    stale = ctypes.c_ubyte(0)
    try:
        data = cf.CFDataCreate(None, bookmark, len(bookmark))
        if not data:
            return None
        url = cf.CFURLCreateByResolvingBookmarkData(
            None, ctypes.c_void_p(data),
            _CF_BOOKMARK_RESOLVE_SECURITY_SCOPE | _CF_BOOKMARK_RESOLVE_WITHOUT_UI
            | _CF_BOOKMARK_RESOLVE_WITHOUT_MOUNTING,
            None, None, ctypes.byref(stale), ctypes.byref(error))
        if not url:
            return None
        return _ScopedAccess(url, _cf_url_path(url) or "", bool(stale.value))
    except Exception as exc:
        _sandbox_diag(f"grants: bookmark resolution raised ({exc!r})")
        return None
    finally:
        for ref in (data, error.value):
            if ref:
                try:
                    cf.CFRelease(ctypes.c_void_p(ref))
                except Exception:
                    pass


def _is_within(child, parent) -> bool:
    """True when ``child`` is ``parent`` itself or sits inside it.

    Compared on normalised strings with a separator guard, so /Users/x/Docs
    does not appear to contain /Users/x/Documents.
    """
    try:
        parent_text = os.path.normpath(str(parent))
        child_text = os.path.normpath(str(child))
    except Exception:
        return False
    if child_text == parent_text:
        return True
    return child_text.startswith(parent_text.rstrip(os.sep) + os.sep)


class _SandboxGrants:
    """Neight's own record of what it may write, and for how long.

    Three kinds of access, in the order the writer prefers them:

      1. **A folder the user granted.**  Durable across launches, covers files
         that do not exist yet, and -- because the directory itself is
         writable -- lets the save go back to write-temp-then-rename, so it is
         atomic again.  This is the only kind that makes the failure
         structurally impossible rather than merely unlikely.
      2. **An access pin.**  One read-only handle held open for as long as a
         document is open, which keeps Qt's scoped access live so no save has
         to re-resolve a bookmark.  Lasts for the session.
      3. **Neight's own file bookmark**, minted while a pin held access.  Does
         not help while access is healthy; it is what a refused write is
         answered with, since resolving it needs no panel and nobody present.

    The store lives beside the settings file rather than inside it: one file
    per bookmark set, written atomically, and never entangled with the
    cross-process settings merge.  Off the sandbox every method here is inert.

    **Threads.**  pin/unpin and the folder calls run on the UI thread;
    revive_file can also run on the autosave worker, since that is where a
    refused background write discovers it needs repairing.  So a pin and a
    revival genuinely can overlap -- DocumentSaver serialises the *writes*, not
    the bookkeeping around them -- and the two things that overlap tolerate it:
    the containers are plain CPython dicts and are copied before being
    iterated, and _save() goes through _atomic_write_text, whose temp name is
    unique per call, so two writers cannot destroy each other's file and the
    later rename simply wins.
    """

    _MAX_REMEMBERED_FILES = 64

    def __init__(self):
        self._store_factory = None
        self._logger = None
        self._folders: list = []        # [{path, bookmark, access, verified, note}]
        self._files: dict = {}          # grant path -> {bookmark, seen}
        self._pins: dict = {}           # grant path -> open QFile
        self._revivals: dict = {}       # grant path -> _ScopedAccess
        self._loaded = False

    # -- plumbing ----------------------------------------------------------
    def attach(self, store_factory, logger=None) -> None:
        """Point the registry at its file and at the window's log.

        ``store_factory`` is called only when there is something to read or
        write, never at startup: resolving it creates the app data folder, and
        a build that has no use for any of this -- every build but the
        sandboxed one -- should not leave a folder behind in the user's
        Documents just for having launched.
        """
        self._store_factory = store_factory
        self._logger = logger

    def _store_path(self) -> Optional[Path]:
        if self._store_factory is None:
            return None
        try:
            return Path(self._store_factory())
        except Exception as exc:
            self._log(f"GRANTS: store location unavailable ({exc!r})")
            return None

    def _log(self, message: str) -> None:
        _sandbox_diag(message)
        if self._logger is not None:
            try:
                self._logger(message)
            except Exception:
                pass

    def active(self) -> bool:
        return _macos_is_sandboxed()

    def load(self) -> None:
        """Read the store and bring every remembered folder back to life."""
        if self._loaded or not self.active():
            return
        store = self._store_path()
        if store is None:
            return
        self._loaded = True
        try:
            raw = json.loads(store.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except Exception as exc:
            self._log(f"GRANTS: store unreadable ({exc!r})")
            return
        for entry in raw.get("folders", []) if isinstance(raw, dict) else []:
            try:
                path = entry["path"]
                bookmark = base64.b64decode(entry["bookmark"])
            except Exception:
                continue
            self._folders.append(
                {"path": path, "bookmark": bookmark, "access": None,
                 "verified": False, "note": "not activated yet"})
        for entry in raw.get("files", []) if isinstance(raw, dict) else []:
            try:
                self._files[entry["path"]] = {
                    "bookmark": base64.b64decode(entry["bookmark"]),
                    "seen": float(entry.get("seen", 0.0)),
                }
            except Exception:
                continue
        self.activate_folders()

    def _save(self) -> None:
        store = self._store_path()
        if store is None:
            return
        # Keep only the most recently useful file bookmarks: one per file ever
        # opened would grow without limit, and an old one is worth little.
        # Copied before sorting: revive_file can run on the autosave worker
        # while the UI thread pins a newly opened file, and iterating the live
        # dictionary would then raise out of a signal handler.
        files = sorted(dict(self._files).items(),
                       key=lambda kv: kv[1]["seen"], reverse=True)
        files = files[: self._MAX_REMEMBERED_FILES]
        self._files = dict(files)
        payload = {
            "folders": [
                {"path": f["path"],
                 "bookmark": base64.b64encode(f["bookmark"]).decode("ascii")}
                for f in self._folders if f.get("bookmark")
            ],
            "files": [
                {"path": path,
                 "bookmark": base64.b64encode(info["bookmark"]).decode("ascii"),
                 "seen": info["seen"]}
                for path, info in files
            ],
        }
        try:
            _atomic_write_text(store, json.dumps(payload, indent=2))
        except Exception as exc:
            self._log(f"GRANTS: store could not be written ({exc!r})")

    # -- folders -----------------------------------------------------------
    def activate_folders(self) -> None:
        """Resolve and start access for every remembered folder.

        Each one is then *proved* by creating and removing a probe file.  A
        bookmark that resolves but does not actually permit a write would
        otherwise send every save down the atomic path and fail it -- worse
        than never having had the folder at all.
        """
        if not self.active():
            return
        for folder in self._folders:
            if folder.get("verified"):
                continue
            # A previous attempt may have resolved and started an access that
            # then failed the write probe.  Overwriting the field would leak
            # both the started scoped access -- macOS caps how many a process
            # may hold -- and the CFURL behind it.
            self._drop_access(folder)
            access = _macos_bookmark_resolve(folder["bookmark"])
            if access is None:
                folder["note"] = "bookmark did not resolve"
                self._log(f"GRANTS: folder bookmark did not resolve for {folder['path']!r}")
                continue
            if not access.start():
                folder["note"] = "access could not be started"
                access.stop()
                self._log(f"GRANTS: folder access refused for {folder['path']!r}")
                continue
            folder["access"] = access
            if access.path and access.path != folder["path"]:
                # Bookmarks follow a folder that was renamed or moved, which is
                # the whole point of using one; record where it went.
                self._log(f"GRANTS: folder moved {folder['path']!r} -> {access.path!r}")
                folder["path"] = access.path
            if self._probe_writable(folder["path"]):
                folder["verified"] = True
                folder["note"] = "stale bookmark, refreshed" if access.stale else "live"
                if access.stale:
                    refreshed = _macos_bookmark_create(folder["path"], True)
                    if refreshed:
                        folder["bookmark"] = refreshed
                self._log(f"GRANTS: folder live {folder['path']!r}")
            else:
                folder["note"] = "resolved but not writable"
                self._log(f"GRANTS: folder not writable {folder['path']!r}")

    @staticmethod
    def _drop_access(folder) -> None:
        """Stop and release the scoped access an entry is holding, if any."""
        access = folder.get("access")
        if access is not None:
            access.stop()
        folder["access"] = None

    def _probe_writable(self, folder) -> bool:
        """Can this process create a file in ``folder`` right now?"""
        probe = Path(folder) / f".neight-access-probe-{os.getpid()}"
        try:
            with open(probe, "w", encoding="utf-8") as handle:
                handle.write("")
            return True
        except OSError:
            return False
        finally:
            try:
                probe.unlink()
            except OSError:
                pass

    def remember_folder(self, folder) -> tuple:
        """Record a folder the user has just granted through a panel.

        Called while the grant is live, which is the only moment macOS will
        vend a bookmark for it.  Returns (ok, human-readable reason).
        """
        if not self.active():
            return False, "Folder access is only needed in the Mac App Store build."
        folder = str(Path(folder))
        for existing in self._folders:
            if _is_within(folder, existing["path"]) and existing.get("verified"):
                return True, f"Already covered by {existing['path']}"
        bookmark = _macos_bookmark_create(folder, True)
        if not bookmark:
            self._log(f"GRANTS: macOS would not vend a folder bookmark for {folder!r}")
            return False, ("macOS did not provide a lasting permission for this "
                           "folder. Saving still works for this session.")
        entry = {"path": folder, "bookmark": bookmark, "access": None,
                 "verified": False, "note": "new"}
        # Drop any remembered folder this one now contains, so the list stays
        # the short list of roots the user actually chose -- releasing each
        # one's access rather than just forgetting the object holding it.
        superseded = [f for f in self._folders if _is_within(f["path"], folder)]
        # Its own name: reusing ``entry`` here put the folder being replaced back
        # in the list in place of the one just granted.
        for old in superseded:
            self._drop_access(old)
        self._folders = [f for f in self._folders if not _is_within(f["path"], folder)]
        self._folders.append(entry)
        self.activate_folders()
        self._save()
        if entry.get("verified"):
            return True, "Neight can now always save in this folder."
        return False, (entry.get("note") or "The folder could not be verified.")

    def forget_folder(self, folder) -> None:
        kept = []
        for entry in self._folders:
            if os.path.normpath(entry["path"]) == os.path.normpath(str(folder)):
                self._drop_access(entry)
                continue
            kept.append(entry)
        self._folders = kept
        self._save()

    def folders(self) -> list:
        """The remembered folders, for Settings and Debug Info."""
        return [{"path": f["path"], "verified": bool(f.get("verified")),
                 "note": f.get("note", "")} for f in self._folders]

    def writable_folder_for(self, path) -> Optional[str]:
        """The granted folder that covers ``path``, if one is proven writable.

        Longest match wins, so a specific grant inside a broad one is used.
        """
        if not self.active():
            return None
        best = None
        for folder in self._folders:
            if not folder.get("verified"):
                continue
            if _is_within(path, folder["path"]):
                if best is None or len(folder["path"]) > len(best):
                    best = folder["path"]
        return best

    # -- pins and file bookmarks -------------------------------------------
    def pin(self, grant_path) -> bool:
        """Hold a read-only handle open so Qt's scoped access stays live.

        This is the cheap half of the fix and the one that addresses the
        observed failure directly: every refusal in the logs happened at an
        open(), and a pinned file never has to open from cold again.
        """
        if not self.active() or not grant_path:
            return False
        key = str(grant_path)
        if key in self._pins:
            return True
        handle = QFile(key)
        if not handle.open(QIODevice.OpenModeFlag.ReadOnly):
            self._log(f"GRANTS: could not pin access for {key!r} "
                      f"({handle.errorString()})")
            return False
        self._pins[key] = handle
        # Access is live right now, so this is the moment a durable bookmark
        # for the file itself can be minted -- the one thing a later refusal
        # can be answered with when nobody is at the keyboard.
        if key not in self._files:
            bookmark = _macos_bookmark_create(key, False)
            if bookmark:
                self._files[key] = {"bookmark": bookmark, "seen": time.time()}
                self._save()
        else:
            self._files[key]["seen"] = time.time()
        return True

    def pinned(self, grant_path) -> bool:
        return str(grant_path) in self._pins

    def unpin(self, grant_path) -> None:
        """Release the pin on one file.  A falsy path is simply nothing to do.

        Deliberately not "release everything when called with nothing": the
        callers pass a path that is often None (a document that was never
        saved), and a convenience default there would quietly drop every other
        document's access.
        """
        if not grant_path:
            return
        self._release([str(grant_path)])

    def unpin_all(self) -> None:
        """Release every pin; for shutdown."""
        self._release(list(self._pins))

    def _release(self, keys) -> None:
        for key in keys:
            handle = self._pins.pop(key, None)
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
            access = self._revivals.pop(key, None)
            if access is not None:
                access.stop()

    def revive_file(self, grant_path) -> bool:
        """Try to get this process's access to ``grant_path`` back, silently.

        No panel, no dialog, nobody present: resolve Neight's own bookmark for
        the file and start the access it carries.  This is what turns a refused
        save from "ask the user to re-pick the file" into something the retry
        can simply do again.
        """
        if not self.active() or not grant_path:
            return False
        key = str(grant_path)
        if self.writable_folder_for(key):
            # A granted folder already covers it; the caller's next attempt
            # will go down the atomic path and never touch a file bookmark.
            return True
        info = self._files.get(key)
        if not info:
            return False
        previous = self._revivals.pop(key, None)
        if previous is not None:
            previous.stop()
        access = _macos_bookmark_resolve(info["bookmark"])
        if access is None or not access.start():
            if access is not None:
                access.stop()
            self._log(f"GRANTS: file bookmark could not restore access for {key!r}")
            return False
        self._revivals[key] = access
        info["seen"] = time.time()
        if access.stale:
            refreshed = _macos_bookmark_create(key, False)
            if refreshed:
                info["bookmark"] = refreshed
                self._save()
        self._log(f"GRANTS: access restored from Neight's own bookmark for {key!r}")
        return True

    def describe(self) -> list:
        """Lines for Help > Debug Info."""
        if not self.active():
            return ["Sandbox grants: not applicable to this build"]
        lines = [f"CoreFoundation bookmarks: {'available' if _cf() else 'unavailable'}"]
        if not self._folders:
            lines.append("Writing folders: none granted yet")
        for folder in self._folders:
            state = "live" if folder.get("verified") else "not usable"
            lines.append(f"Writing folder: {folder['path']} — {state}"
                         f"{' (' + folder['note'] + ')' if folder.get('note') else ''}")
        lines.append(f"Remembered file permissions: {len(self._files)}")
        lines.append(f"Access pins held now: {len(self._pins)}")
        return lines


# One registry per process; every window is its own process (see new_window).
_sandbox_grants = _SandboxGrants()


def _write_user_text(path, text: str, *, grant_path=None, should_commit=None,
                     route=None) -> bool:
    """Write ``text`` to a user's file as durably as this platform allows.

    One door for every save in the application, so manual saves, autosaves and
    queued retries cannot drift apart in their behaviour the way they had.
    Strategies, in order:

      1. **A granted folder** (sandboxed macOS only): the directory is
         writable, so this is the ordinary atomic write -- temp file, fsync,
         rename -- and the sandbox's "saves are not atomic" compromise does
         not apply.
      2. **Qt**, for a file whose grant Qt holds, with Neight's own bookmark
         behind it to answer a refusal.  Not atomic; the sandbox forbids
         creating the sibling temp file a rename needs.
      3. **Plain POSIX**, which is every other platform and build, unchanged:
         temp file, fsync, atomic rename, now with the retries that a sync
         client or a virus scanner holding the target for a moment needs.

    ``should_commit`` is honoured by all three: it is consulted as late as the
    strategy allows, so a snapshot a newer save has superseded is dropped
    rather than written over newer bytes.
    """
    def _note(name: str) -> None:
        if route is not None:
            route.append(name)

    target = Path(path)
    if target.is_symlink():
        # The atomic write ends in a rename, which would replace the link itself
        # with a plain file and leave the real document unchanged.
        target = Path(os.path.realpath(target))
    if _macos_is_sandboxed():
        folder = _sandbox_grants.writable_folder_for(target)
        if folder:
            committed = _atomic_write_text(target, text, should_commit=should_commit)
            _note("folder-grant" if committed else "superseded")
            return committed
        io_path = str(grant_path) if grant_path else str(path)
        return _sandbox_write_text(
            io_path, text, should_commit=should_commit, route=route,
            revive=lambda: _sandbox_grants.revive_file(io_path),
        )
    committed = _atomic_write_text(target, text, should_commit=should_commit)
    _note("atomic" if committed else "superseded")
    return committed


def _win_open_default_apps_settings() -> bool:
    """Open the Windows 'Default apps' settings page.

    Windows has blocked programmatic default-handler changes since Windows 8 —
    the HKCU UserChoice value is protected by a hash the OS verifies, and forging
    it is what malware does.  Registering the ProgID (above) is all an app may
    legitimately do; making Neight *the default* is then one click by the user,
    so the honest thing is to take them straight to the page.
    """
    if sys.platform != "win32":
        return False
    # A packaged build can deep-link to its *own* page in Default apps, which
    # lands on the per-extension list instead of the top of an alphabetical one.
    # Unpackaged there is nothing to name, so open the page itself.
    aumid = _win_package_aumid()
    if aumid:
        url = QUrl(f"ms-settings:defaultapps?registeredAUMID={quote_plus(aumid)}")
        if QDesktopServices.openUrl(url):
            return True
    return QDesktopServices.openUrl(QUrl("ms-settings:defaultapps"))


# ---------------------
# Settings persistence
# ---------------------
# Settings keys that describe *this machine or this window* rather than the
# user's portable preferences.  Excluded from exported presets so applying a
# preset from another machine never opens a stale path or resizes the window.
# Defined once and shared by preset export, preset application and repair so the
# lists cannot drift apart.
MACHINE_LOCAL_SETTINGS_KEYS = frozenset({
    "last_opened_file",
    "default_directory",
    "window_size",
    "window_maximized",
})


def _atomic_write_text(
    target: Path,
    text: str,
    *,
    encoding: str = "utf-8",
    newline=None,
    should_commit=None,
) -> bool:
    """Durably replace ``target`` with ``text``.  Returns True when committed.

    Writes to a temp file that is unique per process *and* per call, flushes and
    fsyncs before the atomic rename.  A crash or power loss can therefore never
    leave a half-written file, and two writers aimed at the same target — for
    example a manual save and an autosave inside one window — can never delete
    or replace each other's temp file.

    ``should_commit``, when given, is consulted immediately before the rename and
    aborts the write if it returns False.  Background autosave uses it to drop a
    snapshot that a newer save has already superseded: checking only after the
    write would be too late, since by then the stale bytes are already in place.

    ``newline=None`` keeps Python's default line-ending translation, matching the
    behaviour every existing caller relied on.  Raises on write failure; callers
    decide how to report it.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.{random.randrange(1 << 24):06x}.tmp~")
    # The rename replaces the file, permissions included, so a document its owner
    # had made private came back readable by everyone.  Carry the old mode over,
    # and keep the temp file private until it is set.  Windows permissions are
    # ACLs, inherited from the folder, and are not touched here.
    mode = None
    if os.name == "posix":
        try:
            mode = stat.S_IMODE(target.stat().st_mode)
        except OSError:
            pass
    opener = None if mode is None else (lambda name, flags: os.open(name, flags, 0o600))
    try:
        def _fill() -> None:
            with open(tmp, "w", encoding=encoding, newline=newline, opener=opener) as fh:
                if mode is not None:
                    try:
                        os.fchmod(fh.fileno(), mode)
                    except OSError:
                        pass  # a filesystem without modes must still save
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())

        # Creating the temp file can lose the same race the rename can: a sync
        # client or an antivirus scanner that has just noticed activity in this
        # directory holds a handle across it for a moment.
        _retry_briefly(_fill, on_retry=_retry_note)
        if should_commit is not None and not should_commit():
            tmp.unlink(missing_ok=True)
            return False
        # The rename is the step that had no second chance, and it is where the
        # occasional Windows save failure came from.  os.replace is MoveFileEx
        # there, which refuses outright while any other process holds the
        # target open -- OneDrive uploading the file that was just saved,
        # Defender scanning it, the search indexer reading it.  One unlucky
        # millisecond used to be reported to the user as a failed save; it now
        # costs a few milliseconds of waiting instead.
        _retry_briefly(lambda: os.replace(str(tmp), str(target)), on_retry=_retry_note)
        return True
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class SettingsManager:
    def __init__(self, filename: str = "settings.json", legacy_files: tuple[str, ...] = ("config.json",)):
        # Determine the executable/script directory
        try:
            if getattr(sys, "frozen", False):  # PyInstaller executable
                base_dir = Path(sys.executable).resolve().parent
            else:
                base_dir = Path(__file__).resolve().parent
        except Exception:
            base_dir = Path.cwd()
        
        # Primary path (same folder as executable/script)
        self.primary_path = base_dir / filename
        
        # Fallback path (AppData\Local\Neight)
        if sys.platform == "win32":
            appdata = Path.home() / "AppData" / "Local" / "Neight"
        else:
            # For non-Windows systems, use appropriate config directory
            appdata = Path.home() / ".config" / "Neight"
        self.fallback_path = appdata / filename

        # macOS keeps settings out of the executable directory altogether: there
        # that directory is inside Neight.app, so anything written beside the
        # executable is destroyed every time the bundle is replaced by an update.
        # Windows keeps the portable "settings next to the .exe" workflow.
        self.appsupport_path: Optional[Path] = (
            (Path.home() / "Library" / "Application Support" / "Neight" / filename)
            if sys.platform == "darwin" else None
        )

        # Legacy paths for migration
        self.legacy_paths = tuple((base_dir / legacy) for legacy in legacy_files)
        
        # Determine which path to use
        self.path = self._determine_active_path()
        self.corrupted_settings_path: Optional[Path] = None
        self.corrupted_settings_reason: str = ""
        self.last_save_error: str = ""
        # Set when a write to primary_path failed and the store permanently
        # relocated to fallback_path.  Surfaced in Debug Info so the active
        # location is never a silent surprise.
        self.relocated_reason: str = ""

    @property
    def log_path(self) -> Path:
        """Return today's dated autosave diagnostic log path.
        A new file is used each calendar day so no single file grows unbounded.
        """
        date_str = datetime.now().strftime("%Y-%m-%d")
        return self.path.parent / f"neight_autosave_{date_str}.log"

    def _migrate_to_appsupport(self) -> None:
        """Seed the macOS Application Support store from an older location, once.

        Runs only when the new file does not exist yet, so it can never overwrite
        newer settings.  The source file is deliberately left in place: copying is
        reversible, deleting is not, and an older build re-run from the same
        bundle still finds what it expects.
        """
        target = self.appsupport_path
        if target is None or target.exists():
            return
        # Order matters: the bundle-relative file was the previous default, and
        # ~/.config/Neight was only ever the fallback, so it can be older.
        for source in (self.primary_path, self.fallback_path):
            try:
                if source == target or not source.is_file():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(source), str(target))
            except Exception:
                continue
            return

    def _determine_active_path(self) -> Path:
        """Determine which path to use for settings (primary or fallback)."""
        if self.appsupport_path is not None:
            self._migrate_to_appsupport()
            return self.appsupport_path

        # If primary path exists and is readable, use it
        if self.primary_path.exists():
            try:
                # Test if we can read it
                self.primary_path.read_text(encoding="utf-8")
                return self.primary_path
            except Exception:
                pass
        
        # If fallback path exists, use it
        if self.fallback_path.exists():
            return self.fallback_path
        
        # Neither exists - try to determine which one we can write to
        # Try primary first
        try:
            self.primary_path.parent.mkdir(parents=True, exist_ok=True)
            # Test write permission by creating a temporary file
            test_file = self.primary_path.parent / ".write_test"
            test_file.write_text("test", encoding="utf-8")
            test_file.unlink()
            return self.primary_path
        except Exception:
            pass
        
        # Fall back to AppData
        return self.fallback_path

    def _load_file(self, path: Path) -> Optional[dict]:
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    if self.corrupted_settings_path == path:
                        self.corrupted_settings_path = None
                        self.corrupted_settings_reason = ""
                    return data
                self.corrupted_settings_path = path
                self.corrupted_settings_reason = "Top-level JSON value must be an object."
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.corrupted_settings_path = path
            self.corrupted_settings_reason = str(exc)
        except Exception:
            pass
        return None

    def load(self) -> dict:
        # Try to load from the active path
        data = self._load_file(self.path)
        if data is not None:
            return data

        # If active path is fallback, also check primary path
        if self.path == self.fallback_path:
            primary_data = self._load_file(self.primary_path)
            if primary_data is not None:
                # Migrate to fallback location
                self.save(primary_data)
                return primary_data
        
        # Check legacy paths for migration
        for legacy_path in self.legacy_paths:
            legacy_data = self._load_file(legacy_path)
            if legacy_data is not None:
                self.save(legacy_data)
                try:
                    legacy_path.unlink()
                except Exception:
                    pass
                return legacy_data

        return {}

    def read_current(self) -> dict:
        """Re-read the active settings file, bypassing migration and caching.

        Used by the cross-process merge in _save_preferences() so a window never
        writes a stale whole-dictionary snapshot over another window's changes.
        """
        data = self._load_file(self.path)
        return data if isinstance(data, dict) else {}

    def lock(self) -> QLockFile:
        """Return an advisory lock guarding read-modify-write of the settings file.

        New Window runs each window in its own process (see Notepad.new_window),
        so serialising the read-modify-write is what keeps two windows from
        losing each other's preference changes.
        """
        lock = QLockFile(str(self.path.with_name(self.path.name + ".lock")))
        # A crashed process must not block preference saving forever.
        lock.setStaleLockTime(30_000)
        return lock

    def save(self, data: dict) -> bool:
        self.last_save_error = ""
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        try:
            _atomic_write_text(self.path, payload)
            return True
        except Exception as e:
            # If save fails and we're using primary path, try fallback.  This
            # relocation is permanent for the process, so record why: two windows
            # that relocate differently would otherwise silently read and write
            # different files while both believe they are authoritative.
            # On macOS self.path is the Application Support file, never
            # primary_path, so a failure there is reported rather than answered by
            # relocating settings back inside the app bundle.
            if self.path == self.primary_path:
                try:
                    _atomic_write_text(self.fallback_path, payload)
                except Exception as e2:
                    self.last_save_error = str(e2)
                    return False
                self.relocated_reason = (
                    f"Write to {self.primary_path} failed ({e}); "
                    f"settings relocated to {self.fallback_path}."
                )
                self.path = self.fallback_path
                return True
            self.last_save_error = str(e)
            return False


# -------------------------------------
# Text editor with line-number sidebar
# -------------------------------------
class LineNumberArea(QWidget):
    def __init__(self, editor: 'CodeEditor'):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return self.editor.lineNumberAreaSizeHint()

    def paintEvent(self, event):
        self.editor.lineNumberAreaPaintEvent(event)


class ClickableLabel(QLabel):
    clicked = Signal()

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class WordIndexOverlay(QWidget):
    def __init__(self, editor: 'CodeEditor'):
        super().__init__(editor)
        self.editor = editor
        self._adaptive_density = True
        self._backdrop_opacity_dark = 78
        self._backdrop_opacity_light = 70
        self._text_opacity = 255
        self._halo_opacity_dark = 230
        self._halo_opacity_light = 245
        self._text_color_name = "white"
        self._label_alignment_name = "right"
        self._cache_dirty = True
        self._block_word_cache = {}
        self._total_words = 0
        # Burst-mode flags set during typing; cleared by the flush timer.
        # _suppress_repaint: blocks per-keystroke partial repaints from updateRequest.
        # _skip_rebuild:     skips the expensive full-document block iteration in
        #                    _ensure_cache while the cache is known-dirty but the
        #                    burst hasn't ended yet (stale cache still used for paints
        #                    triggered by scroll/resize during the burst).
        self._suppress_repaint = False
        self._skip_rebuild = False

        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.hide()

    def setAdaptiveDensity(self, enabled: bool):
        value = bool(enabled)
        if self._adaptive_density == value:
            return
        self._adaptive_density = value
        if self.isVisible():
            self.update()

    def adaptiveDensity(self) -> bool:
        return self._adaptive_density

    def setVisualOpacities(
        self,
        backdrop_dark: int,
        backdrop_light: int,
        text_opacity: int,
        halo_dark: int,
        halo_light: int,
    ):
        values = (
            int(backdrop_dark),
            int(backdrop_light),
            int(text_opacity),
            int(halo_dark),
            int(halo_light),
        )
        if (
            self._backdrop_opacity_dark,
            self._backdrop_opacity_light,
            self._text_opacity,
            self._halo_opacity_dark,
            self._halo_opacity_light,
        ) == values:
            return
        (
            self._backdrop_opacity_dark,
            self._backdrop_opacity_light,
            self._text_opacity,
            self._halo_opacity_dark,
            self._halo_opacity_light,
        ) = values
        if self.isVisible():
            self.update()

    def setTextColorName(self, color_name: str):
        value = str(color_name).strip().lower()
        if not value:
            value = "yellow"
        if self._text_color_name == value:
            return
        self._text_color_name = value
        if self.isVisible():
            self.update()

    def setLabelAlignmentName(self, alignment_name: str):
        value = str(alignment_name).strip().lower()
        if value not in ("left", "center", "right"):
            value = "center"
        if self._label_alignment_name == value:
            return
        self._label_alignment_name = value
        if self.isVisible():
            self.update()

    @staticmethod
    def _color_for_name(name: str) -> QColor:
        palette = {
            "white": (255, 255, 255),
            "grey": (170, 170, 170),
            "black": (0, 0, 0),
            "yellow": (255, 226, 0),
            "green": (0, 204, 102),
            "blue": (61, 136, 255),
        }
        rgb = palette.get(name, palette["white"])
        return QColor(*rgb)

    def invalidate_cache(self):
        self._cache_dirty = True
        self._skip_rebuild = False   # deliberate invalidation always rebuilds on next paint
        self._suppress_repaint = False
        if self.isVisible():
            self.update()

    def total_words(self) -> int:
        self._ensure_cache()
        return self._total_words

    def sync_with_viewport(self, rect=None, dy: int = 0):
        viewport = self.editor.viewport()
        viewport_pos = viewport.pos()
        viewport_rect = viewport.rect()
        top_extra = max(0, int(getattr(self.editor, "_word_index_top_margin", 0)))
        self.setGeometry(
            viewport_pos.x(),
            viewport_pos.y() - top_extra,
            viewport_rect.width(),
            viewport_rect.height() + top_extra,
        )
        if not self.isVisible():
            return
        self.raise_()
        if dy:
            self.scroll(0, dy)
        # During a typing burst (_suppress_repaint=True), skip the per-keystroke
        # content-change partial repaints that Qt fires via updateRequest (rect!=None,
        # dy==0).  Scroll repaints (dy!=0) and full repaints (rect==None, from resize /
        # scrollbar / explicit flush) always proceed so the overlay never appears frozen
        # when the user scrolls or when the burst ends.
        if self._suppress_repaint and rect is not None and not dy:
            return
        if rect is None:
            self.update()
        else:
            self.update(QRect(rect.x(), rect.y() + top_extra, rect.width(), rect.height()))

    def _ensure_cache(self):
        if not self._cache_dirty:
            return
        if self._skip_rebuild:
            return  # typing burst active: reuse stale cache; flush timer will rebuild

        host = self.editor.window()
        extractor = getattr(host, "_extract_word_spans", None)
        if not callable(extractor):
            self._block_word_cache = {}
            self._total_words = 0
            self._cache_dirty = False
            return

        cache = {}
        next_word_index = 1
        block = self.editor.document().firstBlock()
        while block.isValid():
            spans = extractor(block.text())
            if spans:
                cache[block.blockNumber()] = (next_word_index, spans)
                next_word_index += len(spans)
            block = block.next()

        self._block_word_cache = cache
        self._total_words = next_word_index - 1
        self._cache_dirty = False

    def _build_draw_items(self, paint_rect) -> list[tuple[QRectF, str]]:
        self._ensure_cache()
        top_extra = float(max(0, int(getattr(self.editor, "_word_index_top_margin", 0))))
        viewport_rect = self.editor.viewport().rect()
        viewport_paint_top = float(paint_rect.top()) - top_extra
        viewport_paint_bottom = float(paint_rect.bottom()) - top_extra
        document = self.editor.document()
        block = self.editor.firstVisibleBlock()
        top = self.editor.blockBoundingGeometry(block).translated(self.editor.contentOffset()).top()
        bottom = top + self.editor.blockBoundingRect(block).height()
        items = []
        cursor = QTextCursor(document)  # reused across all words — avoids 2 allocations per word
        fm = self.editor.fontMetrics()  # cached once per paint — avoids repeated object creation

        while block.isValid() and top <= viewport_paint_bottom:
            if block.isVisible() and bottom >= viewport_paint_top:
                cache_entry = self._block_word_cache.get(block.blockNumber())
                if cache_entry is not None:
                    block_start_index, spans = cache_entry
                    block_position = block.position()
                    block_text = block.text()
                    for offset, (start, end) in enumerate(spans):
                        cursor.setPosition(block_position + start)
                        start_rect = self.editor.cursorRect(cursor)
                        cursor.setPosition(block_position + end)
                        end_rect = self.editor.cursorRect(cursor)

                        if end_rect.y() != start_rect.y():
                            width = fm.horizontalAdvance(block_text[start:end])
                            end_rect = QRect(start_rect.x() + width, start_rect.y(), max(1, width), start_rect.height())

                        left = start_rect.x()
                        right = end_rect.x()
                        if right <= left:
                            width = fm.horizontalAdvance(block_text[start:end])
                            right = left + max(1, width)

                        if right < viewport_rect.left() or left > viewport_rect.right():
                            continue
                        if start_rect.bottom() < viewport_paint_top or start_rect.top() > viewport_paint_bottom:
                            continue

                        word_width = max(1.0, float(right - left))
                        draw_rect = QRectF(
                            float(left),
                            float(start_rect.y()) + top_extra - 8.0,
                            word_width,
                            float(start_rect.height()) * 0.52,
                        )
                        items.append((draw_rect, str(block_start_index + offset)))

            block = block.next()
            top = bottom
            bottom = top + self.editor.blockBoundingRect(block).height()

        return items

    def _overlay_font(self, visible_items: int) -> QFont:
        font = QFont(self.editor.font())
        point_size = font.pointSizeF()
        if point_size <= 0:
            point_size = 12.0

        scale = 0.84
        if self._adaptive_density:
            if visible_items > 110:
                scale = 0.78
            if visible_items > 180:
                scale = 0.72
            if visible_items > 260:
                scale = 0.66

        font.setPointSizeF(max(7.0, point_size * scale))
        return font

    def paintEvent(self, event):
        if not self.isVisible():
            return

        items = self._build_draw_items(event.rect())
        if not items:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setRenderHint(QPainter.Antialiasing, True)

        font = self._overlay_font(len(items))
        painter.setFont(font)

        base_color = self.editor.palette().base().color()
        text_base = self._color_for_name(self._text_color_name)
        text_color = QColor(text_base.red(), text_base.green(), text_base.blue(), self._text_opacity)
        if text_base.lightness() >= 128:
            halo_rgb = (0, 0, 0)
        else:
            halo_rgb = (255, 255, 255)
        if base_color.lightness() < 128:
            backdrop_color = QColor(255, 255, 255, self._backdrop_opacity_dark)
            halo_color = QColor(halo_rgb[0], halo_rgb[1], halo_rgb[2], self._halo_opacity_dark)
        else:
            backdrop_color = QColor(0, 0, 0, self._backdrop_opacity_light)
            halo_color = QColor(halo_rgb[0], halo_rgb[1], halo_rgb[2], self._halo_opacity_light)

        top_extra = max(0, int(getattr(self.editor, "_word_index_top_margin", 0)))
        painter.fillRect(
            QRectF(
                0.0,
                float(top_extra),
                float(self.editor.viewport().width()),
                float(self.editor.viewport().height()),
            ),
            backdrop_color,
        )

        if self._label_alignment_name == "left":
            text_alignment = Qt.AlignLeft | Qt.AlignVCenter
        elif self._label_alignment_name == "right":
            text_alignment = Qt.AlignRight | Qt.AlignVCenter
        else:
            text_alignment = Qt.AlignCenter

        halo_offsets = ((-1.0, 0.0), (1.0, 0.0), (0.0, -1.0), (0.0, 1.0))
        for draw_rect, label in items:
            for dx, dy in halo_offsets:
                painter.setPen(halo_color)
                painter.drawText(draw_rect.translated(dx, dy), text_alignment, label)
            painter.setPen(text_color)
            painter.drawText(draw_rect, text_alignment, label)


class SpacedPlainTextDocumentLayout(QPlainTextDocumentLayout):
    """QPlainTextDocumentLayout replacement that achieves true per-visual-line
    spacing by repositioning QTextLine objects inside each block's QTextLayout.

    QPlainTextDocumentLayout hard-codes line positions via font metrics and
    ignores QTextBlockFormat line-height settings.  By overriding
    blockBoundingRect() we intercept after ensureBlockLayout() has produced the
    natural single-spaced positions, then move every QTextLine to its spaced
    position.  The bounding rect is widened accordingly so that subsequent
    blocks are pushed down correctly.  The result is visual line spacing
    identical in effect to Word's line-spacing feature: all wrapped lines within
    a paragraph are spaced, not just paragraph breaks.

    A multiplier of 1.0 preserves natural single spacing; 1.5 gives 1.5×, etc."""

    def __init__(self, doc):
        super().__init__(doc)
        self._line_spacing_mult = 1.0
        # Extra pixels appended to the LAST block's reported height so Qt's
        # scrollbar math reserves real, reachable slack below the final line.
        # This is the lever that makes vsb.maximum() honestly correspond to
        # "last block fully visible including its true ink extent" — necessary
        # for Tamil / Indic descenders and stacked vowel marks that paint past
        # Qt's reported font descent.  Set by CodeEditor based on fontMetrics.
        self._last_block_extra = 0

    def setLastBlockExtra(self, extra: int):
        extra = max(0, int(extra))
        if extra == self._last_block_extra:
            return
        self._last_block_extra = extra
        doc = self.document()
        if doc and doc.lastBlock().isValid():
            # Invalidate just the last block so Qt recomputes its position.
            self.documentChanged(doc.lastBlock().position(), 0, 0)

    def setLineSpacingMultiplier(self, mult: float):
        value = max(0.5, min(5.0, float(mult)))
        if abs(value - self._line_spacing_mult) < 1e-9:
            return
        self._line_spacing_mult = value
        doc = self.document()
        if doc:
            self.documentChanged(0, 0, doc.characterCount())

    def lineSpacingMultiplier(self) -> float:
        return self._line_spacing_mult

    def blockBoundingRect(self, block):
        # super() call triggers ensureBlockLayout(), positioning lines at natural
        # (single-spaced) coordinates.  We then reposition them.
        r = super().blockBoundingRect(block)
        mult = self._line_spacing_mult
        # Last-block height padding: append slack so Qt's vsb maths reserves a
        # real, reachable position where the final line's full ink (including
        # Tamil descenders / stacked vowel marks) sits inside the viewport.
        extra = 0
        if (self._last_block_extra > 0
                and block.isValid()
                and block == self.document().lastBlock()):
            extra = self._last_block_extra
        if abs(mult - 1.0) < 1e-9 or not block.isValid():
            if extra:
                return QRectF(r.x(), r.y(), r.width(), r.height() + extra)
            return r

        layout = block.layout()
        n = layout.lineCount()
        if n == 0:
            if extra:
                return QRectF(r.x(), r.y(), r.width(), r.height() + extra)
            return r

        # Natural line height is the height of the first line as set by Qt's
        # text engine (ascent + descent + leading for the block's font).
        natural_h = layout.lineAt(0).height()
        if natural_h <= 0.0:
            if extra:
                return QRectF(r.x(), r.y(), r.width(), r.height() + extra)
            return r

        spaced_h = natural_h * mult

        # Reposition every visual line.  Preserve the x coordinate (handles
        # paragraph indentation), only override y.
        for i in range(n):
            line = layout.lineAt(i)
            pos = line.position()
            line.setPosition(QPointF(pos.x(), i * spaced_h))

        return QRectF(r.x(), r.y(), r.width(), n * spaced_h + extra)


def _is_safe_document_resource(name) -> bool:
    """May an image a Markdown document names be loaded?  Local files only.

    A document can come from anyone, and rendering it must not contact another
    machine.  ``//server/share/x.png`` and ``file://server/...`` are the ones that
    matter: Windows answers them by signing in to that server, which hands it the
    user's password hash.  Qt has no http support here, so refusing it costs
    nothing.

    Judged on the text rather than on QUrl's reading of it, in which part of
    ``//?/UNC/server/share`` counts as a query and disappears; and judged both as
    written and percent-decoded, since Qt may use either.
    """
    if isinstance(name, QUrl):
        name = name.toString()
    for text in (name, unquote(name), unquote(unquote(name))):
        text = "".join(ch for ch in text if ch > " ").replace("\\", "/")
        scheme = re.match(r"([A-Za-z][A-Za-z0-9+.-]*):", text)
        kind = scheme.group(1).lower() if scheme else ""
        if kind == "data":
            return True
        if kind == "file":
            text = text[len("file:"):]
            # file:///path has an empty server name; anything else names one.
            if text.startswith("//"):
                text = text[2:]
                if not text.startswith("/"):
                    return False
        elif kind and len(kind) != 1:  # one letter is a Windows drive, C:/x.png
            return False
        if text.startswith("//"):
            return False
    return True


def _remove_unsafe_images(doc: QTextDocument) -> None:
    """Blank every image name in ``doc`` that must not be loaded.

    Refusing it in loadResource() is not enough: Qt's image handler then opens
    the name itself, and on a high-DPI screen it looks for an "@2x" file before
    asking at all.  So the names go before the document is first laid out.
    """
    unsafe = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            fmt = fragment.charFormat()
            if fmt.isImageFormat():
                image = fmt.toImageFormat()
                if not _is_safe_document_resource(image.name()):
                    unsafe.append((fragment.position(), fragment.length(), image))
            it += 1
        block = block.next()
    cursor = QTextCursor(doc)
    for position, length, image in unsafe:
        image.setName("")
        cursor.setPosition(position)
        cursor.setPosition(position + length, QTextCursor.MoveMode.KeepAnchor)
        cursor.setCharFormat(image)


class MarkdownPreview(QTextBrowser):
    """The preview pane: renders a document that may not be trustworthy."""

    blocked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._shown = None  # the document showHtml() last installed
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._on_link)

    def loadResource(self, kind, url):
        if not _is_safe_document_resource(url):
            return None
        return super().loadResource(kind, url)

    def showHtml(self, html_text: str) -> None:
        """setHtml() with the unsafe images taken out before the first layout."""
        doc = QTextDocument(self)  # a child, so loadResource above still applies
        doc.setDefaultFont(self.font())
        doc.setHtml(html_text)
        _remove_unsafe_images(doc)
        self.setDocument(doc)
        # Qt deletes the document it created itself, but not ones given to it.
        if self._shown is not None:
            self._shown.deleteLater()
        self._shown = doc

    def _on_link(self, url: QUrl) -> None:
        """Open web and mail links; scroll to headings; refuse the rest.

        Any other scheme hands text from the document to whichever program
        registered it, which is a well-worn way to attack a reader.
        """
        if url.scheme().lower() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
        elif url.isRelative() and not url.path() and not url.host() and url.hasFragment():
            self.scrollToAnchor(url.fragment(QUrl.ComponentFormattingOption.FullyDecoded))
        else:
            self.blocked.emit(url.toString())


class _ExportDocument(QTextDocument):
    """The PDF export's document, under the same rule as the preview."""

    def loadResource(self, kind, url):
        if not _is_safe_document_resource(url):
            return None
        return super().loadResource(kind, url)


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        # Flags first so slots can use them safely
        self._highlight_current_line = True
        self._wrap_enabled = True
        self._last_wrap_enabled = True
        self._last_wrap_viewport_width = -1
        self._refreshing_wrap_layout = False
        self._line_numbers_visible = True
        self._text_margin_percent = 0
        # Triple-click detection.  Qt delivers the *second* click of a double
        # click as MouseButtonDblClick, not MouseButtonPress, so counting presses
        # can never reach three; the window is opened in mouseDoubleClickEvent
        # instead and the next press inside it is the third click.
        self._triple_click_deadline = 0.0
        self._triple_click_pos = None
        self._word_index_visible = False
        self._word_index_top_margin = 20
        self._line_spacing_percent = 100.0

        self.lineNumberArea = LineNumberArea(self)
        self.wordIndexOverlay = WordIndexOverlay(self)

        # Install spacing-aware layout.  Must be done before any signal connections
        # that reference the document layout, and before setting any text.
        self._spacing_layout = SpacedPlainTextDocumentLayout(self.document())
        self.document().setDocumentLayout(self._spacing_layout)

        # Debounce timer: coalesces typing bursts into a single overlay repaint.
        # Fires 150 ms after the last content change — per-keystroke rebuilds avoided.
        self._overlay_dirty_timer = QTimer(self)
        self._overlay_dirty_timer.setSingleShot(True)
        self._overlay_dirty_timer.setInterval(150)
        self._overlay_dirty_timer.timeout.connect(self._flush_overlay_update)

        # Zoom gesture accumulators.  Trackpads deliver many deltas far smaller
        # than one wheel notch; these carry the remainder between events so slow
        # gestures still zoom.  _native_zoom_active suppresses the wheel path
        # while macOS is delivering a pinch as a native gesture.
        self._zoom_accum_angle = 0.0
        self._zoom_accum_pixels = 0.0
        self._zoom_accum_sign = 0
        self._last_zoom_wheel_ts = 0.0
        self._native_zoom_active = False
        self._native_zoom_accum = 0.0
        self._last_native_zoom_ts = 0.0

        # Auto-hide scrollbar
        self._auto_hide_scrollbar = False
        self._scrollbar_hide_timer = QTimer(self)
        self._scrollbar_hide_timer.setSingleShot(True)
        self._scrollbar_hide_timer.setInterval(1500)
        self._scrollbar_hide_timer.timeout.connect(self._on_scrollbar_hide_timer)

        # Signals to keep the number area in sync
        self.blockCountChanged.connect(self.updateLineNumberAreaWidth)
        self.updateRequest.connect(self.updateLineNumberArea)
        self.updateRequest.connect(self._sync_word_index_overlay)
        self.cursorPositionChanged.connect(self.updateCurrentLineHighlight)
        self.document().contentsChange.connect(self._on_document_contents_change)
        self.verticalScrollBar().valueChanged.connect(self._update_word_index_overlay)
        self.horizontalScrollBar().valueChanged.connect(self._update_word_index_overlay)
        self.verticalScrollBar().valueChanged.connect(lambda _: self._flash_scrollbar())
        self.blockCountChanged.connect(lambda _: self._flash_scrollbar())

        self.updateLineNumberAreaWidth(0)
        self.setWordWrap(True)
        self.updateCurrentLineHighlight()
        self.wordIndexOverlay.sync_with_viewport()

        # Installing the spacing-aware document layout above counts as a content
        # change to Qt, so a brand-new empty editor came up already flagged as
        # modified.  Nothing the user did caused it, but _maybe_save_changes()
        # believed it: launching Neight and going straight to File > Open asked
        # whether to save an untouched, empty document.  The document is by
        # definition unmodified until someone edits it.
        self.document().setModified(False)

    # ----- Word wrap -----
    def setWordWrap(self, enabled: bool):
        self._wrap_enabled = bool(enabled)
        self._refresh_wrap_layout(force=True)
        self.updateLineNumberAreaWidth(0)
        self._update_word_index_overlay()

    def isWordWrap(self) -> bool:
        return self._wrap_enabled

    def documentText(self) -> str:
        """The document's text with the user's own characters preserved.

        QTextDocument.toPlainText() substitutes ASCII lookalikes for a few
        characters — in particular a no-break space (U+00A0) comes back as an
        ordinary space.  Reading the document that way and then writing the
        result to disk silently edits the file: NBSP is common in text pasted
        from the web, and every save quietly replaced it.  toRawText() keeps
        the original characters but separates blocks with U+2029, so those are
        mapped back to newlines here to match what callers expect.
        """
        raw = self.document().toRawText()
        return raw.replace("\u2029", "\n").replace("\u2028", "\n")

    def _refresh_wrap_layout(self, force: bool = False):
        if self._refreshing_wrap_layout:
            return

        viewport_width = int(self.viewport().width())
        wrap_enabled = bool(self._wrap_enabled)

        if (
            not force
            and viewport_width == self._last_wrap_viewport_width
            and wrap_enabled == self._last_wrap_enabled
        ):
            return

        self._last_wrap_viewport_width = viewport_width
        self._last_wrap_enabled = wrap_enabled

        self._refreshing_wrap_layout = True
        try:
            if wrap_enabled:
                # Never pass through NoWrap on the way here.  Qt already re-wraps
                # when the viewport width changes, and unwrapping even for a moment
                # hides the vertical scrollbar, which changes that width, which
                # brings us straight back: text that only just overflowed the
                # window looped for ever and the app hung on launch.
                # tests/test_wrap_layout_loop.py
                self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
                self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            else:
                self.setLineWrapMode(QPlainTextEdit.NoWrap)
                self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        finally:
            self._refreshing_wrap_layout = False

    # ----- Auto-hide scrollbar -----
    def setAutoHideScrollbar(self, enabled: bool):
        self._auto_hide_scrollbar = bool(enabled)
        vsb = self.verticalScrollBar()
        if self._auto_hide_scrollbar:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
            vsb.setVisible(False)
        else:
            self._scrollbar_hide_timer.stop()
            # Undo the explicit hide that was applied when auto-hide was enabled,
            # then let the policy decide visibility based on content.
            vsb.setVisible(True)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def isAutoHideScrollbar(self) -> bool:
        return self._auto_hide_scrollbar

    def _flash_scrollbar(self):
        """Show the scrollbar and (re)start the hide countdown."""
        if not self._auto_hide_scrollbar:
            return
        vsb = self.verticalScrollBar()
        # Only show if there is actually scrollable content
        if vsb.minimum() == vsb.maximum():
            return
        vsb.setVisible(True)
        self._scrollbar_hide_timer.start()

    def _on_scrollbar_hide_timer(self):
        if self._auto_hide_scrollbar:
            self.verticalScrollBar().setVisible(False)

    # ----- Line numbers plumbing -----
    def lineNumberAreaWidth(self) -> int:
        if not self._line_numbers_visible:
            return 0
        digits = max(2, len(str(max(1, self.blockCount()))))
        space = 6 + self.fontMetrics().horizontalAdvance('9') * digits
        return space

    def _effective_text_margin_px(self) -> int:
        percent = max(0, int(getattr(self, "_text_margin_percent", 0)))
        if percent <= 0:
            return 0

        host = self.window()
        base_width = host.width() if host is not None else self.width()
        if base_width <= 0:
            base_width = self.width()

        requested_each = int(round(base_width * (percent / 100.0)))

        line_area = self.lineNumberAreaWidth()
        available = max(0, self.contentsRect().width() - line_area)
        min_text_width = 320
        max_each = max(0, (available - min_text_width) // 2)

        return min(requested_each, max_each)

    def _line_spacing_edge_margin_px(self) -> int:
        """Extra top/bottom viewport margin to prevent clipping when line spacing > 1.0.

        When line spacing is above single-line, each line is taller than the natural
        line height, so the first and last visible lines get partially clipped by the
        viewport edge.  Adding (mult - 1) * lineHeight pixels of padding at both edges
        gives each line exactly enough room to render fully.  At single-line spacing
        (mult <= 1.0) this returns 0 so there is no behavioural change.
        """
        mult = getattr(self, '_line_spacing_percent', 100.0) / 100.0
        if mult <= 1.0:
            return 0
        return int((mult - 1.0) * self.fontMetrics().height())

    def _apply_viewport_margins(self):
        # Guard against re-entry: setViewportMargins triggers updateRequest which
        # can call back here via updateLineNumberArea → updateLineNumberAreaWidth.
        if getattr(self, '_applying_margins', False):
            return
        self._applying_margins = True
        try:
            line_area = self.lineNumberAreaWidth()
            text_margin = self._effective_text_margin_px()
            word_index_top = self._word_index_top_margin if self._word_index_visible else 0
            spacing_edge = self._line_spacing_edge_margin_px()
            top_margin = word_index_top + spacing_edge
            bottom_margin = spacing_edge
            self.setViewportMargins(line_area + text_margin, top_margin, text_margin, bottom_margin)

            # Document margin: reserve a strip *inside* the viewport, below the
            # last block, so Tamil / Indic glyphs whose ink extends past Qt's
            # reported font descent remain visible at vsb.maximum().  Qt clips
            # text painting at viewport.bottom() and aligns lastBlock.bottom()
            # to viewport.bottom() at max scroll using font-metric height — any
            # descender beyond that metric would be clipped without this slack.
            # Bottom *viewport* margin doesn't help because it's outside the
            # paint area; document margin is inside the painted region and is
            # honoured by Qt's scrollbar calculation, growing vsb.maximum() by
            # roughly one tick so the slack is reachable.
            #
            # Document margin: a small symmetric inset (top / left / right /
            # bottom) sized from the font.  Its main job here is to give the
            # cursor and last-line glyphs a few pixels of breathing room from
            # the viewport edges.  The bulk of the "last line descender slack"
            # work is done by SpacedPlainTextDocumentLayout.setLastBlockExtra
            # below, which inflates the last block's reported height so Qt's
            # vsb math reserves real, reachable space for the full ink extent.
            fm = self.fontMetrics()
            desired_doc_margin = max(8, fm.descent() + 4, int(round(0.5 * fm.height())))
            doc = self.document()
            if abs(doc.documentMargin() - desired_doc_margin) >= 1:
                doc.setDocumentMargin(desired_doc_margin)

            # Last-block padding: a full lineSpacing of trailing slack.  Qt's
            # vsb math allocates ticks in lineSpacing units; anything less than
            # one tick may be "absorbed" without adding a reachable scroll
            # position (most visible at large fonts).  A whole line of trailing
            # slack guarantees an extra reachable tick and gives the user a
            # comfortable margin below the last line — similar to VS Code's
            # "scroll past end of file" behaviour, scaled to a single line.
            extra = fm.lineSpacing() + fm.descent()
            layout = getattr(self, '_spacing_layout', None)
            if layout is not None:
                layout.setLastBlockExtra(extra)

            # Snap: ensure the viewport height is an exact multiple of the actual
            # rendered line height so no partial line is visible at the bottom.
            # Use blockBoundingRect on the first block for the true pixel height
            # (QPlainTextDocumentLayout uses height(), not lineSpacing()).
            # Divide by the visual line count in case the first block is wrapped.
            _snap_block = self.document().firstBlock()
            if (_snap_block.isValid()
                    and _snap_block.layout() is not None
                    and _snap_block.layout().lineCount() > 0):
                _n = _snap_block.layout().lineCount()
                spaced = max(1, int(round(
                    self.blockBoundingRect(_snap_block).height() / _n
                )))
            else:
                spaced = max(1, self.fontMetrics().height())
            vh = self.viewport().height()
            remainder = vh % spaced
            if remainder > 0:
                self.setViewportMargins(
                    line_area + text_margin, top_margin,
                    text_margin, bottom_margin + remainder,
                )

            self.lineNumberArea.setVisible(self._line_numbers_visible)
        finally:
            self._applying_margins = False

    def lineNumberAreaSizeHint(self):
        return self.sizeHint().expandedTo(self.viewport().size())

    def updateLineNumberAreaWidth(self, _):
        self._apply_viewport_margins()
        self._update_word_index_overlay()

    def updateLineNumberArea(self, rect, dy):
        if dy:
            self.lineNumberArea.scroll(0, dy)
        else:
            self.lineNumberArea.update(0, rect.y(), self.lineNumberArea.width(), rect.height())

        if rect.contains(self.viewport().rect()):
            self.updateLineNumberAreaWidth(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_viewport_margins()
        cr = self.contentsRect()
        if self._line_numbers_visible:
            self.lineNumberArea.setGeometry(QRect(cr.left(), cr.top(), self.lineNumberAreaWidth(), cr.height()))
        self._refresh_wrap_layout()
        self._update_word_index_overlay()

    def lineNumberAreaPaintEvent(self, event):
        if not self._line_numbers_visible:
            return
        painter = QPainter(self.lineNumberArea)
        painter.fillRect(event.rect(), self.palette().alternateBase())

        # Determine if we're in dark mode by checking the background lightness
        bg_color = self.palette().window().color()
        is_dark_mode = bg_color.lightness() < 128
        
        # Use white text for dark mode, black for light mode
        text_color = QColor(Qt.white if is_dark_mode else Qt.black)

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                painter.setPen(text_color)
                painter.drawText(0, int(top), self.lineNumberArea.width() - 6, self.fontMetrics().height(),
                                 Qt.AlignRight, number)
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            block_number += 1

    def setLineNumbersVisible(self, visible: bool):
        self._line_numbers_visible = bool(visible)
        self.updateLineNumberAreaWidth(0)
        self.viewport().update()
        self._update_word_index_overlay()

    def isLineNumbersVisible(self) -> bool:
        return self._line_numbers_visible

    def setTextMarginPercent(self, percent: int):
        value = int(percent)
        if value < 0:
            value = 0
        self._text_margin_percent = value
        self._apply_viewport_margins()
        self._refresh_wrap_layout()
        self.viewport().update()
        self._update_word_index_overlay()

    def textMarginPercent(self) -> int:
        return int(getattr(self, "_text_margin_percent", 0))

    def updateCurrentLineHighlight(self):
        if not getattr(self, "_highlight_current_line", True):
            return
        # Keep simple; rely on palette for current line appearance.
        pass

    def setFont(self, font):
        super().setFont(font)
        # Explicitly sync the document's default font.  super().setFont() triggers a
        # FontChange event which Qt handles internally, but calling setDefaultFont()
        # directly guarantees the document is in sync regardless of event-loop timing
        # or platform quirks (e.g. Windows style repolish resetting the widget font).
        self.document().setDefaultFont(font)
        self._apply_layout_spacing()  # base px changes with font, recalculate
        self._apply_viewport_margins()  # edge margins depend on fontMetrics().height()
        self.wordIndexOverlay.invalidate_cache()
        self._update_word_index_overlay()

    def setWordIndexVisible(self, visible: bool):
        self._word_index_visible = bool(visible)
        self._apply_viewport_margins()
        if self._word_index_visible:
            self.wordIndexOverlay.invalidate_cache()
            self.wordIndexOverlay.show()
            self.wordIndexOverlay.sync_with_viewport()
        else:
            self.wordIndexOverlay.hide()
            self.viewport().update()

    def isWordIndexVisible(self) -> bool:
        return self._word_index_visible

    def setWordIndexAdaptiveDensity(self, enabled: bool):
        self.wordIndexOverlay.setAdaptiveDensity(enabled)

    def wordIndexAdaptiveDensity(self) -> bool:
        return self.wordIndexOverlay.adaptiveDensity()

    def setWordIndexVisualOpacities(
        self,
        backdrop_dark: int,
        backdrop_light: int,
        text_opacity: int,
        halo_dark: int,
        halo_light: int,
    ):
        self.wordIndexOverlay.setVisualOpacities(
            backdrop_dark,
            backdrop_light,
            text_opacity,
            halo_dark,
            halo_light,
        )

    def setWordIndexColorName(self, color_name: str):
        self.wordIndexOverlay.setTextColorName(color_name)

    def setWordIndexAlignmentName(self, alignment_name: str):
        self.wordIndexOverlay.setLabelAlignmentName(alignment_name)

    def setWordIndexTopMargin(self, px: int):
        value = max(0, min(60, int(px)))
        if self._word_index_top_margin == value:
            return
        self._word_index_top_margin = value
        self._apply_viewport_margins()
        self._update_word_index_overlay()

    # --- Line spacing ---
    def setLineSpacingPercent(self, percent: float):
        """Set line spacing as a percentage of the natural line height (100 = default)."""
        try:
            value = float(max(50.0, min(300.0, float(percent))))
        except Exception:
            value = 100.0
        self._line_spacing_percent = value
        self._apply_layout_spacing()
        self._apply_viewport_margins()

    def _apply_layout_spacing(self):
        """Convert stored percent to a multiplier and push to the spacing layout."""
        percent = getattr(self, '_line_spacing_percent', 100.0)
        self._spacing_layout.setLineSpacingMultiplier(percent / 100.0)

    def _on_document_contents_change(self, pos: int, removed: int, added: int):
        # Always mark dirty + set burst flags, even when overlay is hidden, so the
        # overlay is immediately correct when it next becomes visible.
        self.wordIndexOverlay._cache_dirty = True
        self.wordIndexOverlay._suppress_repaint = True   # freeze visual during burst
        self.wordIndexOverlay._skip_rebuild = True       # skip block iteration during burst
        if not self.wordIndexOverlay.isVisible():
            return
        # Restart the debounce window; one clean repaint fires 150 ms after typing pauses.
        self._overlay_dirty_timer.start()

    def _flush_overlay_update(self):
        """Fires once, 150 ms after the last content change.  Clears burst flags and
        triggers one clean repaint.  _cache_dirty is still True from the last change,
        so _ensure_cache will do a full rebuild for this repaint."""
        self.wordIndexOverlay._suppress_repaint = False
        self.wordIndexOverlay._skip_rebuild = False
        if self.wordIndexOverlay.isVisible():
            self.wordIndexOverlay.update()

    def _sync_word_index_overlay(self, rect, dy):
        self.wordIndexOverlay.sync_with_viewport(rect, dy)

    def _update_word_index_overlay(self):
        self.wordIndexOverlay.sync_with_viewport()

    @staticmethod
    def _normalize_search_text(text: str) -> str:
        if not text:
            return ""
        cleaned = text.replace("\u2029", "\n")
        return " ".join(cleaned.split())

    def _trigger_search(self, query: str):
        cleaned = self._normalize_search_text(query)
        if not cleaned:
            return
        handler = getattr(self.window(), "launch_web_search", None)
        if callable(handler):
            handler(cleaned)

    def _trigger_sorkuvai_search(self, query: str):
        cleaned = self._normalize_search_text(query)
        if not cleaned:
            return
        handler = getattr(self.window(), "launch_sorkuvai_search", None)
        if callable(handler):
            handler(cleaned)

    @staticmethod
    def _double_click_interval_s() -> float:
        app = QApplication.instance()
        interval_ms = app.doubleClickInterval() if app else QApplication.doubleClickInterval()
        return interval_ms / 1000.0

    def _clear_triple_click(self):
        """Abandon any half-formed triple click.

        Anything that is not the very next click of the same gesture — typing,
        scrolling, losing focus, a different button — ends the sequence.  Without
        this a click, some typing and another click could still be stitched
        together into a "triple click" the user never made.
        """
        self._triple_click_deadline = 0.0
        self._triple_click_pos = None

    def mouseDoubleClickEvent(self, event):
        # Qt turns the second click of a double click into MouseButtonDblClick,
        # so this — not a third mousePressEvent — is what opens the window in
        # which a genuine triple click can arrive.
        if event.button() == Qt.LeftButton:
            self._triple_click_deadline = time.monotonic() + self._double_click_interval_s()
            self._triple_click_pos = event.pos()
        else:
            self._clear_triple_click()
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        triple = False
        if event.button() == Qt.LeftButton:
            triple = self._is_triple_click(event)
        self._clear_triple_click()

        # Let Qt handle the press first so its own selection and drag-tracking
        # state stays coherent; the search is layered on top of a normal click
        # rather than replacing it.  The previous code returned early here, so
        # QWidgetTextControl never saw the press at all.
        super().mousePressEvent(event)

        if triple:
            self._handle_triple_click(event)

    def _is_triple_click(self, event) -> bool:
        """Third click of a triple click: soon after, and close to, a double click.

        Both tests matter.  Time alone is what made this misfire — with macOS's
        500 ms interval, ordinary clicks to move the caret around a long document
        were being counted as a triple click, selecting a word and opening a
        browser.  The distance bound is Qt's own rule for the same gesture.
        """
        if not self._triple_click_deadline or self._triple_click_pos is None:
            return False
        if time.monotonic() > self._triple_click_deadline:
            return False
        app = QApplication.instance()
        slop = app.startDragDistance() if app else QApplication.startDragDistance()
        return (event.pos() - self._triple_click_pos).manhattanLength() <= slop

    def _handle_triple_click(self, event) -> bool:
        cursor = self.cursorForPosition(event.pos())
        if cursor.isNull():
            return False
        cursor.select(QTextCursor.WordUnderCursor)
        text = self._normalize_search_text(cursor.selectedText())
        if not text:
            return False

        self.setTextCursor(cursor)
        self._trigger_search(text)
        return True

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu(event.pos())
        selected_text = self._normalize_search_text(self.textCursor().selectedText())
        if not selected_text:
            probe = self.cursorForPosition(event.pos())
            if not probe.isNull():
                probe.select(QTextCursor.WordUnderCursor)
                selected_text = self._normalize_search_text(probe.selectedText())
        if selected_text:
            display_text = selected_text if len(selected_text) <= 48 else f"{selected_text[:45]}..."
            search_action = QAction(f'Search Google for "{display_text}"', menu)
            search_action.triggered.connect(
                lambda checked=False, text=selected_text: self._trigger_search(text)
            )
            before_action = menu.actions()[0] if menu.actions() else None
            is_single_word = not re.search(r"\s", selected_text)
            if is_single_word:
                sorkuvai_action = QAction(f'Search Sorkuvai for "{display_text}"', menu)
                sorkuvai_action.triggered.connect(
                    lambda checked=False, text=selected_text: self._trigger_sorkuvai_search(text)
                )
                menu.insertAction(before_action, search_action)
                menu.insertAction(search_action, sorkuvai_action)
            else:
                menu.insertAction(before_action, search_action)
            if before_action is not None:
                menu.insertSeparator(before_action)
        menu.exec(event.globalPos())
        menu.deleteLater()

    # One notch of a traditional mouse wheel.  A trackpad delivers many much
    # smaller deltas instead, which is why they have to be accumulated.
    _WHEEL_STEP = 120.0
    # Pixel-delta equivalent of one zoom step, used for pixel-precise devices
    # (trackpads, Magic Mouse).  Tune this if Ctrl+two-finger zoom feels wrong:
    # larger is slower.
    _PIXEL_STEP = 80.0
    # Quiet time that ends a zoom gesture.  Carrying a partial step across a
    # pause meant a zoom-out minutes later had to pay off leftover zoom-in
    # travel before it did anything.
    _ZOOM_GESTURE_IDLE_S = 0.25

    def _consume_zoom_steps(self, angle: int, pixels: int) -> int:
        """Accumulate wheel deltas and return whole zoom steps to apply.

        A smooth trackpad reports deltas far smaller than one wheel notch, so the
        remainder is carried between events and a slow gesture still accumulates
        into a step instead of being discarded.

        Two things the earlier version got wrong.  It compared the sign of the
        *accumulator* rather than of the incoming delta, so a reversal was only
        noticed once the accumulator had crossed zero — after zooming in, the
        first several notches of zoom-out did nothing but pay off leftover
        travel.  And it preferred angleDelta whenever it was non-zero, which on a
        trackpad means the 120-unit mouse-notch scale is used for a device that
        reports pixels.
        """
        now = time.monotonic()
        if now - self._last_zoom_wheel_ts > self._ZOOM_GESTURE_IDLE_S:
            self._reset_zoom_accumulator()
        self._last_zoom_wheel_ts = now

        # Prefer pixelDelta: a device that reports it is pixel-precise, and its
        # step is tuned for that.  angleDelta is the mouse-wheel fallback.
        if pixels:
            source, step, delta = "pixels", self._PIXEL_STEP, float(pixels)
        elif angle:
            source, step, delta = "angle", self._WHEEL_STEP, float(angle)
        else:
            return 0

        # Reversing direction discards travel banked in the other direction, so
        # the first reversed notch responds immediately.
        sign = 1 if delta > 0 else -1
        if self._zoom_accum_sign and sign != self._zoom_accum_sign:
            self._zoom_accum_angle = 0.0
            self._zoom_accum_pixels = 0.0
        self._zoom_accum_sign = sign

        if source == "pixels":
            self._zoom_accum_angle = 0.0
            self._zoom_accum_pixels += delta
            accum = self._zoom_accum_pixels
        else:
            self._zoom_accum_pixels = 0.0
            self._zoom_accum_angle += delta
            accum = self._zoom_accum_angle

        steps = int(accum / step)
        remainder = accum - steps * step
        if source == "angle":
            self._zoom_accum_angle = remainder
        else:
            self._zoom_accum_pixels = remainder
        return steps

    def _reset_zoom_accumulator(self):
        self._zoom_accum_angle = 0.0
        self._zoom_accum_pixels = 0.0
        self._zoom_accum_sign = 0

    def wheelEvent(self, event):
        # Scrolling moves the text out from under the pointer, so a click after
        # it is a new gesture, not the third of a triple click.
        self._clear_triple_click()
        if event.modifiers() & Qt.ControlModifier:
            # A native pinch is already driving the zoom; ignore the wheel events
            # macOS also synthesises for the same gesture, or it zooms twice.
            if self._native_pinch_in_progress():
                event.accept()
                return
            steps = self._consume_zoom_steps(event.angleDelta().y(), event.pixelDelta().y())
            if steps:
                handler = getattr(self.window(), "_apply_font_size_delta", None)
                if callable(handler):
                    handler(steps)
                event.accept()
                return
            # Sub-threshold travel: consumed into the accumulator, and the event
            # is accepted so the view does not scroll while the user is zooming.
            event.accept()
            return
        self._reset_zoom_accumulator()
        super().wheelEvent(event)

    def event(self, event):
        # Native gestures have no dedicated virtual handler on QWidget — Qt
        # delivers them through event() as QEvent.Type.NativeGesture.
        if event.type() == QEvent.Type.NativeGesture:
            if self._handle_native_gesture(event):
                return True
        return super().event(event)

    # Accumulated pinch magnification per point of font size.  macOS reports a
    # full comfortable pinch as a total magnification around 1.0, so this is
    # roughly five points per gesture.  **This is the knob to turn if pinch zoom
    # feels wrong: larger is slower.**  It was 0.08, which made the same gesture
    # worth about fourteen points and ran the size into its limit.
    _PINCH_MAGNIFICATION_PER_STEP = 0.20
    # Most a single pinch event may move the size.  Events arrive continuously,
    # so this costs nothing in normal use; it stops one outsized delta from
    # jumping several points at once.
    _PINCH_MAX_STEPS_PER_EVENT = 1
    # A pinch with no End event is treated as finished after this long, so a
    # dropped EndNativeGesture cannot disable Ctrl+wheel zoom for the session.
    _NATIVE_ZOOM_IDLE_S = 0.5

    def _native_pinch_in_progress(self) -> bool:
        if not self._native_zoom_active:
            return False
        if time.monotonic() - self._last_native_zoom_ts > self._NATIVE_ZOOM_IDLE_S:
            # EndNativeGesture never arrived.  Previously this latched on
            # forever and every later Ctrl+wheel zoom was silently swallowed.
            self._native_zoom_active = False
            self._native_zoom_accum = 0.0
            return False
        return True

    def _handle_native_gesture(self, event) -> bool:
        """Handle macOS trackpad pinch-to-zoom.

        Qt reports pinch as a series of ZoomNativeGesture events carrying a
        fractional scale change.  Those are accumulated the same way wheel deltas
        are, so a slow pinch still produces steady, whole-point size changes.

        Windows delivers no such events, so this is inert there.
        """
        gesture = event.gestureType()
        if gesture == Qt.NativeGestureType.BeginNativeGesture:
            self._native_zoom_active = True
            self._native_zoom_accum = 0.0
            self._last_native_zoom_ts = time.monotonic()
            return True
        if gesture == Qt.NativeGestureType.EndNativeGesture:
            self._native_zoom_active = False
            self._native_zoom_accum = 0.0
            self._last_native_zoom_ts = 0.0
            return True
        if gesture == Qt.NativeGestureType.ZoomNativeGesture:
            # A stalled pinch is a finished pinch; start fresh rather than
            # adding to magnification banked before the gap.
            if self._native_zoom_active and not self._native_pinch_in_progress():
                self._native_zoom_accum = 0.0
            self._native_zoom_active = True
            self._last_native_zoom_ts = time.monotonic()

            value = float(event.value())
            # Reversing the pinch discards magnification banked the other way, so
            # pinching back in responds at once instead of first undoing travel.
            if value and self._native_zoom_accum and (value > 0) != (self._native_zoom_accum > 0):
                self._native_zoom_accum = 0.0
            self._native_zoom_accum += value

            per_step = self._PINCH_MAGNIFICATION_PER_STEP
            steps = int(self._native_zoom_accum / per_step)
            if steps:
                cap = self._PINCH_MAX_STEPS_PER_EVENT
                steps = max(-cap, min(cap, steps))
                self._native_zoom_accum -= steps * per_step
                handler = getattr(self.window(), "_apply_font_size_delta", None)
                if callable(handler):
                    handler(steps)
            return True
        return False

    def keyPressEvent(self, event):
        # Typing ends any pending triple click.
        self._clear_triple_click()
        if event.modifiers() & Qt.ControlModifier:
            key = event.key()
            plus_keys = [Qt.Key_Plus, Qt.Key_Equal]
            minus_keys = [Qt.Key_Minus, Qt.Key_Underscore]
            for attr in ("Key_KP_Add", "KeypadPlus"):
                extra = getattr(Qt, attr, None)
                if extra is not None:
                    plus_keys.append(extra)
            for attr in ("Key_KP_Subtract", "KeypadMinus"):
                extra = getattr(Qt, attr, None)
                if extra is not None:
                    minus_keys.append(extra)

            if key in tuple(plus_keys):
                handler = getattr(self.window(), "_change_font_size", None)
                if callable(handler):
                    handler(1)
                    event.accept()
                    return
            elif key in tuple(minus_keys):
                handler = getattr(self.window(), "_change_font_size", None)
                if callable(handler):
                    handler(-1)
                    event.accept()
                    return
        super().keyPressEvent(event)

        nav_keys = {
            Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
            Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown
        }
        if event.key() in nav_keys:
            handler = getattr(self.window(), "_clear_word_highlight_on_navigation", None)
            if callable(handler):
                handler()

    def focusOutEvent(self, event):
        self._clear_triple_click()
        super().focusOutEvent(event)
        handler = getattr(self.window(), "_clear_word_highlight_on_blur", None)
        if callable(handler):
            handler()

    def paste_plain_text(self):
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return
        mime = clipboard.mimeData()
        if mime and mime.hasText():
            text = mime.text()
            if text:
                self.insertPlainText(text)

    def insertFromMimeData(self, source):
        if source is not None:
            if QGuiApplication.keyboardModifiers() & Qt.ShiftModifier:
                if source.hasText():
                    text = source.text()
                    if text:
                        self.insertPlainText(text)
                        return
        super().insertFromMimeData(source)


# ---------------------
# Find / Replace dialog
# ---------------------
class FindReplaceDialog(QDialog):
    find_next = Signal(str)
    replace = Signal(str, str)
    replace_all = Signal(str, str)
    closed = Signal()

    def __init__(self, parent=None, *, replace_enabled: bool = False):
        super().__init__(parent)
        self._replace_enabled = bool(replace_enabled)
        self.setWindowTitle("Replace" if self._replace_enabled else "Find")
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(420)

        self.find_edit = QLineEdit(self)
        self.find_edit.returnPressed.connect(self._emit_find_next)

        form_layout = QGridLayout()
        form_layout.addWidget(QLabel("Find what:"), 0, 0)
        form_layout.addWidget(self.find_edit, 0, 1)

        self.replace_edit = None
        if self._replace_enabled:
            self.replace_edit = QLineEdit(self)
            self.replace_edit.returnPressed.connect(self._emit_replace)
            form_layout.addWidget(QLabel("Replace with:"), 1, 0)
            form_layout.addWidget(self.replace_edit, 1, 1)

        tip_text = "ℹ️ <a href=\"#\">Escape sequences…</a>"
        self.tip_label = QLabel(tip_text, self)
        self.tip_label.setStyleSheet("color: #888888;")
        self.tip_label.setWordWrap(True)
        self.tip_label.setTextFormat(Qt.RichText)
        self.tip_label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.tip_label.setOpenExternalLinks(False)
        self.tip_label.linkActivated.connect(self._show_escape_help)
        tip_row = 1 if not self._replace_enabled else 2
        form_layout.addWidget(self.tip_label, tip_row, 0, 1, 2)

        self.find_next_btn = QPushButton("Find Next", self)
        self.cancel_btn = QPushButton("Close", self)

        button_layout = QVBoxLayout()
        button_layout.addWidget(self.find_next_btn)

        self.replace_btn = None
        self.replace_all_btn = None
        if self._replace_enabled:
            self.replace_btn = QPushButton("Replace", self)
            self.replace_all_btn = QPushButton("Replace All", self)
            button_layout.addWidget(self.replace_btn)
            button_layout.addWidget(self.replace_all_btn)

        button_layout.addWidget(self.cancel_btn)
        button_layout.addStretch(1)

        main_layout = QHBoxLayout()
        main_layout.addLayout(form_layout, 1)
        main_layout.addLayout(button_layout)
        self.setLayout(main_layout)

        self.find_next_btn.clicked.connect(self._emit_find_next)
        self.cancel_btn.clicked.connect(self.hide)
        if self._replace_enabled and self.replace_btn and self.replace_all_btn:
            self.replace_btn.clicked.connect(self._emit_replace)
            self.replace_all_btn.clicked.connect(self._emit_replace_all)

        self.find_next_btn.setDefault(True)

    def _show_escape_help(self, _link: str = "") -> None:
        sequences = [
            ("\\n", "newline"),
            ("\\r", "carriage return"),
            ("\\t", "tab"),
            ("\\f", "form feed"),
            ("\\v", "vertical tab"),
            ("\\0", "null character"),
            ("\\\\", "literal backslash"),
            ("\\xHH", "byte value (replace HH with two hex digits)"),
            ("\\u0000", "Unicode code point (replace digits with hex)")
        ]

        dialog = QDialog(self)
        dialog.setWindowTitle("Escape Sequences")
        dialog.setModal(True)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        parent_notepad = self.parent()
        if hasattr(parent_notepad, '_make_dialog_stylesheet'):
            dialog.setStyleSheet(parent_notepad._make_dialog_stylesheet())

        layout = QVBoxLayout()
        dialog.setLayout(layout)

        info_label = QLabel("Click a sequence to insert it into the selected field.", dialog)
        layout.addWidget(info_label)

        target_layout = QHBoxLayout()
        target_label = QLabel("Insert into:", dialog)
        target_layout.addWidget(target_label)

        button_group = QButtonGroup(dialog)
        find_radio = QRadioButton("Find", dialog)
        button_group.addButton(find_radio)
        target_layout.addWidget(find_radio)

        replace_radio = None
        if self.replace_edit is not None:
            replace_radio = QRadioButton("Replace", dialog)
            button_group.addButton(replace_radio)
            target_layout.addWidget(replace_radio)

        target_layout.addStretch(1)
        layout.addLayout(target_layout)

        default_to_replace = bool(self.replace_edit and self.replace_edit.hasFocus())
        if replace_radio:
            replace_radio.setChecked(default_to_replace)
            find_radio.setChecked(not default_to_replace)
        else:
            find_radio.setChecked(True)

        grid = QGridLayout()
        layout.addLayout(grid)

        focus_target = [self.find_edit]

        def resolve_target() -> QLineEdit:
            if replace_radio and replace_radio.isChecked() and self.replace_edit is not None:
                return self.replace_edit
            return self.find_edit

        def handle_insert(seq: str) -> None:
            target = resolve_target()
            focus_target[0] = target
            self._insert_escape_sequence(seq, target)

        for row, (seq, description) in enumerate(sequences):
            button = QPushButton(seq, dialog)
            button.clicked.connect(lambda _checked=False, s=seq: handle_insert(s))
            grid.addWidget(button, row, 0)
            desc_label = QLabel(description, dialog)
            grid.addWidget(desc_label, row, 1)

        button_box = QDialogButtonBox(QDialogButtonBox.Close, dialog)
        button_box.rejected.connect(dialog.reject)
        button_box.accepted.connect(dialog.accept)
        layout.addWidget(button_box)

        dialog.exec()

        target = focus_target[0]
        if target is not None:
            target.setFocus()

    def _insert_escape_sequence(self, sequence: str, target: Optional[QLineEdit] = None) -> None:
        if target is None:
            target = self.find_edit
        text = target.text()
        if target.hasSelectedText():
            start = target.selectionStart()
            end = start + len(target.selectedText())
            new_text = text[:start] + sequence + text[end:]
            target.setText(new_text)
            target.setCursorPosition(start + len(sequence))
        else:
            pos = target.cursorPosition()
            new_text = text[:pos] + sequence + text[pos:]
            target.setText(new_text)
            target.setCursorPosition(pos + len(sequence))

    def set_find_text(self, text: str) -> None:
        self.find_edit.setText(text)
        self.find_edit.selectAll()

    def set_replace_text(self, text: str) -> None:
        if self.replace_edit is None:
            return
        self.replace_edit.setText(text)
        self.replace_edit.selectAll()

    def focus_find_field(self) -> None:
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def focus_replace_field(self) -> None:
        if self.replace_edit is None:
            return
        self.replace_edit.setFocus()
        self.replace_edit.selectAll()

    def set_default_action(self, action: str) -> None:
        buttons = [self.find_next_btn, self.replace_btn, self.replace_all_btn, self.cancel_btn]
        for btn in buttons:
            if btn is not None:
                btn.setDefault(False)

        if action == "replace" and self.replace_btn is not None:
            self.replace_btn.setDefault(True)
            self.replace_btn.setFocus()
        elif action == "replace_all" and self.replace_all_btn is not None:
            self.replace_all_btn.setDefault(True)
            self.replace_all_btn.setFocus()
        else:
            self.find_next_btn.setDefault(True)
            self.find_next_btn.setFocus()

    def _emit_find_next(self) -> None:
        self.find_next.emit(self.find_edit.text())

    def _emit_replace(self) -> None:
        if self.replace_edit is None:
            return
        self.replace.emit(self.find_edit.text(), self.replace_edit.text())

    def _emit_replace_all(self) -> None:
        if self.replace_edit is None:
            return
        self.replace_all.emit(self.find_edit.text(), self.replace_edit.text())

    def showEvent(self, event):
        super().showEvent(event)
        self.raise_()
        self.activateWindow()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.closed.emit()


# Memo for word-script classification (Notepad._classify_word_script below).
# The answer is a pure function of the word, and prose repeats words heavily,
# so this collapses a per-character walk of every token into one dict lookup:
# measured 88 ms -> 6 ms over 250,000 tokens.
#
# Unlike the character memo below, the key space here is unbounded -- the memo
# keeps distinct words alive after the token list itself is discarded -- so it
# is capped.  On reaching the cap it stops inserting but keeps serving what it
# has ("freeze"), rather than clearing and refilling.  Both were measured on a
# deliberately pathological document (250,000 tokens, 162,137 distinct words,
# far past any cap): freeze 103 ms, clear-and-refill 113 ms, no memo at all
# 119 ms.  Freezing is both the faster of the two and the simpler, and it can
# never return a wrong answer -- the classification is pure, so a frozen memo
# costs speed, never correctness.
#
# Budget is counted in bytes rather than entries because a Tamil word costs
# ~76 bytes against an ASCII word's ~48, so an entry count calibrated on
# English would overshoot badly on exactly the documents Neight is built for.
_SCRIPT_MEMO: dict = {}
_SCRIPT_MEMO_MAX_BYTES = 4 * 1024 * 1024
_SCRIPT_MEMO_ENTRY_BYTES = 32   # measured dict-table cost per entry
_script_memo_bytes = 0
# The byte counter below is a non-atomic `+=` on a module global, so it assumes
# a single thread.  That holds today -- the counters run on the Qt main thread,
# and the three background workers in this file only write files or fetch a URL
# -- but the failure would be silent if that ever changed: lost increments read
# *low*, so the budget would quietly stop binding (measured 17.7% drift under
# eight threads).  len() is exact whatever happens, so this entry ceiling is the
# bound that survives.  73 bytes is the smallest charge any key can incur
# (sys.getsizeof("") + the table cost), which is what makes the ceiling safe to
# add: it can never cut in ahead of the byte budget for real words, binding at
# 57,456 entries where the byte budget binds at 52,428 for ASCII and 38,836 for
# Tamil, so single-threaded behaviour is untouched.  It bounds *entries* rather
# than bytes, so under a drifting counter the memo settles near the budget
# instead of growing without limit -- measured 4.36 MB against a 4 MB budget
# with eight threads.  A safety net, not a second budget.
_SCRIPT_MEMO_MAX_ENTRIES = _SCRIPT_MEMO_MAX_BYTES // 73


def _classify_word_script_uncached(word: str) -> str:
    """Whether `word` reads as Tamil, English or neither, by character majority."""
    tamil_count = 0
    english_count = 0
    for ch in word:
        code = ord(ch)
        if 0x0B80 <= code <= 0x0BFF:
            tamil_count += 1
        elif ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'):
            english_count += 1
    if tamil_count == 0 and english_count == 0:
        return "other"
    if tamil_count > english_count:
        return "tamil"
    if english_count > tamil_count:
        return "english"
    return "other"


def _classify_word_script_cached(word, _memo=_SCRIPT_MEMO):
    """_classify_word_script_uncached, memoised on `word` under a byte budget.

    Pure, so a concurrent caller can at worst duplicate work -- dict get/set are
    atomic under the GIL, and the value for a key never changes.  Verified over
    960,000 lookups across eight threads with zero incorrect results.
    """
    result = _memo.get(word)
    if result is None:
        result = _classify_word_script_uncached(word)
        global _script_memo_bytes
        if (_script_memo_bytes < _SCRIPT_MEMO_MAX_BYTES
                and len(_memo) < _SCRIPT_MEMO_MAX_ENTRIES):
            _memo[word] = result
            _script_memo_bytes += sys.getsizeof(word) + _SCRIPT_MEMO_ENTRY_BYTES
    return result


# Memo for the word-character test used by tokenisation (Notepad._is_word_char
# and _extract_word_spans below).  The test is a pure function of a single
# character, and a document draws on a few hundred distinct characters at most,
# so this turns one unicodedata.category() call *per character of the document*
# into one per distinct character.  Worth it because the tokeniser runs over the
# whole document every 250 ms while typing, and again per block whenever the
# Word Index Overlay rebuilds its cache.
_WORD_CHAR_MEMO: dict = {}


def _is_word_char_cached(ch, _memo=_WORD_CHAR_MEMO, _category=unicodedata.category):
    """unicodedata.category(ch) startswith L/N/M, memoised on ch."""
    result = _memo.get(ch)
    if result is None:
        result = _category(ch).startswith(("L", "N", "M"))
        _memo[ch] = result
    return result


class DocumentSaver(QObject):
    """Everything between "the text in the editor" and "it is on the disk".

    Three code paths used to write a user's file -- the manual save, the
    autosave worker and the failure copy -- each with its own idea of what to
    do when a write did not land.  The manual save opened a Save panel in the
    user's face; the autosave put up a modal dialog and switched itself off;
    whichever got there first decided what the user saw.  That is what turned a
    passing permission problem into a ruined afternoon, and it is why this
    class exists.

    One owner, one rule: **a write that does not land is queued, not
    announced.**  The text goes somewhere that cannot be refused, the write is
    tried again on a widening schedule, and the window says so in the status
    bar and the title without ever taking the keyboard away.  The only dialog
    left is at the one moment it genuinely matters -- closing a window whose
    text has not reached its file.

    Collaborators are passed in rather than reached for, so a saver can be
    tested without a window: ``text()`` returns the document as it stands,
    ``log(line)`` takes one line for the always-on autosave log,
    ``owns_document()`` says whether this window may write the shared file at
    all, and ``keep_copy(text, previous)`` puts the text somewhere safe and
    returns where it went.
    """

    wrote = Signal(str)          # bytes landed; the kind of save that did it
    dropped = Signal()           # a newer save had already won; nothing written
    deferred = Signal(object)    # nothing landed; the exception, now queued
    settled = Signal()           # a queued write finally landed

    # Emitted by the autosave worker thread; Qt delivers it on the UI thread,
    # which is where every piece of state below is read and written.
    # The int is the generation the write was started under.
    _finished = Signal(str, object, int)

    # Widening, then steady: the first few are close enough together that a
    # passing lock is absorbed before the user notices, and the last repeats
    # for as long as it must rather than hammering a grant that is truly gone.
    _BACKOFF_SECONDS = (5, 15, 45, 120, 300)

    # How long a write waits for one already in progress.  Waiting without a
    # limit froze the window for good when an autosave was stuck on a dead
    # network or cloud disk and the user then pressed Ctrl+S.  Giving up queues
    # the save instead, with an emergency copy, like any other refusal.
    _LOCK_WAIT_SECONDS = 3.0         # the user asked, and is watching
    _LOCK_WAIT_RETRY_SECONDS = 0.1   # a timer, on the UI thread, mid-sentence
    _LOCK_WAIT_WORKER_SECONDS = 30.0

    def __init__(self, *, text, log, owns_document, keep_copy, parent=None):
        super().__init__(parent)
        self._text = text
        self._log = log
        self._owns_document = owns_document
        self._keep_copy = keep_copy
        self.target = None      # the file as every display and Path() spells it
        self.grant = None       # the spelling Qt has the sandbox grant filed under
        self._generation = 0
        self._writing = False
        self._writer_generation = -1
        self._started_at = 0.0
        self._pending = False
        self._pending_error = None
        self._pending_copy = None
        self._attempts = 0
        self._writes = 0
        # Held across the actual write, so a manual save and the autosave
        # worker cannot be inside one at the same time; see _attempt.
        self._write_lock = threading.Lock()
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._retry_now)
        self._finished.connect(self._on_finished)

    # -- which document this saver is responsible for ----------------------
    def configure(self, target, grant=None) -> None:
        """Point the saver at a document.

        Changing documents abandons a queued write for the previous one: its
        text is already safe in an emergency copy, and retrying it against a
        file the window no longer has open would be writing behind the user's
        back.
        """
        new_target = str(target) if target else None
        new_grant = str(grant) if grant else new_target
        if new_target == self.target and new_grant == self.grant:
            # Called on the way through every save, so the same document twice
            # has to be free of side effects -- otherwise the write counter
            # below resets on each save and stops meaning anything.
            return
        if self.target is not None and new_target != self.target:
            self.clear_pending()
        self.target = new_target
        self.grant = new_grant
        # Writes since this grant was minted.  configure() is called at exactly
        # the moments a fresh grant arrives -- an Open panel, a Save As, a
        # Finder hand-over -- so this counter answers the question that found
        # the bug in the first place: a grant that died had always served
        # exactly one write.  Keeping it means the next report can be read the
        # same way.
        self._writes = 0

    def invalidate(self) -> None:
        """Make any write now in flight drop its snapshot instead of landing."""
        self._generation += 1

    # -- what the window asks about ----------------------------------------
    def has_pending(self) -> bool:
        return self._pending

    def pending_copy(self):
        return self._pending_copy

    def pending_error(self):
        return self._pending_error

    def writing(self) -> bool:
        return self._writing

    def started_at(self) -> float:
        return self._started_at

    def writes_since_grant(self) -> int:
        """How many writes the current permission has served.

        The field that identified the cloud-folder bug: a grant about to be
        withdrawn had always served exactly one.  Read by Debug Info.
        """
        return self._writes

    # -- doing the work ----------------------------------------------------
    def _attempt(self, text: str, kind: str, generation: int, target, grant,
                 wait: float = _LOCK_WAIT_SECONDS):
        """One write.  Returns (landed, superseded, exception).

        ``target`` and ``grant`` are passed in rather than read from self: this
        runs on the autosave worker as well as the UI thread, and configure()
        can reassign both while a write is in flight -- a Save As, an Open or a
        New in the seconds a cloud write can take.  Reading them here would
        write the previous document's snapshot into the newly chosen file.

        The lock makes the writes serial.  Not belt and braces: on the
        sandboxed route a write is an open-truncate-write on the final path and
        ``should_commit`` is consulted *before* the open, so bumping the
        generation cannot stop a worker already inside its write loop.  Two
        writers there interleave from offset zero, and the older snapshot can
        be the one that finishes last.  Serialising costs a manual save up to
        ``wait`` seconds of an in-flight autosave, and makes the last writer the
        newest text, always: a save that gives up waiting is queued, and its
        retry goes through this same lock.
        """
        route = []
        if not self._write_lock.acquire(timeout=wait):
            exc = TimeoutError("an earlier save of this file has not finished")
            self._log(self._describe(kind, ["busy"], f"failed {exc!r}", target))
            return False, False, exc
        try:
            self._writes += 1
            try:
                committed = _write_user_text(
                    target, text, grant_path=grant, route=route,
                    should_commit=lambda: generation == self._generation,
                )
            except Exception as exc:
                self._log(self._describe(kind, route, f"failed {exc!r}", target))
                return False, False, exc
        finally:
            self._write_lock.release()
        self._log(self._describe(kind, route, "ok" if committed else "superseded", target))
        return committed, not committed, None

    def _describe(self, kind, route, outcome, target=None) -> str:
        """One log line per write, in the always-on autosave log.

        The route is the load-bearing field: "folder-grant" means the durable
        permission carried it and the write was atomic, "qfile" means Qt's
        bookmark resolved, "qfile-revived" means it had been refused and
        Neight's own bookmark got it back without troubling anybody, and
        "denied (...)" means nothing worked and it is queued.  That is what a
        signed build can be read for, instead of guessing.
        """
        return (f"SAVE: {kind} outcome={outcome} "
                f"route={route[0] if route else 'none'} "
                f"owns-document={'yes' if self._owns_document() else 'no'} "
                f"writes-since-grant={self._writes} attempt={self._attempts + 1} "
                f"path={(target if target is not None else self.target)!r}")

    def save_now(self, kind: str = "manual") -> bool:
        """Write the document now, on this thread.  Never raises.

        Returns whether the bytes are on the disk.  False means the write has
        been queued and the window should say so quietly; it does not mean the
        text is in danger, because an emergency copy is written first.
        """
        if not self.target:
            return False
        # A manual save supersedes an autosave still in flight, so that older
        # snapshot is dropped rather than landing on top of these bytes.
        self.invalidate()
        landed, superseded, exc = self._attempt(
            self._text(), kind, self._generation, self.target, self.grant)
        if landed or superseded:
            self._succeeded(kind)
            return True
        self._defer(exc)
        return False

    def save_background(self) -> bool:
        """Autosave on a worker thread, so a slow disk never stalls typing.

        Returns whether a write was actually started.  The caller clears the
        document's modified flag optimistically, and must only do so when the
        answer is yes: every early return below leaves the document genuinely
        unsaved, and a flag cleared for a write that never happened is how the
        newest text goes missing with nothing asking about it.
        """
        if not self.target or self._writing or self._pending:
            # Already writing, or a retry is scheduled that will write the
            # current text anyway -- a tick now would only duplicate it.
            return False
        if not self._owns_document():
            return False
        text = self._text()
        self.invalidate()
        generation = self._generation
        # Captured here, on the UI thread, for the reasons in _attempt.
        target, grant = self.target, self.grant
        self._writing = True
        self._writer_generation = generation
        self._started_at = time.monotonic()

        def _worker():
            landed, superseded, exc = self._attempt(
                text, "autosave", generation, target, grant,
                self._LOCK_WAIT_WORKER_SECONDS)
            if superseded:
                self._finished.emit("", None, generation)
            else:
                self._finished.emit("autosave", None if landed else exc, generation)

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def _on_finished(self, kind: str, exc, generation: int) -> None:
        if generation == self._writer_generation:
            self._writing = False
            self._started_at = 0.0
        if not kind or generation != self._generation:
            # Something newer has happened since this write began.  Even if its
            # bytes landed they are old text, so they must not mark the document
            # saved, nor delete the emergency copy of a save still queued.
            self.dropped.emit()
        elif exc is None:
            self._succeeded(kind)
        else:
            self._defer(exc)

    def flush(self, wait: float = _LOCK_WAIT_SECONDS) -> bool:
        """One more attempt right now, for the moment before a window closes."""
        if not self._pending:
            return True
        self._retry.stop()
        self.invalidate()
        landed, superseded, exc = self._attempt(
            self._text(), "catch-up", self._generation, self.target, self.grant,
            wait)
        if landed or superseded:
            self._succeeded("catch-up")
            return True
        self._defer(exc if exc is not None else self._pending_error)
        return False

    def _retry_now(self) -> None:
        if not self._pending:
            return
        if not self.target:
            # Nothing left to write to.  Clearing rather than returning: a
            # queue that can never drain keeps "(not saved yet)" in the title
            # for ever and makes every close, New and Open ask about a file
            # that is gone.  The emergency copy stays on disk regardless.
            self._log("SAVE: queued write dropped, its document is gone")
            self.clear_pending()
            return
        if not self._owns_document():
            # Another window owns the file now.  Keep the copy, keep waiting,
            # and do not overwrite what that window has been typing.
            self._log(f"SAVE: catch-up held back, another window owns {self.target!r}")
            self._schedule_retry()
            return
        self.flush(self._LOCK_WAIT_RETRY_SECONDS)

    def _succeeded(self, kind: str) -> None:
        was_pending = self._pending
        self._retry.stop()
        self._pending = False
        self._attempts = 0
        self._pending_error = None
        copy = self._pending_copy
        self._pending_copy = None
        if was_pending and copy is not None:
            # The file is current again, so the emergency copy is now only
            # clutter in a folder the user can open from the File menu.
            try:
                Path(copy).unlink()
            except OSError:
                pass
        self.wrote.emit("catch-up" if was_pending else kind)
        if was_pending:
            self.settled.emit()

    def _defer(self, exc) -> None:
        """Keep the text safe, arrange another attempt, tell the window."""
        self._pending_error = exc
        try:
            # The *current* text, not the snapshot that failed: the user has
            # kept typing, and the newer text is the one worth keeping.  The
            # same file is rewritten on every attempt rather than a new one
            # each time, so a bad afternoon leaves one copy, not thirty.
            self._pending_copy = self._keep_copy(self._text(), self._pending_copy)
        except Exception as copy_exc:
            self._log(f"SAVE: emergency copy failed ({copy_exc!r})")
        self._pending = True
        self._attempts += 1
        self._schedule_retry()
        self.deferred.emit(exc)

    def _schedule_retry(self) -> None:
        index = min(max(self._attempts, 1), len(self._BACKOFF_SECONDS)) - 1
        seconds = self._BACKOFF_SECONDS[index]
        self._retry.start(int(seconds * 1000))
        self._log(f"SAVE: queued, next attempt in {seconds}s path={self.target!r}")

    def clear_pending(self) -> None:
        """Forget a queued write.  The emergency copy is deliberately kept."""
        self._retry.stop()
        self._pending = False
        self._attempts = 0
        self._pending_error = None
        self._pending_copy = None

    def abandon_write(self) -> None:
        """Declare an in-flight write hung; its snapshot must never land."""
        self._writing = False
        self._started_at = 0.0
        self.invalidate()


# ---------------------
# Main window
# ---------------------
class Notepad(QMainWindow):
    # Saves of the user's file are marshalled back to the UI thread by
    # DocumentSaver's own signals; these two are the recovery writer's, which
    # is a different thing: a copy of an *untitled* document, kept in the app's
    # own folder where no permission can be withdrawn.
    _recovery_succeeded = Signal(str)     # str = path written by the recovery worker
    _recovery_failed = Signal()           # recovery write failed (always silent)

    def __init__(self, initial_file: Optional[str] = None, restore_last_session: bool = True):
        super().__init__()
        self.setWindowTitle("Untitled - Neight")
        self.resize(1000, 650)
        self.setMinimumWidth(520)  # Ensures the right-pinned Settings menu is never cut off

        self.settings = SettingsManager()
        self.default_directory = _default_start_directory()
        self._restore_maximized = False
        self._initial_file = initial_file
        self._restore_last_session = bool(restore_last_session)
        self._last_session_file = None

        self.editor = CodeEditor(self)

        # Markdown preview lives beside the editor in an adjustable splitter.
        # The editor keeps its own line-number area and Word Index overlay as
        # child widgets, so re-parenting it into the splitter is safe.
        self.preview = MarkdownPreview(self)
        self.preview.blocked.connect(lambda url: self.status.showMessage(
            f"Not opened — the preview only follows web and email links: {url}", 5000))
        self.preview.setVisible(False)
        self.preview.setObjectName("markdownPreview")

        self.editor_splitter = QSplitter(Qt.Horizontal, self)
        self.editor_splitter.addWidget(self.editor)
        self.editor_splitter.addWidget(self.preview)
        self.editor_splitter.setCollapsible(0, False)
        self.editor_splitter.setCollapsible(1, False)
        # Both panes share width growth evenly when the window is resized.
        self.editor_splitter.setStretchFactor(0, 1)
        self.editor_splitter.setStretchFactor(1, 1)
        self.editor_splitter.setChildrenCollapsible(False)
        self.setCentralWidget(self.editor_splitter)

        self._markdown_preview_visible = False
        self._preview_split_sizes: list[int] = []
        # Debounce so the preview re-renders once the user pauses, not on every
        # keystroke; above PREVIEW_LIVE_LIMIT_CHARS it stops re-rendering live.
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(300)
        self._preview_timer.timeout.connect(self._refresh_markdown_preview)
        self._preview_live = True
        self._preview_stale = False

        self.status = QStatusBar(self)
        self.setStatusBar(self.status)
        # Give the status bar a fallback font stack: the system UI font first,
        # then a Tamil-capable font.  Qt only falls back per-run to the second
        # family when the first one lacks glyphs for that script, so ordinary
        # Latin status text keeps using the system UI font (San Francisco on
        # macOS, Segoe UI on Windows) and only Tamil runs pick up the fallback.
        # An earlier version set the Tamil font as the *sole* family, which
        # also replaced the Latin glyphs — Tamil Sangam MN's digits and Latin
        # letters don't match San Francisco, so ordinary status text looked
        # visibly different from the rest of the UI.
        _sb_tamil_font_name = (
            "Nirmala UI" if sys.platform == "win32"
            else "Tamil Sangam MN" if sys.platform == "darwin"
            else None
        )
        if _sb_tamil_font_name:
            _sb_font = QFont()
            _sb_font.setFamilies([QGuiApplication.font().family(), _sb_tamil_font_name])
            _sb_ui_pt = QGuiApplication.font().pointSize()
            if _sb_ui_pt > 0:
                _sb_font.setPointSize(_sb_ui_pt)
            self.status.setFont(_sb_font)

        # Status widgets — each has a fixed minimumWidth so toggling one never
        # shifts the others sideways.  Visibility is controlled by the Format ▸
        # Status Bar menu; widths are sized to their widest possible content.
        _fm = self.fontMetrics()
        self.word_match_label = QLabel("", self)
        self.word_match_label.setMinimumWidth(_fm.horizontalAdvance("Matches: 0000"))

        # Three separate labels so each can be hidden independently
        self.words_label = ClickableLabel("", self)
        self.words_label.setToolTip("Toggle Word Index overlay")
        self.words_label.setMinimumWidth(_fm.horizontalAdvance("Words: 000000"))
        self.sentences_label = QLabel("", self)
        self.sentences_label.setMinimumWidth(_fm.horizontalAdvance("Sentences: 00000"))
        self.chars_label = QLabel("", self)
        self.chars_label.setMinimumWidth(_fm.horizontalAdvance("Chars: 0000000"))

        self.line_label = QLabel("", self)
        self.line_label.setMinimumWidth(_fm.horizontalAdvance("Ln 000000"))
        self.col_label = QLabel("", self)
        self.col_label.setMinimumWidth(_fm.horizontalAdvance("Col 0000"))

        self.reading_time_label = QLabel("", self)
        self.reading_time_label.setMinimumWidth(_fm.horizontalAdvance("Read: 000 min | Ta 100% En 100%"))
        self.layout_label = QLabel(get_current_layout_label(), self)

        self.status.addPermanentWidget(self.reading_time_label)
        self.status.addPermanentWidget(self.word_match_label)
        self.status.addPermanentWidget(self.words_label)
        self.status.addPermanentWidget(self.sentences_label)
        self.status.addPermanentWidget(self.chars_label)
        self.status.addPermanentWidget(self.line_label)
        self.status.addPermanentWidget(self.col_label)
        self.status.addPermanentWidget(self.layout_label)

        # Legacy alias so existing code that references count_label still compiles
        self.count_label = self.words_label

        self._find_dialog = None
        self._replace_dialog = None
        self._last_find = ""
        self._last_find_raw = ""
        self._last_replace = ""
        self._last_replace_raw = ""
        self._progress_bar = None
        self._word_highlight_selections = []
        self._current_highlight_word = None
        self._base_extra_selections = []

        self.current_path = None
        # The path string exactly as it arrived from the Open/Save panel, from
        # a Finder hand-over, or from settings.  current_path is the normalised
        # form every display and Path() call wants; inside the sandbox Qt looks
        # its stored grant up by the *incoming* fileName, so writes must use
        # this one instead.  See _io_path() and the sandbox section above.
        self._grant_path: Optional[str] = None
        # Advisory ownership of the open document; see _acquire_document_lock.
        self._document_lock = None
        self._recovery_path: Optional[Path] = None
        self._recovery_in_progress = False
        # Set when the "could not even keep a copy" dialog has been shown for
        # the current episode, so a retry every few minutes does not reopen it.
        self._copy_failure_reported = False
        # What _maybe_save_changes is being asked on behalf of: "close", "new"
        # or "open".  Only the wording of the pending-save question depends on
        # it; see _ask_about_pending_save.
        self._pending_save_context = "close"
        # One owner for every write of the user's file; see DocumentSaver.
        self.saver = DocumentSaver(
            text=lambda: self.editor.documentText(),
            log=self._write_autosave_log,
            owns_document=self._holds_document_lock,
            keep_copy=self._write_failure_copy,
            parent=self,
        )
        self.saver.wrote.connect(self._on_save_landed)
        self.saver.dropped.connect(self._on_save_superseded)
        self.saver.deferred.connect(self._on_save_deferred)
        self.saver.settled.connect(self._on_save_settled)
        # The module-level writers retry a write that failed for a passing
        # reason; this is how that retry reaches the log the user can read.
        _set_retry_logger(self._write_autosave_log)
        # Neight's own record of what it is allowed to write.  Inert off the
        # sandboxed build, so this costs a method call on Windows.
        _sandbox_grants.attach(
            lambda: Notepad._get_app_data_dir() / "grants.json",
            self._write_autosave_log)
        _sandbox_grants.load()
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self._autosave)
        self.autosave_enabled = False
        
        # Keyboard layout switching state
        # Detect the current system layout without switching anything.
        self._current_layout = get_current_layout()  # 0 = English India, 1 = Tamil Anjal
        self._ctrl_press_time = 0  # For double Ctrl detection
        self._ctrl_press_timer = QTimer(self)
        self._ctrl_press_timer.setSingleShot(True)
        self._ctrl_press_timer.timeout.connect(self._reset_ctrl_press)
        # True when Ctrl/Meta was held while a non-modifier key was pressed (i.e. used
        # as part of a chord like Cmd+S or Cmd+.).  The subsequent Ctrl/Meta release
        # must NOT be counted toward the double-Ctrl quick-switch detection.
        self._ctrl_used_as_modifier = False
        # Install an application-level event filter so we can observe key
        # events BEFORE Qt's shortcut dispatch consumes them.  Without this,
        # chord key-presses like Cmd+S never reach Notepad.keyPressEvent
        # because the matching QAction shortcut fires first and swallows the
        # event — leaving the subsequent Cmd key-release to be misinterpreted
        # as a single Ctrl tap and (combined with any later Ctrl release)
        # triggering the unwanted layout quick-switch.
        try:
            _app = QApplication.instance()
            if _app is not None:
                _app.installEventFilter(self)
        except Exception:
            pass

        # Keyboard quick switch settings (defaults; overridden properly in _load_preferences)
        self._quick_switch_enabled = True
        self._force_anjal_english = True
        self._installed_imes = []  # Populated in _load_preferences

        # Appearance (defaults; overridden in _load_preferences)
        self._appearance_theme_mode = "follow_os"
        self._appearance_custom_bg = "#202124"
        self._appearance_custom_fg = "#f1f3f4"
        self._line_spacing_preset = "single_line"

        # Status bar counter caches.  _doc_counts holds the last whole-document
        # counts so a selection change can render "N of Total" without
        # recounting the document; _sel_counts does the same for the selection,
        # or is None when nothing is selected.  Both hold finished values only
        # (ints and the rendered reading-time string) — never the text or the
        # token list.  _doc_revision is the document revision those counts were
        # taken at, so an unchanged document is never recounted.
        self._doc_counts = None
        self._doc_counts_flags = None
        self._doc_revision = None
        self._sel_counts = None
        # Which reserved-width set the counters currently use (see
        # _apply_counter_widths).  None until first applied.
        self._counter_widths_wide = None

        # Status bar item visibility (defaults; overridden in _load_preferences)
        self._status_show_words = True
        self._status_show_sentences = True
        self._status_show_chars = True
        self._status_show_line = True
        self._status_show_col = True

        # Scroll bar
        self._auto_hide_scrollbar = False

        # Experimental features (defaults; overridden in _load_preferences)
        self._unicode_substring_highlight = False
        self._reading_time_enabled = False
        self._word_index_enabled = False
        self._word_index_adaptive_density = True
        self._word_index_backdrop_opacity_dark = 78
        self._word_index_backdrop_opacity_light = 70
        self._word_index_text_opacity = 255
        self._word_index_halo_opacity_dark = 230
        self._word_index_halo_opacity_light = 245
        self._word_index_color = "white"
        self._word_index_alignment = "right"
        self._word_index_top_margin = 20
        self._tamil_reading_wpm = 150
        self._english_reading_wpm = 250
        self._google_search_url_prefix = DEFAULT_GOOGLE_SEARCH_URL_PREFIX
        self._sorkuvai_search_url_prefix = DEFAULT_SORKUVAI_SEARCH_URL_PREFIX

        # Debounce expensive status computations during rapid typing/deletions.
        self._status_update_timer = QTimer(self)
        self._status_update_timer.setSingleShot(True)
        self._status_update_timer.timeout.connect(self._update_status_bar)

        # Selection counts appear on a delay but disappear instantly.  Dragging,
        # double-clicking and shift-arrowing all fire selectionChanged
        # continuously; 250 ms (the same interval _schedule_status_update uses,
        # for the same reason) means a selection that comes and goes never
        # reaches the status bar.  Clearing a selection is handled immediately
        # instead — see _on_selection_changed_counts.
        self._selection_count_timer = QTimer(self)
        self._selection_count_timer.setSingleShot(True)
        self._selection_count_timer.setInterval(250)
        self._selection_count_timer.timeout.connect(self._update_selection_counts)

        # Debounce word-highlight scans on selectionChanged (collapses drag bursts).
        self._word_highlight_timer = QTimer(self)
        self._word_highlight_timer.setSingleShot(True)
        self._word_highlight_timer.setInterval(80)
        self._word_highlight_timer.timeout.connect(self._update_word_highlights)

        # In-memory cache of the settings dict — avoids a disk read on every save.
        self._settings_cache: dict = {}

        # Coalesces the settings write behind a zoom gesture so a fast scroll
        # produces one save rather than one per point of font size.
        self._font_size_save_timer = QTimer(self)
        self._font_size_save_timer.setSingleShot(True)
        self._font_size_save_timer.setInterval(400)
        self._font_size_save_timer.timeout.connect(self._save_preferences)

        # Set to True after a deliberate reset so closeEvent does not
        # overwrite the freshly-emptied settings file with stale in-memory state.
        self._settings_reset_pending: bool = False

        # True while _apply_settings_dict is running.  Suppresses _save_preferences()
        # so a half-applied window state can never be persisted — see the comment
        # on _apply_settings_dict for why this matters to multi-window font loss.
        self._applying_preferences: bool = False

        # Settings-write failure reporting (shown once per failure run, and in Debug Info).
        self._settings_save_warned: bool = False
        self._last_settings_save_error: str = ""

        # On-disk format of the currently open file.  Neight normalises to UTF-8
        # without a BOM on save, so these are kept to tell the user when saving
        # will change the file's representation.
        self._source_encoding: str = ""
        self._source_had_bom: bool = False
        self._source_newline: str = ""

        self._create_actions()
        self._create_menus()
        self._connect_signals()
        self._install_shortcuts()
        self._install_layout_shortcuts()

        self._startup_cancelled = False
        if not self._load_preferences():
            self._startup_cancelled = True
            return
        self._update_status_bar()
        self._update_export_menu_visibility()

        if initial_file:
            self._load_initial_path(initial_file)

        # Startup is not an edit.  Applying saved preferences resizes the
        # document margin and restyles blocks, and Qt counts each of those as a
        # content change, so the window used to open already flagged as
        # modified: File > Open on a freshly launched, empty Neight asked
        # whether to save a document nobody had touched.  Any file loaded above
        # cleared the flag itself as part of loading, so this only ever settles
        # what setup left behind.
        self.editor.document().setModified(False)
        self._update_title()

        # After the window is on screen, not during setup: the offer explains
        # itself and deserves a drawn window behind it rather than a grey
        # rectangle.  It asks at most once, ever.
        QTimer.singleShot(800, self._offer_writing_folders_setup)

    # --- UI setup ---
    def _create_actions(self):
        # File
        self.new_act = QAction("New", self)
        self.new_act.setShortcut(QKeySequence.New)  # Ctrl+N / Cmd+N

        self.new_window_act = QAction("New Window", self)
        if sys.platform == "darwin":
            self.new_window_act.setShortcut(QKeySequence("Meta+Shift+N"))
        else:
            self.new_window_act.setShortcut(QKeySequence("Ctrl+Shift+N"))

        self.open_act = QAction("Open…", self)
        self.open_act.setShortcut(QKeySequence.Open)  # Ctrl+O / Cmd+O

        self.save_act = QAction("&Save", self)
        self.save_act.setShortcut(QKeySequence.Save)  # Ctrl+S / Cmd+S

        self.save_as_act = QAction("Save &As…", self)
        self.save_as_act.setShortcut(QKeySequence("Ctrl+Shift+S"))

        self.export_text_pdf_act = QAction("Export Text to PDF…", self)
        self.export_md_pdf_act = QAction("Export Markdown to PDF…", self)

        # Markdown preview.  Qt maps Ctrl to Command automatically on macOS, so
        # one sequence gives Ctrl+Shift+M on Windows and Cmd+Shift+M on the Mac.
        self.markdown_preview_act = QAction("Preview", self, checkable=True)
        self.markdown_preview_act.setShortcut(QKeySequence("Ctrl+Shift+M"))
        self.markdown_preview_act.setToolTip(
            "Show the rendered Markdown beside the editor.\n"
            "Drag the divider to resize. Available for .md files."
        )
        self.markdown_refresh_preview_act = QAction("Refresh Preview", self)
        self.markdown_refresh_preview_act.setShortcut(QKeySequence("Ctrl+Shift+R"))
        self.markdown_refresh_preview_act.setToolTip(
            "Re-render the preview now. Used for large documents, where the "
            "preview stops updating as you type."
        )

        self.exit_act = QAction("E&xit", self)
        if sys.platform == "win32":
            self.exit_act.setShortcut(QKeySequence("Alt+F4"))
        else:
            self.exit_act.setShortcut(QKeySequence.Quit)

        # Edit
        self.undo_act = QAction("Undo", self)
        self.undo_act.setShortcut(QKeySequence.Undo)  # Ctrl+Z / Cmd+Z

        self.redo_act = QAction("Redo", self)
        self.redo_act.setShortcut(QKeySequence.Redo)  # Ctrl+Y / Shift+Cmd+Z

        self.cut_act = QAction("Cut", self)
        self.cut_act.setShortcut(QKeySequence.Cut)

        self.copy_act = QAction("Copy", self)
        self.copy_act.setShortcut(QKeySequence.Copy)

        self.paste_act = QAction("Paste", self)
        self.paste_act.setShortcut(QKeySequence.Paste)

        self.select_all_act = QAction("Select All", self)
        self.select_all_act.setShortcut(QKeySequence.SelectAll)

        # Find / Replace / Go To / Time-Date
        self.find_act = QAction("Find…", self)
        self.find_act.setShortcut(QKeySequence.Find)  # Ctrl+F / Cmd+F

        self.find_next_act = QAction("Find Next", self)
        self.find_next_act.setShortcut(QKeySequence("F3"))  # F3

        self.replace_act = QAction("Replace…", self)
        self.replace_act.setShortcut(QKeySequence.Replace)  # Ctrl+H

        self.replace_all_act = QAction("Replace All…", self)

        self.goto_act = QAction("Go To…", self)
        self.goto_act.setShortcut(QKeySequence("Ctrl+G"))

        self.time_date_act = QAction("Time/Date", self)
        self.time_date_act.setShortcut(QKeySequence("F5"))

        self.search_web_act = QAction("Search with Google", self)
        self.search_web_act.setShortcut(QKeySequence("Ctrl+E"))

        self.collapse_blank_lines_act = QAction("Collapse Blank Lines", self)
        self.insert_blank_lines_act = QAction("Insert Blank Lines", self)

        # Insert - Markdown heading actions
        self.insert_h1_act = QAction("Heading 1", self)
        self.insert_h1_act.setShortcut(QKeySequence("Ctrl+1"))
        
        self.insert_h2_act = QAction("Heading 2", self)
        self.insert_h2_act.setShortcut(QKeySequence("Ctrl+2"))
        
        self.insert_h3_act = QAction("Heading 3", self)
        self.insert_h3_act.setShortcut(QKeySequence("Ctrl+3"))
        
        self.insert_h4_act = QAction("Heading 4", self)
        self.insert_h4_act.setShortcut(QKeySequence("Ctrl+4"))
        
        self.insert_h5_act = QAction("Heading 5", self)
        self.insert_h5_act.setShortcut(QKeySequence("Ctrl+5"))
        
        self.insert_h6_act = QAction("Heading 6", self)
        self.insert_h6_act.setShortcut(QKeySequence("Ctrl+6"))
        
        self.insert_ul_act = QAction("Unordered List", self)
        self.insert_ol_act = QAction("Ordered List", self)
        self.insert_checkbox_act = QAction("Checkbox", self)
        
        # Insert - Text formatting actions
        self.insert_emphasis_act = QAction("Emphasis (Italic)", self)
        self.insert_emphasis_act.setShortcut(QKeySequence("Ctrl+I"))
        
        self.insert_strong_act = QAction("Strong (Bold)", self)
        self.insert_strong_act.setShortcut(QKeySequence("Ctrl+B"))
        
        self.insert_strong_emphasis_act = QAction("Strong Emphasis (Bold Italic)", self)
        self.insert_strong_emphasis_act.setShortcut(QKeySequence("Ctrl+Shift+B"))
        
        self.insert_highlight_act = QAction("Highlight", self)
        self.insert_strikethrough_act = QAction("Strikethrough", self)
        self.insert_quote_act = QAction("Quote", self)
        self.insert_code_block_act = QAction("Code Block", self)
        self.insert_code_block_act.setShortcut(QKeySequence("Ctrl+Shift+K"))
        
        # Insert - Special insertions
        self.insert_image_act = QAction("Image...", self)
        self.insert_hyperlink_act = QAction("Hyperlink...", self)
        self.insert_hyperlink_act.setShortcut(QKeySequence("Ctrl+K"))
        
        # Insert - Other markdown features
        self.insert_hr_act = QAction("Horizontal Rule", self)
        self.insert_table_act = QAction("Table Template", self)

        # Format
        self.wrap_act = QAction("Word Wrap", self, checkable=True)
        self.wrap_act.setChecked(True)

        self.line_numbers_act = QAction("Gutter Line Numbers", self, checkable=True)
        self.line_numbers_act.setChecked(True)
        self.line_numbers_act.setShortcut(QKeySequence("Ctrl+Shift+L"))

        # Status bar item visibility
        self.status_words_act = QAction("Word Count", self, checkable=True)
        self.status_words_act.setChecked(True)
        self.status_sentences_act = QAction("Sentence Count", self, checkable=True)
        self.status_sentences_act.setChecked(True)
        self.status_chars_act = QAction("Character Count", self, checkable=True)
        self.status_chars_act.setChecked(True)
        self.status_line_act = QAction("Cursor Line", self, checkable=True)
        self.status_line_act.setChecked(True)
        self.status_col_act = QAction("Cursor Column", self, checkable=True)
        self.status_col_act.setChecked(True)

        self.line_spacing_condensed_act = QAction("Condensed", self, checkable=True)
        self.line_spacing_single_act = QAction("Single Line", self, checkable=True)
        self.line_spacing_one_half_act = QAction("1.5 Lines", self, checkable=True)
        self.line_spacing_double_act = QAction("Double", self, checkable=True)
        self.line_spacing_triple_act = QAction("Triple", self, checkable=True)

        self.margin_5_act = QAction("5%", self)
        self.margin_5_act.setCheckable(True)
        self.margin_10_act = QAction("10%", self)
        self.margin_10_act.setCheckable(True)
        self.margin_15_act = QAction("15%", self)
        self.margin_15_act.setCheckable(True)
        self.margin_20_act = QAction("20%", self)
        self.margin_20_act.setCheckable(True)
        self.margin_25_act = QAction("25%", self)
        self.margin_25_act.setCheckable(True)
        self.margin_reset_act = QAction("Reset Margin", self)

        self.font_act = QAction("Font…", self)

        # Auto-save
        self.autosave_disabled_act = QAction("Disabled", self, checkable=True)
        self.autosave_2min_act = QAction("Every 2 minutes", self, checkable=True)
        self.autosave_5min_act = QAction("Every 5 minutes", self, checkable=True)
        self.autosave_15min_act = QAction("Every 15 minutes", self, checkable=True)
        self.autosave_30min_act = QAction("Every 30 minutes", self, checkable=True)

        # Settings
        self.appearance_act = QAction("Appearance...", self)
        self.keyboards_act = QAction("Language Switch…", self)
        # Only the sandboxed Store build has anything to grant, and only it can
        # lose a permission mid-session; on Windows and the direct download the
        # item would be a setting with nothing behind it.
        self.writing_folders_act = QAction("Writing Folders…", self)
        self.writing_folders_act.setToolTip(
            "Folders Neight may always save in.\n"
            "Granting a folder once keeps saving reliable for everything inside it."
        )
        self.writing_folders_act.setVisible(_macos_is_sandboxed())
        self.reopen_last_act = QAction("Continue where you left off", self, checkable=True)
        self.reopen_last_act.setChecked(True)  # default; overridden by _load_preferences
        self.reopen_last_act.setToolTip(
            "Reopens the last file you had open when Neight starts.\n"
            "Uncheck to always start with a new empty file."
        )

        # Scroll bar
        self.auto_hide_scrollbar_act = QAction("Auto-Hide Scrollbar", self, checkable=True)
        self.auto_hide_scrollbar_act.setChecked(False)

        # Advanced (experimental features)
        self.unicode_substring_highlight_act = QAction("Partial Word Highlighting", self, checkable=True)
        self.unicode_substring_highlight_act.setChecked(False)
        self.reading_time_act = QAction("Reading Time...", self)
        self.word_index_act = QAction("Word Index Overlay", self, checkable=True)
        self.word_index_act.setShortcut(QKeySequence("Ctrl+Shift+W"))
        self.normalize_unicode_act = QAction("Normalize Unicode (NFC)", self)

        # Help
        self.about_act = QAction("About", self)
        self.debug_info_act = QAction("Debug Info", self)
        self.releases_act = QAction("Neight on GitHub", self)
        self.releases_act.setToolTip(
            "Opens the Neight project page in your web browser.\n"
            "Neight never checks for updates on its own."
        )
        self.view_recovery_folder_act = QAction("View Recovery Folder", self)
        self.view_recovery_folder_act.setToolTip(
            "Open the Neight recovery folder in Finder (macOS) or Explorer (Windows)."
        )
        self.empty_recovery_act = QAction("Empty Recovery Folder", self)
        self.empty_recovery_act.setToolTip(
            "Delete all recovery-*.txt and recovery-*.md files from the Neight recovery folder."
        )
        self.solveli_act = QAction("Writer (சொல்வெளி) Mode", self)
        self.solveli_act.setToolTip(
            "Configures a set of preferred settings for professional Tamil writers: "
            "generous margins, double spacing, a large Tamil serif font, clean status bar, "
            "auto-save, word wrap, and Tamil Anjal typing layout."
        )
        self.engineer_act = QAction("Techie (நுட்பர்) Mode", self)
        self.engineer_act.setToolTip(
            "Applies a preset optimised for software engineers: all status bar counters on, "
            "gutter line numbers, single spacing, zero margins, a compact monospace-friendly "
            "Tamil sans font, auto-save every 2 minutes, and full session restore."
        )
        # Fix Tamil text rendering in menu items so Tamil glyphs match the system UI font
        # instead of falling back to a visually inconsistent font automatically chosen by Qt.
        _ui_pt = QGuiApplication.font().pointSize()
        if sys.platform == "win32":
            _tamil_menu_font = QFont("Nirmala UI")
        elif sys.platform == "darwin":
            _tamil_menu_font = QFont("Tamil Sangam MN")
        else:
            _tamil_menu_font = None
        if _tamil_menu_font is not None:
            if _ui_pt > 0:
                _tamil_menu_font.setPointSize(_ui_pt)
            self.solveli_act.setFont(_tamil_menu_font)
            self.engineer_act.setFont(_tamil_menu_font)
        self.save_as_solveli_preset_act = QAction("Writer Mode Preset", self)
        self.save_as_solveli_preset_act.setToolTip(
            "Save your current settings as the Writer Mode preset. "
            "Next time you choose Writer Mode, this preset will be loaded instead of the built-in defaults."
        )
        self.save_as_engineer_preset_act = QAction("Techie Mode Preset", self)
        self.save_as_engineer_preset_act.setToolTip(
            "Save your current settings as the Techie Mode preset. "
            "Next time you choose Techie Mode, this preset will be loaded instead of the built-in defaults."
        )

    def _create_menus(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("&File")
        file_menu.addAction(self.new_act)
        file_menu.addAction(self.new_window_act)
        file_menu.addAction(self.open_act)
        file_menu.addSeparator()
        file_menu.addAction(self.save_act)
        file_menu.addAction(self.save_as_act)
        file_menu.addSeparator()
        file_menu.addAction(self.export_text_pdf_act)
        file_menu.addAction(self.export_md_pdf_act)
        file_menu.addSeparator()
        file_menu.addAction(self.view_recovery_folder_act)
        file_menu.addAction(self.empty_recovery_act)
        file_menu.addSeparator()
        file_menu.addAction(self.exit_act)
        
        # Store file menu for later updates
        self.file_menu = file_menu

        edit_menu = menubar.addMenu("&Edit")
        edit_menu.addAction(self.undo_act)
        edit_menu.addAction(self.redo_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.cut_act)
        edit_menu.addAction(self.copy_act)
        edit_menu.addAction(self.paste_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.find_act)
        edit_menu.addAction(self.find_next_act)
        edit_menu.addAction(self.replace_act)
        edit_menu.addAction(self.replace_all_act)
        edit_menu.addAction(self.goto_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.search_web_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.select_all_act)
        edit_menu.addAction(self.time_date_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.collapse_blank_lines_act)
        edit_menu.addAction(self.insert_blank_lines_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.normalize_unicode_act)

        # Markdown menu
        insert_menu = menubar.addMenu("&Markdown")

        # Preview first: it acts on the whole document, unlike the insert
        # actions below which act at the cursor.
        insert_menu.addAction(self.markdown_preview_act)
        insert_menu.addAction(self.markdown_refresh_preview_act)
        insert_menu.addSeparator()

        # Headings submenu
        headings_menu = insert_menu.addMenu("Heading")
        headings_menu.addAction(self.insert_h1_act)
        headings_menu.addAction(self.insert_h2_act)
        headings_menu.addAction(self.insert_h3_act)
        headings_menu.addAction(self.insert_h4_act)
        headings_menu.addAction(self.insert_h5_act)
        headings_menu.addAction(self.insert_h6_act)
        
        insert_menu.addSeparator()
        insert_menu.addAction(self.insert_ul_act)
        insert_menu.addAction(self.insert_ol_act)
        insert_menu.addAction(self.insert_checkbox_act)
        
        insert_menu.addSeparator()
        insert_menu.addAction(self.insert_emphasis_act)
        insert_menu.addAction(self.insert_strong_act)
        insert_menu.addAction(self.insert_strong_emphasis_act)
        insert_menu.addAction(self.insert_highlight_act)
        insert_menu.addAction(self.insert_strikethrough_act)
        
        insert_menu.addSeparator()
        insert_menu.addAction(self.insert_quote_act)
        insert_menu.addAction(self.insert_code_block_act)
        
        insert_menu.addSeparator()
        insert_menu.addAction(self.insert_image_act)
        insert_menu.addAction(self.insert_hyperlink_act)
        
        insert_menu.addSeparator()
        insert_menu.addAction(self.insert_hr_act)
        insert_menu.addAction(self.insert_table_act)

        format_menu = menubar.addMenu("F&ormat")
        format_menu.addAction(self.font_act)
        format_menu.addAction(self.wrap_act)

        view_menu = menubar.addMenu("&View")
        line_spacing_menu = view_menu.addMenu("Line Spacing")
        line_spacing_menu.addAction(self.line_spacing_condensed_act)
        line_spacing_menu.addAction(self.line_spacing_single_act)
        line_spacing_menu.addAction(self.line_spacing_one_half_act)
        line_spacing_menu.addAction(self.line_spacing_double_act)
        line_spacing_menu.addAction(self.line_spacing_triple_act)
        margins_menu = view_menu.addMenu("Margins")
        margins_menu.addAction(self.margin_5_act)
        margins_menu.addAction(self.margin_10_act)
        margins_menu.addAction(self.margin_15_act)
        margins_menu.addAction(self.margin_20_act)
        margins_menu.addAction(self.margin_25_act)
        margins_menu.addSeparator()
        margins_menu.addAction(self.margin_reset_act)
        view_menu.addSeparator()
        view_menu.addAction(self.line_numbers_act)
        view_menu.addAction(self.word_index_act)
        view_menu.addAction(self.auto_hide_scrollbar_act)
        view_menu.addSeparator()
        view_menu.addAction(self.unicode_substring_highlight_act)
        view_menu.addSeparator()
        self._status_bar_menu = view_menu.addMenu("Status Bar")
        self._status_bar_menu.addAction(self.status_words_act)
        self._status_bar_menu.addAction(self.status_sentences_act)
        self._status_bar_menu.addAction(self.status_chars_act)
        self._status_bar_menu.addAction(self.reading_time_act)
        self._status_bar_menu.addSeparator()
        self._status_bar_menu.addAction(self.status_line_act)
        self._status_bar_menu.addAction(self.status_col_act)

        # Clicking anywhere on the status bar opens the Status Bar submenu
        def _status_bar_clicked(event):
            self._status_bar_menu.exec(event.globalPosition().toPoint())
        self.status.mousePressEvent = _status_bar_clicked

        settings_menu = menubar.addMenu("&Settings")
        settings_menu.addAction(self.reopen_last_act)
        settings_menu.addSeparator()
        settings_menu.addAction(self.appearance_act)
        save_preset_menu = settings_menu.addMenu("Save Current Settings to")
        save_preset_menu.addAction(self.save_as_solveli_preset_act)
        save_preset_menu.addAction(self.save_as_engineer_preset_act)
        settings_menu.addSeparator()
        settings_menu.addAction(self.keyboards_act)
        settings_menu.addAction(self.writing_folders_act)
        settings_menu.addSeparator()
        autosave_menu = settings_menu.addMenu("Auto-Save Interval")
        autosave_menu.addAction(self.autosave_disabled_act)
        autosave_menu.addAction(self.autosave_2min_act)
        autosave_menu.addAction(self.autosave_5min_act)
        autosave_menu.addAction(self.autosave_15min_act)
        autosave_menu.addAction(self.autosave_30min_act)

        help_menu = menubar.addMenu("&Help")
        help_menu.addAction(self.solveli_act)
        help_menu.addAction(self.engineer_act)
        help_menu.addSeparator()
        help_menu.addAction(self.debug_info_act)
        help_menu.addSeparator()
        help_menu.addAction(self.releases_act)
        help_menu.addAction(self.about_act)

    def _connect_signals(self):
        # File
        self.new_act.triggered.connect(self.new_file)
        self.new_window_act.triggered.connect(self.new_window)
        self.open_act.triggered.connect(self.open_file)
        self.save_act.triggered.connect(self.save_file)
        self.save_as_act.triggered.connect(self.save_file_as)
        self.export_text_pdf_act.triggered.connect(self._export_text_to_pdf)
        self.export_md_pdf_act.triggered.connect(self._export_markdown_to_pdf)
        self.markdown_preview_act.toggled.connect(self._toggle_markdown_preview)
        self.markdown_refresh_preview_act.triggered.connect(self._refresh_markdown_preview_now)
        self.editor_splitter.splitterMoved.connect(self._on_preview_splitter_moved)
        self.exit_act.triggered.connect(self.close)

        # Edit
        self.undo_act.triggered.connect(self.editor.undo)
        self.redo_act.triggered.connect(self.editor.redo)
        self.cut_act.triggered.connect(self.editor.cut)
        self.copy_act.triggered.connect(self.editor.copy)
        self.paste_act.triggered.connect(self.editor.paste)
        self.select_all_act.triggered.connect(self.editor.selectAll)
        self.find_act.triggered.connect(self.find_text)
        self.find_next_act.triggered.connect(self.find_next)
        self.replace_act.triggered.connect(self.replace_text)
        self.replace_all_act.triggered.connect(self.replace_all)
        self.goto_act.triggered.connect(self.goto_line)
        self.search_web_act.triggered.connect(self._search_web_shortcut)
        self.collapse_blank_lines_act.triggered.connect(self.collapse_blank_lines)
        self.insert_blank_lines_act.triggered.connect(self.insert_blank_lines)

        # Format
        self.wrap_act.toggled.connect(self._toggle_wrap)
        self.line_numbers_act.toggled.connect(self._toggle_line_numbers)
        self.status_words_act.toggled.connect(lambda v: self._toggle_status_item("words", v))
        self.status_sentences_act.toggled.connect(lambda v: self._toggle_status_item("sentences", v))
        self.status_chars_act.toggled.connect(lambda v: self._toggle_status_item("chars", v))
        self.status_line_act.toggled.connect(lambda v: self._toggle_status_item("line", v))
        self.status_col_act.toggled.connect(lambda v: self._toggle_status_item("col", v))
        self.margin_5_act.triggered.connect(lambda: self._set_text_margin_percent(5))
        self.margin_10_act.triggered.connect(lambda: self._set_text_margin_percent(10))
        self.margin_15_act.triggered.connect(lambda: self._set_text_margin_percent(15))
        self.margin_20_act.triggered.connect(lambda: self._set_text_margin_percent(20))
        self.margin_25_act.triggered.connect(lambda: self._set_text_margin_percent(25))
        self.margin_reset_act.triggered.connect(lambda: self._set_text_margin_percent(0))
        self.line_spacing_condensed_act.triggered.connect(lambda: self._set_line_spacing_preset("condensed"))
        self.line_spacing_single_act.triggered.connect(lambda: self._set_line_spacing_preset("single_line"))
        self.line_spacing_one_half_act.triggered.connect(lambda: self._set_line_spacing_preset("one_half_lines"))
        self.line_spacing_double_act.triggered.connect(lambda: self._set_line_spacing_preset("double"))
        self.line_spacing_triple_act.triggered.connect(lambda: self._set_line_spacing_preset("triple"))
        self.font_act.triggered.connect(self.change_font)

        # Auto-save
        self.autosave_disabled_act.triggered.connect(lambda: self._set_autosave_interval(0))
        self.autosave_2min_act.triggered.connect(lambda: self._set_autosave_interval(2))
        self.autosave_5min_act.triggered.connect(lambda: self._set_autosave_interval(5))
        self.autosave_15min_act.triggered.connect(lambda: self._set_autosave_interval(15))
        self.autosave_30min_act.triggered.connect(lambda: self._set_autosave_interval(30))
        self._recovery_succeeded.connect(self._on_recovery_success)
        self._recovery_failed.connect(self._on_recovery_failure)

        # Watchdog: fires every minute to release a background write that has
        # hung (an unresponsive network mount, a sync client that stopped
        # answering) so the next save is not blocked behind it for ever.
        self._autosave_watchdog = QTimer(self)
        self._autosave_watchdog.setInterval(60_000)
        self._autosave_watchdog.timeout.connect(self._autosave_watchdog_check)
        self._autosave_watchdog.start()

        # Time/Date
        self.time_date_act.triggered.connect(self.insert_time_date)

        # Insert - Headings
        self.insert_h1_act.triggered.connect(lambda: self._insert_heading(1))
        self.insert_h2_act.triggered.connect(lambda: self._insert_heading(2))
        self.insert_h3_act.triggered.connect(lambda: self._insert_heading(3))
        self.insert_h4_act.triggered.connect(lambda: self._insert_heading(4))
        self.insert_h5_act.triggered.connect(lambda: self._insert_heading(5))
        self.insert_h6_act.triggered.connect(lambda: self._insert_heading(6))
        
        # Insert - Lists
        self.insert_ul_act.triggered.connect(self._insert_unordered_list)
        self.insert_ol_act.triggered.connect(self._insert_ordered_list)
        self.insert_checkbox_act.triggered.connect(self._insert_checkbox)
        
        # Insert - Text formatting
        self.insert_emphasis_act.triggered.connect(self._insert_emphasis)
        self.insert_strong_act.triggered.connect(self._insert_strong)
        self.insert_strong_emphasis_act.triggered.connect(self._insert_strong_emphasis)
        self.insert_highlight_act.triggered.connect(self._insert_highlight)
        self.insert_strikethrough_act.triggered.connect(self._insert_strikethrough)
        self.insert_quote_act.triggered.connect(self._insert_quote)
        self.insert_code_block_act.triggered.connect(self._insert_code_block)
        
        # Insert - Special
        self.insert_image_act.triggered.connect(self._insert_image)
        self.insert_hyperlink_act.triggered.connect(self._insert_hyperlink)
        
        # Insert - Other
        self.insert_hr_act.triggered.connect(self._insert_horizontal_rule)
        self.insert_table_act.triggered.connect(self._insert_table)

        # Settings
        self.appearance_act.triggered.connect(self._show_appearance_dialog)
        self.reopen_last_act.toggled.connect(self._on_reopen_last_toggled)
        self.keyboards_act.triggered.connect(self._show_keyboards_dialog)
        self.writing_folders_act.triggered.connect(self._show_writing_folders)

        # Scroll bar
        self.auto_hide_scrollbar_act.toggled.connect(self._toggle_auto_hide_scrollbar)

        # Advanced (experimental features)
        self.reading_time_act.triggered.connect(self._show_reading_time_dialog)
        self.word_index_act.toggled.connect(self._toggle_word_index)
        self.normalize_unicode_act.triggered.connect(self._normalize_unicode_text)
        self.unicode_substring_highlight_act.toggled.connect(self._toggle_unicode_substring_highlight)

        # Help
        self.about_act.triggered.connect(self.show_about)
        self.debug_info_act.triggered.connect(self._show_debug_info)
        self.releases_act.triggered.connect(self._open_project_page)
        self.view_recovery_folder_act.triggered.connect(self._view_recovery_folder)
        self.empty_recovery_act.triggered.connect(self._empty_recovery_folder)
        self.solveli_act.triggered.connect(self._apply_solveli_preset)
        self.engineer_act.triggered.connect(self._apply_engineer_preset)
        self.save_as_solveli_preset_act.triggered.connect(self._save_as_solveli_preset)
        self.save_as_engineer_preset_act.triggered.connect(self._save_as_engineer_preset)

        # OS color-scheme change (Qt 6.5+) — re-apply theme when OS switches
        # light↔dark while Follow OS is active.  try/except is a no-op on Qt < 6.5.
        try:
            _app = QApplication.instance()
            if _app is not None:
                _app.styleHints().colorSchemeChanged.connect(
                    self._on_os_color_scheme_changed
                )
        except Exception:
            pass

        # Status updates
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.selectionChanged.connect(self._schedule_word_highlight_update)
        self.editor.selectionChanged.connect(self._on_selection_changed_counts)
        self.editor.cursorPositionChanged.connect(self._update_cursor_position_status)
        self.count_label.clicked.connect(self._toggle_word_index_from_status_label)

        # Update window title on modification
        self.editor.modificationChanged.connect(self._update_title)

    def showEvent(self, event):
        super().showEvent(event)
        if getattr(self, "_restore_maximized", False):
            self.setWindowState(self.windowState() | Qt.WindowMaximized)
            self._restore_maximized = False
    def eventFilter(self, watched, event):
        """Application-level filter that detects Ctrl/Meta chord usage.

        Qt's shortcut dispatch consumes matching key-press events (e.g. Cmd+S
        firing the save QAction) before they reach Notepad.keyPressEvent.
        That left the bare Cmd key-release looking like a single Ctrl tap and
        could trigger the double-Ctrl layout quick-switch on the *next* Cmd
        release (or even immediately, if the press_time window was still open).

        We catch the chord at the application level here: any non-modifier
        KeyPress / ShortcutOverride with Ctrl or Meta held, AND any Shortcut
        event, marks the next Ctrl/Meta release as 'consumed by a chord' so it
        is discarded by keyReleaseEvent.  We also reset _ctrl_press_time so a
        previously-armed first tap can't combine with the post-chord release.
        """
        try:
            etype = event.type()
            if etype == QEvent.Type.Shortcut:
                self._ctrl_used_as_modifier = True
                self._ctrl_press_time = 0
            elif etype in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
                key = event.key()
                if key not in (Qt.Key_Control, Qt.Key_Meta, Qt.Key_Shift,
                               Qt.Key_Alt, Qt.Key_AltGr):
                    if event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
                        self._ctrl_used_as_modifier = True
                        self._ctrl_press_time = 0
        except Exception:
            pass
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        """Track whether Ctrl/Meta is used as part of a shortcut chord.

        If a non-modifier key is pressed while Ctrl or Meta is held (e.g.
        Cmd+S, Cmd+., Cmd+Z …), mark _ctrl_used_as_modifier so the subsequent
        Ctrl/Meta key-release is not counted toward the double-Ctrl
        quick-switch detection.
        """
        key = event.key()
        _modifier_keys = (Qt.Key_Control, Qt.Key_Meta, Qt.Key_Shift, Qt.Key_Alt)
        if key not in _modifier_keys:
            mods = event.modifiers()
            if mods & (Qt.ControlModifier | Qt.MetaModifier):
                self._ctrl_used_as_modifier = True
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        """Detect double Ctrl press to toggle keyboard layout."""
        if sys.platform not in ("win32", "darwin"):
            super().keyReleaseEvent(event)
            return

        # Don't accumulate Ctrl presses while a file dialog is open —
        # releasing Ctrl to copy/paste in the filename field would otherwise
        # prime (or fire) the double-Ctrl quick switch.
        if getattr(self, '_in_file_dialog', False):
            super().keyReleaseEvent(event)
            return

        # Only track double-Ctrl presses when quick switch is enabled
        if event.key() in (Qt.Key_Control, Qt.Key_Meta):
            # If this release belongs to a chord (e.g. Cmd+S, Cmd+., Cmd+Z),
            # discard it — it must not count toward the double-Ctrl detection.
            if getattr(self, '_ctrl_used_as_modifier', False):
                self._ctrl_used_as_modifier = False
                super().keyReleaseEvent(event)
                return
            if getattr(self, '_quick_switch_enabled', False):
                current_time = time.time()

                # Second Ctrl release within 500 ms — trigger the switch
                if self._ctrl_press_time > 0 and (current_time - self._ctrl_press_time) < 0.5:
                    self._quick_switch()
                    self._ctrl_press_time = 0  # Reset
                    self._ctrl_press_timer.stop()
                else:
                    # First Ctrl release — open the detection window
                    self._ctrl_press_time = current_time
                    self._ctrl_press_timer.start(500)  # 500 ms timeout

        super().keyReleaseEvent(event)

    def _install_shortcuts(self):
        sequences = (
            (QKeySequence.ZoomIn, 1),
            (QKeySequence(Qt.CTRL | Qt.Key_Plus), 1),
            (QKeySequence(Qt.CTRL | Qt.Key_Equal), 1),
            (QKeySequence("Ctrl++"), 1),
            (QKeySequence("Ctrl+="), 1),
            (QKeySequence.ZoomOut, -1),
            (QKeySequence(Qt.CTRL | Qt.Key_Minus), -1),
            (QKeySequence(Qt.CTRL | Qt.Key_Underscore), -1),
            (QKeySequence("Ctrl+-"), -1),
            (QKeySequence("Ctrl+_"), -1),
        )

        self._font_shortcuts = []
        for sequence, delta in sequences:
            shortcut = QShortcut(sequence, self.editor)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda d=delta: self._change_font_size(d))
            self._font_shortcuts.append(shortcut)

        plain_paste_sequences = (
            QKeySequence("Shift+Ctrl+V"),
            QKeySequence("Shift+Insert"),
        )
        self._plain_paste_shortcuts = []
        for sequence in plain_paste_sequences:
            shortcut = QShortcut(sequence, self.editor)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.editor.paste_plain_text)
            self._plain_paste_shortcuts.append(shortcut)

    def _install_layout_shortcuts(self):
        """Install Ctrl+, and Ctrl+. for keyboard layout switching."""
        if sys.platform not in ("win32", "darwin"):
            return
        
        # Ctrl+, (comma) -> switch to English India
        shortcut_comma = QShortcut(QKeySequence("Ctrl+,"), self)
        shortcut_comma.setContext(Qt.ApplicationShortcut)
        shortcut_comma.activated.connect(lambda: self._toggle_keyboard_layout(0))
        
        # Ctrl+. (period/fullstop) -> switch to Tamil Anjal
        shortcut_period = QShortcut(QKeySequence("Ctrl+."), self)
        shortcut_period.setContext(Qt.ApplicationShortcut)
        shortcut_period.activated.connect(lambda: self._toggle_keyboard_layout(1))

    def _toggle_keyboard_layout(self, target_layout):
        """Switch to the first (0) or second (1) keyboard layout.

        In force mode (_force_anjal_english=True): always uses the auto-detected
        English / Tamil pair (ENGLISH_CHOICE / TAMIL_CHOICE).
        In dynamic mode (_force_anjal_english=False): uses the first two entries
        in the user's installed keyboard layout list, matching the behaviour of
        the double-Ctrl quick switch.
        """
        if sys.platform not in ("win32", "darwin"):
            return
        # Don't let application-level shortcuts interfere with file dialogs.
        if getattr(self, '_in_file_dialog', False):
            return

        self._current_layout = target_layout
        try:
            if getattr(self, '_force_anjal_english', True):
                # Force mode: use the auto-detected Tamil / English pair
                if target_layout == 0:
                    switch_to_english_india()
                    self.layout_label.setText(f"Keyboard: {ENGLISH_CHOICE_NAME}")
                else:
                    switch_to_tamil_anjal()
                    self.layout_label.setText(f"Keyboard: {TAMIL_CHOICE_NAME}")
            else:
                # Dynamic mode: use whatever the first two installed layouts are
                imes = getattr(self, '_installed_imes', [])
                if len(imes) > target_layout:
                    klid, name = imes[target_layout]
                    _activate_klid(klid)
                    self.layout_label.setText(f"Keyboard: {name}")
                else:
                    # Fallback: not enough layouts available — do nothing
                    pass
        except Exception:
            self.layout_label.setText("Keyboard: Error")

    def _quick_switch(self):
        """Execute the double-Ctrl quick language switch.

        In 'force' mode (force_anjal_english=True): always toggles between
        English India and Tamil Anjal, regardless of other installed layouts.
        In 'dynamic' mode (force_anjal_english=False): toggles between the
        first two layouts in the user's installed keyboard layout list.
        All errors are caught; the app never crashes from a failed switch.
        """
        if sys.platform not in ("win32", "darwin"):
            return
        if not getattr(self, '_quick_switch_enabled', False):
            return
        # Don't misfire while a file dialog is open.
        if getattr(self, '_in_file_dialog', False):
            return
        try:
            if getattr(self, '_force_anjal_english', True):
                # Force mode: toggle between English India (0) and Tamil Anjal (1)
                new_layout = 1 - self._current_layout
                self._toggle_keyboard_layout(new_layout)
            else:
                # Dynamic mode: toggle between the first two installed IMEs
                imes = getattr(self, '_installed_imes', [])
                if len(imes) < 2:
                    # Not enough layouts available — nothing to switch.
                    # (_quick_switch_enabled is always False at this point due to
                    # the startup check in _load_preferences, but guard explicitly
                    # here so no hardcoded Tamil/English layout is ever forced.)
                    return

                klid0, name0 = imes[0]
                klid1, name1 = imes[1]

                # Read the currently active layout identifier (platform-aware)
                current_klid = _get_current_klid()

                # Switch to the other layout in the pair
                if current_klid == _normalize_klid(klid0):
                    target_klid, target_name = klid1, name1
                    self._current_layout = 1
                else:
                    target_klid, target_name = klid0, name0
                    self._current_layout = 0

                try:
                    _activate_klid(target_klid)
                    self.layout_label.setText(f"Keyboard: {target_name}")
                except Exception:
                    self.layout_label.setText("Keyboard: Error")
        except Exception:
            # Safety net: never let a quick-switch failure crash the app
            pass

    def _reset_ctrl_press(self):
        """Reset the Ctrl press counter."""
        self._ctrl_press_time = 0

    def _update_export_menu_visibility(self):
        """Update export menu item visibility based on current file extension."""
        if self.current_path:
            ext = Path(self.current_path).suffix.lower()
            # Show "Export Text to PDF" only for .txt files
            self.export_text_pdf_act.setVisible(ext == '.txt' or ext == '')
            # Show "Export Markdown to PDF" only for .md files
            self.export_md_pdf_act.setVisible(ext in ['.md', '.markdown'])
        else:
            # No file saved yet - hide both export options
            self.export_text_pdf_act.setVisible(False)
            self.export_md_pdf_act.setVisible(False)
        # Preview follows the same extension rule as the Markdown export.
        self._update_markdown_preview_availability()

    # --- Core features ---
    def new_file(self):
        if not self._maybe_save_changes("new"):
            return
        self._clear_recovery_file()
        self.editor.clear()
        self._set_line_spacing_preset(getattr(self, '_line_spacing_preset', 'single_line'), save=False, show_status=False)
        _sandbox_grants.unpin(self._grant_path)
        self.current_path = None
        self._grant_path = None
        # A queued write belonged to the document being replaced.  Its text is
        # already in an emergency copy, and retrying it now would write behind
        # the user's back into a file this window no longer shows.
        self.saver.configure(None, None)
        self.saver.clear_pending()
        self._release_document_lock()
        # A new document carries no inherited on-disk format.
        self._source_encoding = ""
        self._source_had_bom = False
        self._source_newline = ""
        self.editor.document().setModified(False)
        self._update_title()
        self._update_status_bar()
        self._update_export_menu_visibility()
        self.status.showMessage("New document", 2000)

    def new_window(self):
        try:
            import subprocess
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--new-window-empty"]
            else:
                cmd = [sys.executable, str(Path(__file__).resolve()), "--new-window-empty"]

            popen_kwargs = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "close_fds": True,
            }

            if sys.platform == "win32":
                creationflags = 0
                creationflags |= getattr(subprocess, "DETACHED_PROCESS", 0)
                creationflags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                if creationflags:
                    popen_kwargs["creationflags"] = creationflags
                popen_kwargs["close_fds"] = False
            else:
                popen_kwargs["start_new_session"] = True

            subprocess.Popen(cmd, **popen_kwargs)
            self.status.showMessage("Opened a new Neight window", 2000)
        except Exception as e:
            QMessageBox.critical(self, "New Window Failed", f"Could not open a new window:\n{e}")

    # Maximum file size accepted for opening (50 MB). Prevents memory exhaustion
    # from a maliciously large or accidental binary file.
    _MAX_OPEN_FILE_BYTES: int = 50 * 1024 * 1024

    @staticmethod
    def _has_wide_ascii_nul_pattern(raw_bytes: bytes, width: int) -> bool:
        """Return whether ASCII-like wide text has the expected zero-byte lanes."""
        if len(raw_bytes) < width * 2 or len(raw_bytes) % width:
            return False
        for nonzero_lane in range(width):
            if all(
                raw_bytes[index] == 0
                for index in range(len(raw_bytes))
                if index % width != nonzero_lane
            ):
                return True
        return False

    def _open_file_path(self, path: Path | str, *, notify_errors: bool = True, show_status: bool = True) -> bool:
        try:
            path_obj = Path(path).expanduser()
        except Exception:
            if notify_errors:
                QMessageBox.critical(self, "Error", f"Invalid file path:\n{path}")
            return False

        # Inside the Mac App Store sandbox every byte of this file must move
        # through Qt, whose security-scoped file engine holds the grant the
        # Open panel produced -- Python's open() bypasses that engine and is
        # denied.  Outside the sandbox this is the plain Python read it always
        # was.
        sandboxed = _macos_is_sandboxed()
        # Qt keys the stored grant on the *incoming* fileName, so every Qt call
        # below gets the string exactly as it arrived.  path_obj has been
        # through Path(), which collapses "//" and "./" and rewrites a leading
        # "~" -- usually a no-op for a dialog-returned path, but precisely the
        # kind of mismatch that would miss the bookmark lookup.  It is still
        # what the non-sandboxed branch and every user-facing message use, and
        # the only form that can carry a "~" Qt would not expand.
        raw_path = str(path)
        qt_path = raw_path if (sandboxed and not raw_path.startswith("~")) else str(path_obj)
        if sandboxed:
            info = QFileInfo(qt_path)
            exists = info.exists() and info.isFile()
        else:
            info = None
            exists = path_obj.exists() and path_obj.is_file()
        if not exists:
            if notify_errors:
                QMessageBox.warning(self, "File Not Found", f"File not found:\n{path_obj}")
            return False

        try:
            if sandboxed:
                file_size = info.size()
            else:
                file_size = path_obj.stat().st_size
        except Exception as e:
            if notify_errors:
                QMessageBox.critical(self, "Error", f"Could not read file:\n{e}")
            return False

        if file_size > self._MAX_OPEN_FILE_BYTES:
            limit_mb = self._MAX_OPEN_FILE_BYTES // (1024 * 1024)
            actual_mb = file_size / (1024 * 1024)
            if notify_errors:
                QMessageBox.warning(
                    self,
                    "File Too Large",
                    f"This file is {actual_mb:.1f} MB, which exceeds the {limit_mb} MB limit.\n\n"
                    "Neight is a plain-text editor and is not designed for very large files.",
                )
            return False

        try:
            if sandboxed:
                raw_bytes = _sandbox_read_bytes(qt_path)
            else:
                raw_bytes = path_obj.read_bytes()
        except PermissionError as e:
            # The sandbox refused the read even through Qt, so no grant for
            # this path survives anywhere; the honest recovery is to let the
            # user point at the file again through the Open panel, which
            # produces a fresh one.  Say so, rather than reporting the errno.
            if notify_errors:
                if sandboxed:
                    QMessageBox.critical(
                        self,
                        "Permission Denied",
                        f"macOS did not grant Neight access to:\n{path_obj}\n\n"
                        "Choose the file again with File › Open to restore access.",
                    )
                else:
                    QMessageBox.critical(self, "Error", f"Could not open file:\n{e}")
            return False
        except Exception as e:
            if notify_errors:
                QMessageBox.critical(self, "Error", f"Could not open file:\n{e}")
            return False

        # Decode by explicit BOM first.  A UTF-32 BOM starts with the UTF-16 BOM
        # bytes, so testing UTF-16 first would decode a UTF-32 file into garbage
        # rather than failing; and plain "utf-8" leaves a UTF-8 BOM in the text as
        # a stray U+FEFF, which used to show up as an invisible first character.
        if raw_bytes.startswith(b"\xff\xfe\x00\x00") or raw_bytes.startswith(b"\x00\x00\xfe\xff"):
            candidates, had_bom = ("utf-32",), True
        elif raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
            candidates, had_bom = ("utf-16",), True
        elif raw_bytes.startswith(b"\xef\xbb\xbf"):
            candidates, had_bom = ("utf-8-sig",), True
        else:
            candidates, had_bom = ("utf-8", "utf-16", "utf-32"), False

        text = None
        source_encoding = ""
        # A decode that "succeeds" but yields NUL characters is almost certainly
        # the wrong encoding: BOM-less UTF-16/UTF-32 holding ASCII decodes
        # perfectly well as UTF-8, leaving a NUL between every character and a
        # document that looks like "H e l l o".  Keep such a result only as a
        # last resort so a genuine (if odd) UTF-8 file containing a NUL still
        # opens exactly as it used to.
        nul_fallback = None
        for enc in candidates:
            try:
                decoded = raw_bytes.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
            if "\x00" in decoded:
                if nul_fallback is None:
                    nul_fallback = (decoded, enc)
                continue
            if (
                nul_fallback is not None
                and enc in ("utf-16", "utf-32")
                and not self._has_wide_ascii_nul_pattern(
                    raw_bytes, 2 if enc == "utf-16" else 4
                )
            ):
                continue
            text, source_encoding = decoded, enc
            break
        if text is None and nul_fallback is not None:
            text, source_encoding = nul_fallback
            # A stray NUL is tolerated; a file largely made of them is binary, or
            # one a crash or power cut left filled with zeros.  Qt needs minutes
            # to lay that out, and reopening it at launch hung every launch.
            nuls = text.count("\x00")
            if nuls > 4096 and nuls * 10 > len(text):
                text = None
        if text is None:
            if notify_errors:
                QMessageBox.critical(
                    self,
                    "Cannot Open File",
                    "This file could not be opened.\n\n"
                    "It does not appear to be a Unicode text file "
                    "(UTF-8, UTF-16, or UTF-32).\n"
                    "It may be a binary file or use an unsupported encoding."
                )
            return False

        # Record the original format, then normalise to \n for the editor exactly
        # as read_text()'s universal-newline handling used to.
        source_newline = self._detect_newline_style(text)
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # setPlainText emits textChanged, which would schedule a status refresh and
        # a highlight scan over a file that may be up to _MAX_OPEN_FILE_BYTES.  The
        # explicit _update_status_bar() below already covers the status bar, and a
        # freshly opened document has no selection to highlight.
        _blocked = self.editor.blockSignals(True)
        try:
            self.editor.setPlainText(text)
        finally:
            self.editor.blockSignals(_blocked)
        self._clear_recovery_file()
        self._set_line_spacing_preset(getattr(self, '_line_spacing_preset', 'single_line'), save=False, show_status=False)
        self._source_encoding = source_encoding
        self._source_had_bom = had_bom
        self._source_newline = source_newline
        previous_grant = self._grant_path
        self.current_path = str(path_obj)
        # qt_path is the string Qt was handed for the read, and is therefore the
        # key its grant is stored under.  Keeping it is the whole point: every
        # later save of this file has to present the same key.
        self._grant_path = qt_path
        # The read just proved the grant is good, so hold it open for as long
        # as this document is: a pinned file never has to open from cold again,
        # and every refusal in the field happened at an open.  This is also the
        # moment a durable bookmark for the file can be minted.
        _sandbox_grants.unpin(previous_grant)
        _sandbox_grants.pin(qt_path)
        self.saver.configure(self.current_path, qt_path)
        owned = self._acquire_document_lock(self.current_path)
        self.editor.document().setModified(False)
        self._update_default_directory(path_obj.parent)
        self._update_title()
        self._update_status_bar()
        self._update_export_menu_visibility()
        if show_status:
            self.status.showMessage(f"Opened: {path_obj}", 2000)
        if not owned:
            self._write_autosave_log(
                f"DOCUMENT LOCK: not acquired, another instance owns "
                f"{self.current_path!r}; autosave will write a recovery copy instead"
            )
            if notify_errors:
                self._warn_document_open_elsewhere()
        # Announced after the "Opened" message so the conversion note is what the
        # user is left looking at.
        self._warn_if_save_will_convert()
        if not self.autosave_enabled:
            self._start_autosave()
        return True

    # Neight always writes UTF-8 without a BOM, using the platform's newline
    # (CRLF on Windows, LF elsewhere — Python's default translation on write).
    # Files that arrive in any other shape are converted on save; these helpers
    # detect that up front so the conversion is announced rather than silent.
    NATIVE_NEWLINE: str = "CRLF" if os.linesep == "\r\n" else "LF"

    @staticmethod
    def _detect_newline_style(text: str) -> str:
        """Return the dominant newline style of freshly decoded text."""
        crlf = text.count("\r\n")
        cr = text.count("\r") - crlf
        lf = text.count("\n") - crlf
        if crlf == 0 and cr == 0 and lf == 0:
            return ""          # single line — nothing to preserve either way
        if crlf >= lf and crlf >= cr:
            return "CRLF"
        return "LF" if lf >= cr else "CR"

    def _describe_source_format(self) -> str:
        """Human-readable summary of the open document's on-disk format."""
        if not self.current_path:
            return f"New document (will be saved as UTF-8, no BOM, {self.NATIVE_NEWLINE})"
        enc = self._source_encoding or "unknown"
        if enc == "utf-8-sig":
            enc = "utf-8"
        bom = "with BOM" if self._source_had_bom else "no BOM"
        newline = self._source_newline or "single line"
        return f"{enc}, {bom}, {newline}"

    def _pending_conversions(self) -> list[str]:
        """What saving this document would change about its on-disk format."""
        changes = []
        if self._source_encoding in ("utf-16", "utf-32"):
            changes.append(f"{self._source_encoding.upper()} → UTF-8")
        if self._source_had_bom:
            changes.append("byte-order mark removed")
        if self._source_newline and self._source_newline != self.NATIVE_NEWLINE:
            changes.append(f"{self._source_newline} → {self.NATIVE_NEWLINE} line endings")
        return changes

    def _warn_if_save_will_convert(self) -> None:
        """Announce, once per opened file, that saving will rewrite its format.

        Neight normalises on save.  Doing that without telling anyone meant a
        UTF-16 or CRLF file could be silently rewritten by nothing more than an
        autosave tick.
        """
        changes = self._pending_conversions()
        if not changes:
            return
        self.status.showMessage(
            "Note: saving this file will convert it — " + "; ".join(changes), 8000
        )

    def _load_initial_path(self, path: str) -> None:
        if not path:
            return
        success = self._open_file_path(path, notify_errors=True, show_status=True)
        if success:
            self._last_session_file = None
        else:
            self.status.showMessage(f"Could not open {path}", 3000)
            if self._last_session_file:
                fallback = self._last_session_file
                self._last_session_file = None
                if self._open_file_path(fallback, notify_errors=False, show_status=False):
                    self.status.showMessage(f"Opened last session file: {fallback}", 3000)

    def _pre_file_dialog(self):
        """Mark that a file dialog is about to open.

        Neight's layout-switching shortcuts (Ctrl+,/Ctrl+.) use
        Qt.ApplicationShortcut context, meaning they fire even inside a native
        macOS/Windows file dialog sheet.  The double-Ctrl quick switch can also
        misfire because the main window still receives Ctrl key-release events
        while the sheet is open.  Setting this flag suppresses all
        Neight-initiated layout switches until _post_file_dialog() clears it,
        so the user's layout is left exactly as-is during the dialog.
        """
        self._in_file_dialog = True

    def _post_file_dialog(self):
        """Clear the file-dialog guard and sync layout tracking to reality.

        Whatever layout is active when the dialog closes (whether the user
        changed it via the system switcher or left it alone) is now the
        current layout.  Sync _current_layout so subsequent quick-switch
        toggles start from the correct baseline.
        """
        self._in_file_dialog = False
        if sys.platform not in ("win32", "darwin"):
            return
        try:
            self._current_layout = get_current_layout()
            if hasattr(self, "layout_label"):
                self.layout_label.setText(get_current_layout_label())
        except Exception:
            pass

    def open_file(self):
        if not self._maybe_save_changes("open"):
            return
        self._pre_file_dialog()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Text File",
            str(self.default_directory),
            "Text Files (*.txt);;Markdown Files (*.md);;All Files (*)",
        )
        self._post_file_dialog()
        if path:
            self._open_file_path(path)

    def save_file(self):
        if self.current_path is None:
            suggested = self._suggest_filename()
            return self.save_file_as(suggested=suggested)
        return self._write_to_path(self.current_path)

    def _suggest_filename(self) -> str:
        """Return a sanitised filename stem (no extension) built from the first
        words of the document, or '' if the document has no words.

        Rules:
        - Use up to 4 words, preferring more words while the joined stem stays
          at or under 96 characters (leaving 4 for the '.txt' extension so the
          full name fits within 100 chars).
        - Illegal filename characters (Windows + macOS) and ASCII control chars
          are stripped via _FILENAME_ILLEGAL_RE.
        - Trailing dots and spaces are stripped (Windows rejects them).
        - Fewer words are tried before hard-trimming; hard-trim is a last resort
          only when a single word already exceeds 96 characters.
        """
        MAX_STEM = 96
        words = self.editor.toPlainText().split()
        if not words:
            return ""
        candidates = words[:4]
        for n in range(len(candidates), 0, -1):
            joined = " ".join(candidates[:n])
            sanitised = _FILENAME_ILLEGAL_RE.sub("", joined).strip().rstrip(".")
            if not sanitised:
                continue
            if len(sanitised) <= MAX_STEM:
                return sanitised
            if n == 1:
                # Single word still too long — hard-trim as a last resort.
                return sanitised[:MAX_STEM].rstrip().rstrip(".")
            # This many words exceeded the limit; try one fewer.
        return ""

    def save_file_as(self, suggested: str = ""):
        if suggested:
            # Use only the final filename component so a pathological stem
            # (e.g. one that somehow still contains a separator after sanitisation)
            # cannot escape the default_directory.
            safe_name = Path(suggested).name or "Untitled"
            initial_path = str(self.default_directory / (safe_name + ".txt"))
        else:
            initial_path = self.current_path or str(self.default_directory / "Untitled.txt")
        self._pre_file_dialog()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save File As",
            initial_path,
            "Text Files (*.txt);;Markdown Files (*.md);;All Files (*)",
        )
        self._post_file_dialog()
        if not path:
            return False
        # Treat Save As as a transaction: commit the new document identity only
        # after the bytes are safely on disk.  Committing first meant a failed
        # write left the window claiming to be a file that was never created.
        previous_path = self.current_path
        previous_grant = self._grant_path
        self.current_path = path
        self._grant_path = path
        # The panel's grant is live for this file right now, and that is the
        # only moment macOS will mint a lasting bookmark for it.  Pinning takes
        # it; see _SandboxGrants.pin.
        _sandbox_grants.unpin(previous_grant)
        _sandbox_grants.pin(path)
        self.saver.configure(path, path)
        if not self._write_to_path(path, quiet=False):
            self.current_path = previous_path
            self._grant_path = previous_grant
            _sandbox_grants.unpin(path)
            _sandbox_grants.pin(previous_grant)
            self.saver.configure(previous_path, previous_grant)
            self._update_export_menu_visibility()
            self._update_title()
            return False
        self._update_default_directory(Path(path).parent)
        self._update_export_menu_visibility()
        # The bytes are committed, so this window owns the new file.  Ownership
        # of the *previous* one is given up by _acquire_document_lock.
        if not self._acquire_document_lock(path):
            self._write_autosave_log(
                f"DOCUMENT LOCK: not acquired after Save As, another instance "
                f"owns {path!r}"
            )
            self._warn_document_open_elsewhere()
        self._update_title()
        return True

    # ------------------------------------------------------------------
    # One document, one owning instance
    # ------------------------------------------------------------------
    # Every Neight window is its own *process* -- new_window() spawns one, and
    # NeightApplication keeps a single _main_window that Finder's "Open With"
    # reuses rather than opening a second window in here.  So two windows on
    # one file means two processes writing it, and until this existed nothing
    # stopped them: both ran autosave against the same path, and neither ever
    # noticed the file changing underneath it (there is no file watcher and no
    # mtime check anywhere in Neight).  Whichever autosave landed last won, and
    # the other window's work was gone.
    #
    # The lock is advisory and is the same QLockFile mechanism SettingsManager
    # already uses to stop two windows losing each other's preferences.

    @staticmethod
    def _document_lock_path(path) -> Path:
        """Where the advisory lock for ``path`` lives.

        In the app data folder, never beside the user's file: inside the
        sandbox the panel grants the chosen *file*, not its directory, so
        creating a sibling there is denied -- the same wall QSaveFile hits.
        The app data folder is inside the container when sandboxed, which is
        both always writable and shared by every instance, which is the point.

        Keyed on the **normalised** spelling, deliberately the opposite choice
        from _grant_path: Qt's bookmark must be looked up by the exact string
        the panel returned, but two instances that reached the same file by
        differently spelled paths still have to collide here.
        """
        key = hashlib.sha256(str(Path(path)).encode("utf-8")).hexdigest()[:16]
        folder = Notepad._get_app_data_dir() / "locks"
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"doc-{key}.lock"

    def _holds_document_lock(self) -> bool:
        """True when this window owns the document it has open.

        An untitled document has nothing to own, and counts as owned: there is
        no shared file for another instance to be writing.
        """
        # getattr on both: _update_title runs during construction, before
        # either attribute exists.
        if getattr(self, "current_path", None) is None:
            return True
        lock = getattr(self, "_document_lock", None)
        return lock is not None and lock.isLocked()

    def _acquire_document_lock(self, path) -> bool:
        """Take ownership of ``path``, releasing whatever this window held.

        Returns False when another live instance owns it.  Never raises: a lock
        that cannot be created (an unwritable app data folder, say) must not
        stop the user opening their file, so the failure degrades to "owned",
        which is exactly the behaviour of every build before this one.
        """
        self._release_document_lock()
        try:
            lock = QLockFile(str(Notepad._document_lock_path(path)))
            # Not stale by age: a document can sit open for a working day.
            # QLockFile still reclaims a lock whose owning process is gone,
            # which is the reclamation actually wanted here.
            lock.setStaleLockTime(0)
            acquired = lock.tryLock(0)
        except Exception:
            self._document_lock = None
            return True
        self._document_lock = lock
        return acquired

    def _release_document_lock(self) -> None:
        lock = getattr(self, "_document_lock", None)
        if lock is not None:
            try:
                lock.unlock()
            except Exception:
                pass
        self._document_lock = None

    def _document_lock_owner_pid(self) -> Optional[int]:
        """The PID holding the document, or None if it cannot be read."""
        lock = getattr(self, "_document_lock", None)
        if lock is None:
            return None
        try:
            info = lock.getLockInfo()
        except Exception:
            return None
        # PySide6 returns (pid, hostname, appname).
        if not info:
            return None
        pid = info[0]
        return int(pid) if pid else None

    def _warn_document_open_elsewhere(self) -> None:
        """Say plainly that another window owns this file.

        The document stays fully editable: refusing to open it, or forcing it
        read-only, takes away something the user may well want and Neight has
        no read-only mode to fall back on.  What is withdrawn is the
        *background* write, which is the one that can overwrite the other
        window without anybody noticing.
        """
        pid = self._document_lock_owner_pid()
        where = f"another Neight window (process {pid})" if pid else "another Neight window"
        QMessageBox.warning(
            self,
            "Already Open",
            f"{Path(self.current_path).name} is already open in {where}.\n\n"
            "Auto-save is off in this window, so it cannot overwrite the other "
            "one in the background. Your typing is still kept in a recovery "
            "copy on every auto-save tick.\n\n"
            "Saving here yourself will still overwrite whatever the other "
            "window has written.",
        )

    def _io_path(self, path: str) -> str:
        """The string to hand Qt when writing ``path`` inside the sandbox.

        current_path is stored in its Path()-normalised form, which is what
        every display, Path() call and settings write wants.  Qt's
        security-scoped file engine is the one consumer that cannot use it: it
        looks its stored grant up by the *incoming* fileName, so a save keyed
        on the normalised spelling misses the grant the read was given and is
        denied -- a file that opens fine and can then never be saved.

        So when the caller means the file this window has a grant for, hand
        back the grant's own spelling.  The comparison normalises both sides,
        which is the only way the two forms can be recognised as one file.

        Off the sandbox nothing here applies and the path passes through.
        """
        if not _macos_is_sandboxed():
            return path
        grant = self._grant_path
        if not grant:
            return path
        try:
            same = str(Path(grant)) == str(Path(path))
        except Exception:
            same = grant == path
        return grant if same else path

    def _write_to_path(self, path: str, quiet: bool = True) -> bool:
        """Write the document to ``path``.

        Returns whether the bytes are on the disk *now*.  False does not mean
        the text is in danger: a refused write is queued, the text is kept in
        an emergency copy, and the retry carries it.  Callers that need to know
        whether the document is safe rather than current ask
        ``self.saver.has_pending()``; _maybe_save_changes is the one place that
        difference matters.

        ``quiet`` is what separates Ctrl+S from Save As.  A plain save happens
        mid-sentence, so a failure belongs in the status bar; Save As happens
        with the user's hand still on the panel they just used, so a
        destination that does not work is said out loud.
        """
        path_obj = Path(path)
        self.saver.configure(path, self._io_path(path))
        landed = self.saver.save_now("manual")
        # Only a write that reached the disk settles the document's format, and
        # only it may clear the modified flag.  Clearing it for a queued write
        # looked harmless -- the queue still knew -- but on the Save As path
        # below the queue is then deliberately dropped, which left a document
        # that was neither modified nor pending while nothing had been
        # written: File > New, File > Open and closing the window all walked
        # straight past it, and the text survived only in a copy the user had
        # not been told about.
        if landed:
            self._source_encoding = "utf-8"
            self._source_had_bom = False
            self._source_newline = self.NATIVE_NEWLINE
            self.editor.document().setModified(False)
        else:
            self.editor.document().setModified(True)
        if not self._holds_document_lock():
            self._write_autosave_log(
                f"DOCUMENT LOCK: manual save written without ownership; "
                f"another instance may hold newer content.  path={path!r}"
            )
        self._update_default_directory(path_obj.parent)
        self._update_title()
        if landed:
            self._clear_recovery_file()
            self.status.showMessage(f"Saved: {path}", 2000)
            if not self.autosave_enabled:
                self._start_autosave()
            return True
        if quiet:
            # Queued, and deliberately not a dialog: Ctrl+S happens in the
            # middle of writing, and _on_save_deferred has already put the
            # explanation in the status bar and the title.  The retry will
            # carry it, and _maybe_save_changes is where it becomes a question.
            return False
        # Save As is the one case where the user is standing right here having
        # just chosen this destination, so a destination that does not work is
        # worth saying out loud.  Nothing is queued against it either: the
        # caller is about to put the document's old identity back.
        error = self.saver.pending_error()
        self.saver.clear_pending()
        self._report_save_failure(path, error)
        return False

    def _report_save_failure(self, path: str, exc) -> None:
        """Say that a destination the user just chose does not work.

        The only caller is Save As.  Everywhere else a refused write is queued
        and retried quietly (see _on_save_deferred), because it arrives while
        somebody is in the middle of a sentence -- but a Save As is a direct
        instruction with the panel still warm, and silently queueing a file the
        user believes they have just created would be its own kind of lie.

        No Save As is offered from here: this *is* the Save As.  And nothing
        suggests re-picking the file in the sandboxed build any more either --
        Neight recovers its own permission now, through the folder the user
        granted or its own bookmark for the file, so a failure that reaches
        this dialog is a destination that genuinely cannot be written.
        """
        if _is_denied(exc):
            text = (
                f"Neight does not have permission to write this file:\n{path}\n\n"
                "The file may be read-only, open in another program, or in a "
                "folder this build may not write to.\n\n"
                f"{exc}\n\n"
                "Your changes are NOT saved. Try another folder."
            )
        else:
            text = f"Could not save file:\n{exc}"

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("Save Failed")
        box.setText(text)
        box.addButton(QMessageBox.Close)
        box.exec()

    def _autosave(self):
        """The autosave tick.

        A document with a file hands the write to the saver, which performs it
        on a worker thread so a slow disk never stalls typing.  A document that
        has never been saved has no file to write to, so the tick goes to a
        recovery copy in Neight's own folder instead.
        """
        if not self.current_path:
            if self.editor.document().isModified():
                self._recovery_write()
            return
        if not self.editor.document().isModified() and not self.saver.has_pending():
            return
        if not self._holds_document_lock():
            # Another instance owns this file.  Writing it here would overwrite
            # whatever that window has typed, with nothing to warn either
            # person -- so the tick goes to a recovery copy instead.  The
            # user's work is still saved every tick, just not over someone
            # else's.  A manual save is still allowed: they are present, and
            # they were told when the file opened.
            self._recovery_write()
            return
        self.saver.configure(self.current_path, self._io_path(self.current_path))
        # Optimistically clear the dirty flag, but only once a write has
        # actually started: save_background declines when one is already in
        # flight or a retry is queued, and a flag cleared for a write that
        # never happened is how the newest text goes missing with nothing
        # asking about it.  _on_save_deferred puts it back if the write that
        # did start then fails.
        if self.saver.save_background():
            self.editor.document().setModified(False)

    def _on_save_landed(self, kind: str):
        """A write reached the disk.

        Deliberately does *not* clear the modified flag.  An autosave snapshots
        the text, clears the flag and writes on a worker thread; anything typed
        while that write is in flight sets the flag again, correctly, because
        those characters are not in the snapshot that is being written.
        Clearing it here recorded them as saved -- no later tick would fire and
        nothing would ask at closing time, so a cloud write slow enough to type
        through lost whatever was typed. The synchronous paths clear the flag
        themselves, where "landed" and "the text in the editor" do mean the
        same thing, because nothing can be typed between reading the text and
        writing it: a manual save and a catch-up both run to completion on this
        thread.
        """
        if kind != "autosave":
            self.editor.document().setModified(False)
        self._copy_failure_reported = False
        # A file created by Save As did not exist when the panel's grant
        # arrived, so there was nothing to open and nothing to mint a bookmark
        # from.  Now there is -- and this is the case that needs it most: in
        # the logs it was always the *first* grant on a newly created file that
        # was withdrawn, 24 times out of 41.  pin() is idempotent, so for a
        # file that was already pinned at open this costs a dictionary lookup.
        _sandbox_grants.pin(self._grant_path)
        self._clear_recovery_file()
        self._update_title()
        if kind == "catch-up":
            # Worth saying plainly: the status bar has been saying "not saved
            # yet" for a while, and this is the moment that stops being true.
            self.status.showMessage("Saved — the file has caught up", 4000)
        elif kind == "autosave":
            self.status.showMessage("Auto-saved", 1500)
        if not self.autosave_enabled:
            self._start_autosave()

    def _on_save_superseded(self):
        """A newer save had already written this file; nothing was needed."""
        self._write_autosave_log(
            f"SUPERSEDED: autosave snapshot dropped, newer save won.  "
            f"path={self.current_path!r}"
        )

    def _on_save_deferred(self, exc: Exception):
        """A write did not land.  Say so without taking the keyboard away.

        What used to happen here was a modal dialog, and autosave switching
        itself off -- for a condition that in the field was usually a
        permission the app can get back by itself a few seconds later.  By the
        time this runs the text is already in an emergency copy and the saver
        has the next attempt scheduled, so the honest report is a quiet one:
        the status bar, and a marker in the title that stays until the file is
        current again.  The question is only *asked* at closing time, in
        _maybe_save_changes, which is the last moment it can be.

        The single exception is a document whose text could not even be copied
        to the app's own folder.  Then this window holds the only version of
        it, and that is worth interrupting for.
        """
        # The document is unsaved as far as its file is concerned, whatever the
        # optimistic clear in _autosave did.
        self.editor.document().setModified(True)
        self._update_title()
        if self.saver.pending_copy() is None:
            # Said once per episode, not once per retry.  deferred fires on
            # every failed attempt, and the retry schedule reaches five-minute
            # intervals, so without this the only genuinely urgent dialog in
            # here would reappear for as long as the condition lasted.
            if self._copy_failure_reported:
                return
            self._copy_failure_reported = True
            QMessageBox.critical(
                self,
                "Could Not Keep a Copy",
                f"Neight could not save this document:\n{self.current_path}\n\n"
                f"{exc}\n\n"
                "It could not keep a backup copy either, so this window holds "
                "the only version of your text. Please copy it somewhere else "
                "before closing this window.",
            )
            return
        if _is_denied(exc) and _macos_is_sandboxed():
            message = ("Not saved yet — macOS withheld permission. "
                       "Your text is safe; Neight is retrying.")
        elif _is_denied(exc):
            message = ("Not saved yet — the file is read-only or open elsewhere. "
                       "Your text is safe; Neight is retrying.")
        else:
            message = "Not saved yet — your text is safe and Neight is retrying."
        self.status.showMessage(message, 6000)

    def _on_save_settled(self):
        self._write_autosave_log(
            f"SAVE: caught up; the file is current again.  path={self.current_path!r}"
        )

    def _write_failure_copy(self, text: str, previous=None) -> Optional[Path]:
        """Keep a copy of ``text`` where writing cannot be denied.

        Deliberately not the _recovery_write machinery: that is asynchronous,
        keeps one file per window session, and is deleted by
        _clear_recovery_file on the next successful save.  This one has to
        land *before* the dialog that reports the failure is shown, and has to
        survive as evidence, so it is a plain synchronous write with its own
        name.  Blocking the UI thread briefly on an error path is the right
        trade: the alternative is telling the user about a backup that may not
        exist yet.

        _get_app_data_dir() is inside the container in the sandboxed build, so
        this write needs no grant and cannot hit the permission failure that
        brought us here.  Returns the path written, or None if even this
        failed.
        """
        try:
            if previous is not None:
                # One copy per episode, rewritten as the user keeps typing.  A
                # fresh timestamped file on every attempt would turn one bad
                # afternoon into thirty files in a folder the user can open
                # from the File menu.
                target = Path(previous)
            else:
                folder = Notepad._get_app_data_dir()
                stem = Path(self.current_path).stem if self.current_path else "untitled"
                suffix = Path(self.current_path).suffix if self.current_path else ".txt"
                if suffix.lower() not in (".txt", ".md", ".markdown"):
                    suffix = ".txt"
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                target = folder / f"unsaved-{stem}-{stamp}{suffix}"
            _atomic_write_text(target, text)
            if previous is None:
                self._write_autosave_log(f"FAILURE COPY: kept text at {target}")
            return target
        except Exception as copy_exc:
            self._write_autosave_log(f"FAILURE COPY FAILED: {copy_exc!r}")
            return None

    # ------------------------------------------------------------------
    # Recovery writes (for unsaved documents with no current_path)
    # ------------------------------------------------------------------

    def _recovery_write(self):
        """Write a background recovery copy when the document has never been
        manually saved (current_path is None).

        A unique filename (recovery-<PID>-<6-digit-random>.txt) is generated
        once per window session and reused on every subsequent autosave tick,
        so only one file accumulates per unsaved session.

        The write uses the same tmp → fsync → os.replace pattern as _autosave
        so the recovery file is never left in a corrupt state.

        This is a silent best-effort operation: if the write fails for any
        reason (disk full, permissions, etc.) no error is surfaced to the user.
        """
        if getattr(self, '_recovery_in_progress', False):
            return

        # Generate a unique recovery path the first time we need it.
        if self._recovery_path is None:
            try:
                folder = Notepad._get_app_data_dir()  # creates it if needed
            except Exception:
                return  # Cannot create folder — skip silently this tick
            rand = random.randint(100_000, 999_999)
            self._recovery_path = folder / f"recovery-{os.getpid()}-{rand}.txt"

        text = self.editor.documentText()
        recovery_path = self._recovery_path  # local snapshot; safe across threads
        self._recovery_in_progress = True

        def _worker():
            try:
                _atomic_write_text(recovery_path, text)
                self._recovery_succeeded.emit(str(recovery_path))
            except Exception:
                self._recovery_failed.emit()

        threading.Thread(target=_worker, daemon=True).start()

    def _on_recovery_success(self, written_path: str):
        """Called on the UI thread after a successful background recovery write."""
        self._recovery_in_progress = False
        # If _clear_recovery_file() was called while the write was in flight
        # (e.g. the user manually saved during the background write), the
        # recovery file is no longer needed — delete the file that was just
        # written.  _recovery_path will be None in that case.
        if self._recovery_path is None:
            try:
                Path(written_path).unlink(missing_ok=True)
            except Exception:
                pass

    def _on_recovery_failure(self):
        """Called on the UI thread after a failed background recovery write."""
        self._recovery_in_progress = False

    def _clear_recovery_file(self):
        """Delete the recovery file and clear _recovery_path.

        Called whenever the document content is safely committed to a real
        file (manual save, save-as, open, new).

        _recovery_path is set to None *before* the unlink so that if a
        recovery write is in flight, _on_recovery_success will see None and
        delete the file that was just written, closing the race cleanly.
        """
        path = self._recovery_path
        self._recovery_path = None  # clear first so in-flight worker sees None
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass

    def _view_recovery_folder(self):
        """Reveal the recovery folder in Finder (macOS) or Explorer (Windows)."""
        try:
            folder = Notepad._get_app_data_dir()  # creates it if needed
        except Exception as e:
            QMessageBox.warning(
                self, "Recovery Folder",
                f"Could not access the recovery folder:\n{e}"
            )
            return
        try:
            if sys.platform == "darwin":
                # NSWorkspace, which Qt uses under openUrl, is the mechanism a
                # sandboxed app is permitted to reveal a folder with, and it
                # needs no child process at all.
                #
                # This comment used to give the reason as "the sandbox does not
                # let a process exec a binary outside its own bundle".  That is
                # false, and it was read as a general rule and applied
                # elsewhere before anyone checked it: the sandbox permits
                # fork/exec and children simply inherit it, which is why
                # webbrowser.open -- /bin/sh, then /usr/bin/osascript -- still
                # opens the Google and Sorkuvai searches from the Store build,
                # verified there by hand.  Why the earlier /usr/bin/open call
                # failed was never established.  openUrl is the right mechanism
                # either way, so the call stands and only the reasoning is
                # withdrawn.
                opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
            elif sys.platform == "win32":
                import subprocess
                subprocess.run(["explorer", str(folder)], check=False)
                opened = True
            else:
                opened = False
            if not opened:
                # Always name the resolved path: inside the sandbox this folder
                # is in Application Support, not where the user would guess.
                QMessageBox.information(
                    self, "Recovery Folder",
                    f"Recovery folder location:\n{folder}"
                )
        except Exception as e:
            QMessageBox.warning(
                self, "Recovery Folder",
                f"Could not open the recovery folder:\n{e}"
            )

    def _empty_recovery_folder(self):
        """Delete all recovery-*.txt and recovery-*.md files in the recovery
        folder.  The file this window is currently writing to (if any) is
        never deleted.
        """
        folder = Notepad._get_app_data_dir()
        ret = QMessageBox.warning(
            self,
            "Empty Recovery Folder",
            "This will permanently delete all recovery files\n"
            "(recovery-*.txt and recovery-*.md) from the\n"
            "Neight recovery folder.\n\n"
            "Any unsaved work stored there will be lost.\n\n"
            "It is recommended you do this periodically\n"
            "to keep the folder tidy.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if ret != QMessageBox.Yes:
            return

        if not folder.exists():
            self.status.showMessage("Recovery folder is already empty", 2000)
            return

        deleted = 0
        errors = 0
        for pattern in ("recovery-*.txt", "recovery-*.md"):
            for f in folder.glob(pattern):
                # Never delete the file this window is currently writing to.
                if f == self._recovery_path:
                    continue
                try:
                    f.unlink()
                    deleted += 1
                except Exception:
                    errors += 1

        if errors:
            self.status.showMessage(
                f"Recovery folder: {deleted} file(s) deleted, {errors} could not be removed",
                3000,
            )
        elif deleted == 0:
            self.status.showMessage("Recovery folder was already empty", 2000)
        else:
            self.status.showMessage(
                f"Recovery folder emptied ({deleted} file(s) deleted)", 2000
            )

    def _autosave_watchdog_check(self):
        """Release a background write that has stopped answering.

        A write on an unresponsive network mount, or into a sync client that
        has wedged, can sit in its thread indefinitely.  Without this, the
        saver would consider itself busy for ever and no later save would be
        attempted.  After twice the autosave interval (at least four minutes)
        the write is abandoned: its generation is invalidated so it can never
        land afterwards on top of newer text, the document goes back to being
        modified, and the next tick starts cleanly.
        """
        if not self.saver.writing():
            return
        started = self.saver.started_at()
        if started == 0.0:
            return
        interval_sec = getattr(self, '_autosave_interval_minutes', 5) * 60
        timeout_sec = max(interval_sec * 2, 240)  # at least 4 minutes
        elapsed = time.monotonic() - started
        if elapsed >= timeout_sec:
            self.saver.abandon_write()
            self.editor.document().setModified(True)
            self._write_autosave_log(
                f"WATCHDOG: write hung for {elapsed:.0f}s "
                f"(threshold {timeout_sec:.0f}s). Snapshot invalidated. "
                f"path={self.current_path!r}"
            )
            self.status.showMessage(
                "A save stopped responding — Neight will try again on the next tick",
                5000,
            )

    def _write_autosave_log(self, message: str):
        """Append a timestamped line to the autosave diagnostic log.

        Called from the UI thread and from the autosave worker: every write is
        a single short line opened O_APPEND, which the OS will not interleave.
        Failures are silently ignored so a broken log path never interrupts the
        user.

        The PID matters because there is one log per day for the whole app and
        every window is its own process, so without it two instances' lines
        interleave with no way to tell them apart -- which is exactly the
        situation this log is most needed to describe.  Recovery filenames
        (recovery-<PID>-<random>) already identify themselves the same way.
        """
        try:
            log_path = self.settings.log_path
            log_path.parent.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(f"[{timestamp}] [pid {os.getpid()}] {message}\n")
        except Exception:
            pass

    def _start_autosave(self):
        interval = getattr(self, '_autosave_interval_minutes', 5)
        if interval > 0:
            self.autosave_timer.start(interval * 60 * 1000)
            self.autosave_enabled = True
            # Note: the timer fires regardless of whether a file path is set.
            # _autosave() handles both cases: writes to current_path when saved,
            # or writes a recovery copy when the document is still unsaved.

    def _stop_autosave(self):
        self.autosave_timer.stop()
        self.autosave_enabled = False

    # --- Edit helpers ---
    def find_text(self):
        dialog = self._ensure_find_dialog()
        if self._replace_dialog is not None:
            self._replace_dialog.hide()
        selected = self._get_selected_text()
        if selected:
            dialog.set_find_text(self._encode_special_sequences(selected))
        elif self._last_find_raw:
            dialog.set_find_text(self._last_find_raw)
        dialog.set_default_action("find")
        dialog.show()
        dialog.focus_find_field()

    def find_next(self):
        if not self._last_find:
            selected = self._get_selected_text()
            if selected:
                self._on_find_request(self._encode_special_sequences(selected))
            else:
                self.find_text()
            return
        self._perform_find_with_progress(self._last_find)

    def _find_forward(self, text: str) -> bool:
        if not text:
            return False
        cursor = self.editor.textCursor()
        doc = self.editor.document()
        match = doc.find(text, cursor)
        if match.isNull():
            start = QTextCursor(doc)
            start.movePosition(QTextCursor.Start)
            match = doc.find(text, start)
        if match.isNull():
            return False
        self.editor.setTextCursor(match)
        self.editor.centerCursor()
        return True

    def replace_text(self):
        self._show_replace_dialog(preferred_action="replace")

    def replace_all(self):
        self._show_replace_dialog(preferred_action="replace_all")

    def _ensure_find_dialog(self) -> FindReplaceDialog:
        if self._find_dialog is None:
            self._find_dialog = FindReplaceDialog(self, replace_enabled=False)
            self._find_dialog.setStyleSheet(self._make_dialog_stylesheet())
            self._find_dialog.find_next.connect(self._on_find_request)
        return self._find_dialog

    def _ensure_replace_dialog(self) -> FindReplaceDialog:
        if self._replace_dialog is None:
            self._replace_dialog = FindReplaceDialog(self, replace_enabled=True)
            self._replace_dialog.setStyleSheet(self._make_dialog_stylesheet())
            self._replace_dialog.find_next.connect(self._on_find_request)
            self._replace_dialog.replace.connect(self._on_replace_request)
            self._replace_dialog.replace_all.connect(self._on_replace_all_request)
        return self._replace_dialog

    def _show_replace_dialog(self, preferred_action: str) -> None:
        dialog = self._ensure_replace_dialog()
        if self._find_dialog is not None:
            self._find_dialog.hide()
        selected = self._get_selected_text()
        if selected:
            dialog.set_find_text(self._encode_special_sequences(selected))
        elif self._last_find_raw:
            dialog.set_find_text(self._last_find_raw)
        if self._last_replace_raw:
            dialog.set_replace_text(self._last_replace_raw)
        dialog.set_default_action(preferred_action)
        if preferred_action == "replace_all":
            dialog.focus_replace_field()
        else:
            dialog.focus_find_field()
        dialog.show()

    def _on_find_request(self, raw_query: str) -> None:
        query = self._decode_special_sequences(raw_query)
        if not query:
            self.status.showMessage("Enter text to find", 2000)
            return
        self._last_find_raw = raw_query
        self._last_find = query
        self._perform_find_with_progress(query, success_message="Match found")

    def _on_replace_request(self, raw_find: str, raw_replace: str) -> None:
        find_text = self._decode_special_sequences(raw_find)
        replace_text = self._decode_special_sequences(raw_replace)
        if not find_text:
            self.status.showMessage("Enter text to find", 2000)
            return
        self._last_find_raw = raw_find
        self._last_find = find_text
        self._last_replace_raw = raw_replace
        self._last_replace = replace_text

        cursor = self.editor.textCursor()
        current_selection = self._normalize_selected_text(cursor.selectedText())
        replaced = False

        if current_selection == find_text:
            cursor.insertText(replace_text)
            self.editor.setTextCursor(cursor)
            replaced = True
        else:
            if not self._perform_find_with_progress(find_text):
                return
            cursor = self.editor.textCursor()
            current_selection = self._normalize_selected_text(cursor.selectedText())
            if current_selection == find_text:
                cursor.insertText(replace_text)
                self.editor.setTextCursor(cursor)
                replaced = True

        if replaced:
            self.status.showMessage("Replaced 1 occurrence", 2000)
            if not self._find_forward(find_text):
                self.status.showMessage("No further matches", 2000)

    def _on_replace_all_request(self, raw_find: str, raw_replace: str) -> None:
        find_text = self._decode_special_sequences(raw_find)
        replace_text = self._decode_special_sequences(raw_replace)
        if not find_text:
            self.status.showMessage("Enter text to find", 2000)
            return
        self._last_find_raw = raw_find
        self._last_find = find_text
        self._last_replace_raw = raw_replace
        self._last_replace = replace_text

        self._show_progress_indicator("Replacing…")
        count = self._replace_all_occurrences(find_text, replace_text)
        if count == 0:
            self._hide_progress_indicator("No matches found", 2000)
        else:
            self._hide_progress_indicator(f"Replaced {count} occurrence(s)", 3000)

    def _perform_find_with_progress(self, text: str, success_message: Optional[str] = None) -> bool:
        if not text:
            return False
        self._show_progress_indicator("Searching…")
        found = self._find_forward(text)
        if found:
            if success_message:
                self._hide_progress_indicator(success_message, 1500)
            else:
                self._hide_progress_indicator()
        else:
            self._hide_progress_indicator("Text not found", 2000)
        return found

    def _replace_all_occurrences(self, find_text: str, replace_text: str) -> int:
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.Start)
        self.editor.setTextCursor(cursor)

        count = 0
        doc = self.editor.document()

        try:
            while True:
                match = doc.find(find_text, cursor)
                if match.isNull():
                    break
                match.insertText(replace_text)
                cursor = match
                count += 1
                if count % 50 == 0:
                    self.status.showMessage(f"Replacing… {count}", 0)
        finally:
            cursor.endEditBlock()
        return count

    def _show_progress_indicator(self, message: str) -> None:
        self.status.showMessage(message)
        if self._progress_bar is None:
            bar = QProgressBar(self.status)
            bar.setMaximum(0)
            bar.setMinimum(0)
            bar.setTextVisible(False)
            bar.setFixedWidth(100)
            self.status.addPermanentWidget(bar)
            self._progress_bar = bar

    def _hide_progress_indicator(self, message: Optional[str] = None, timeout: int = 0) -> None:
        if self._progress_bar is not None:
            self.status.removeWidget(self._progress_bar)
            self._progress_bar.deleteLater()
            self._progress_bar = None
        if message:
            self.status.showMessage(message, timeout if timeout else 0)
        else:
            self.status.clearMessage()

    def _get_selected_text(self) -> str:
        cursor = self.editor.textCursor()
        if not cursor.hasSelection():
            return ""
        return self._normalize_selected_text(cursor.selectedText())

    @staticmethod
    def _normalize_selected_text(text: str) -> str:
        if not text:
            return ""
        return text.replace("\u2029", "\n")

    @staticmethod
    def _encode_special_sequences(text: str) -> str:
        if not text:
            return ""
        replacements = (
            ("\\", "\\\\"),
            ("\r", "\\r"),
            ("\n", "\\n"),
            ("\t", "\\t"),
            ("\f", "\\f"),
            ("\v", "\\v"),
        )
        encoded = text
        for src, repl in replacements:
            encoded = encoded.replace(src, repl)
        return encoded

    @staticmethod
    def _decode_special_sequences(text: str) -> str:
        if not text:
            return ""
        pattern = re.compile(r"\\(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|[nrtfv0\\\\])")

        def replace(match: re.Match) -> str:
            seq = match.group(1)
            mapping = {
                "n": "\n",
                "r": "\r",
                "t": "\t",
                "f": "\f",
                "v": "\v",
                "0": "\0",
                "\\": "\\",
            }
            if seq.startswith("x") and len(seq) == 3:
                try:
                    return chr(int(seq[1:], 16))
                except ValueError:
                    return "\\" + seq
            if seq.startswith("u") and len(seq) == 5:
                try:
                    return chr(int(seq[1:], 16))
                except ValueError:
                    return "\\" + seq
            return mapping.get(seq, "\\" + seq)

        return pattern.sub(replace, text)

    def collapse_blank_lines(self):
        text = self.editor.documentText()
        if not text:
            self.status.showMessage("Document is empty", 1500)
            return

        newline = "\r\n" if "\r\n" in text else "\n"
        pattern = re.compile(r'(?:\r\n|\r|\n){2,}')
        matches = list(pattern.finditer(text))
        if not matches:
            self.status.showMessage("No extra blank lines found", 2000)
            return

        replacement = newline * 2
        collapsed = pattern.sub(replacement, text)
        replacement_length = len(replacement)
        adjustments = []
        for match in matches:
            start, end = match.span()
            diff = (end - start) - replacement_length
            if diff > 0:
                adjustments.append((start, end, diff))

        cursor = self.editor.textCursor()
        old_pos = cursor.position()
        old_anchor = cursor.anchor()

        def adjust_position(pos: int) -> int:
            for start, end, diff in adjustments:
                if pos > end:
                    pos -= diff
                elif start < pos <= end:
                    pos = start + replacement_length
                    break
            return pos

        new_pos = adjust_position(old_pos)
        new_anchor = adjust_position(old_anchor)

        doc_cursor = self.editor.textCursor()
        doc_cursor.beginEditBlock()
        doc_cursor.movePosition(QTextCursor.Start)
        doc_cursor.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
        doc_cursor.insertText(collapsed)
        doc_cursor.endEditBlock()

        doc_len = self.editor.document().characterCount()
        # Clamp positions to valid range to avoid Qt "out of range" warnings.
        new_anchor = max(0, min(new_anchor, doc_len))
        new_pos = max(0, min(new_pos, doc_len))

        restored_cursor = self.editor.textCursor()
        restored_cursor.setPosition(new_anchor)
        mode = QTextCursor.KeepAnchor if new_anchor != new_pos else QTextCursor.MoveAnchor
        restored_cursor.setPosition(new_pos, mode)
        self.editor.setTextCursor(restored_cursor)

        blocks_collapsed = len(matches)
        self.status.showMessage(f"Collapsed {blocks_collapsed} blank block(s)", 3000)

    def insert_blank_lines(self):
        text = self.editor.documentText()
        if not text:
            self.status.showMessage("Document is empty", 1500)
            return

        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.splitlines()
        new_lines = []
        lines_added = 0
        for line in lines:
            new_lines.append(line)
            if line.strip():  # non-blank line — insert a blank line after it
                new_lines.append("")
                lines_added += 1

        if lines_added == 0:
            self.status.showMessage("No full lines found to add blank lines after", 2000)
            return

        result = newline.join(new_lines)
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.Start)
        cursor.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
        cursor.insertText(result)
        cursor.endEditBlock()
        self.status.showMessage(f"Inserted {lines_added} blank line(s)", 3000)

    def goto_line(self):
        line_str, ok = QInputDialog.getText(self, "Go To", "Line number:")
        if not ok or not line_str.strip().isdigit():
            return
        line = max(1, int(line_str.strip()))
        block = self.editor.document().findBlockByNumber(line - 1)
        if block.isValid():
            cursor = self.editor.textCursor()
            cursor.setPosition(block.position())
            self.editor.setTextCursor(cursor)
            self.editor.centerCursor()

    def insert_time_date(self):
        now = datetime.now().strftime("%H:%M %d-%m-%Y")  # similar to Notepad style
        self.editor.insertPlainText(now)

    # --- Markdown insertion methods ---
    def _remove_line_start_markdown(self, cursor):
        """Remove existing markdown tags at the start of the line."""
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        line_text = cursor.selectedText()
        
        # Patterns to remove: headings (#), lists (-, 1.), checkboxes (- [ ])
        # Remove heading markers (1-6 # symbols followed by space)
        cleaned = re.sub(r'^#{1,6}\s+', '', line_text)
        # Remove unordered list marker (- followed by space)
        cleaned = re.sub(r'^-\s+', '', cleaned)
        # Remove ordered list marker (number followed by . and space)
        cleaned = re.sub(r'^\d+\.\s+', '', cleaned)
        # Remove checkbox marker (- [ ] or - [x])
        cleaned = re.sub(r'^-\s+\[[xX\s]\]\s+', '', cleaned)
        
        return cleaned
    
    def _insert_heading(self, level: int):
        """Insert markdown heading at the start of current line, removing existing tags."""
        cursor = self.editor.textCursor()
        cleaned_text = self._remove_line_start_markdown(cursor)
        
        # Replace entire line with new heading
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        heading_prefix = "#" * level + " "
        cursor.insertText(heading_prefix + cleaned_text)
        self.editor.setTextCursor(cursor)

    def _insert_unordered_list(self):
        """Insert unordered list marker at the start of current line, removing existing tags."""
        cursor = self.editor.textCursor()
        cleaned_text = self._remove_line_start_markdown(cursor)
        
        # Replace entire line with unordered list
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cursor.insertText("- " + cleaned_text)
        self.editor.setTextCursor(cursor)

    def _insert_ordered_list(self):
        """Insert ordered list marker at the start of current line, removing existing tags."""
        cursor = self.editor.textCursor()
        cleaned_text = self._remove_line_start_markdown(cursor)
        
        # Replace entire line with ordered list
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cursor.insertText("1. " + cleaned_text)
        self.editor.setTextCursor(cursor)

    def _insert_checkbox(self):
        """Insert checkbox at the start of current line, removing existing tags."""
        cursor = self.editor.textCursor()
        cleaned_text = self._remove_line_start_markdown(cursor)
        
        # Replace entire line with checkbox
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cursor.insertText("- [ ] " + cleaned_text)
        self.editor.setTextCursor(cursor)

    def _remove_text_formatting(self, text: str) -> str:
        """Remove existing markdown formatting from text."""
        # Remove in order from most specific to least specific
        # Remove triple asterisks (strong emphasis)
        cleaned = re.sub(r'\*\*\*(.*?)\*\*\*', r'\1', text)
        # Remove double asterisks (strong/bold)
        cleaned = re.sub(r'\*\*(.*?)\*\*', r'\1', cleaned)
        # Remove single asterisks (emphasis/italic)
        cleaned = re.sub(r'\*(.*?)\*', r'\1', cleaned)
        # Remove double equals (highlight)
        cleaned = re.sub(r'==(.*?)==', r'\1', cleaned)
        # Remove double tildes (strikethrough)
        cleaned = re.sub(r'~~(.*?)~~', r'\1', cleaned)
        # Remove triple backticks (code blocks)
        cleaned = re.sub(r'```(.*?)```', r'\1', cleaned, flags=re.DOTALL)
        # Remove single backticks (inline code)
        cleaned = re.sub(r'`(.*?)`', r'\1', cleaned)
        return cleaned
    
    def _wrap_selection(self, prefix: str, suffix: str = None):
        """Wrap selected text with markdown formatting, removing existing formatting."""
        if suffix is None:
            suffix = prefix
        
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            selected_text = cursor.selectedText()
            # Remove existing formatting before applying new one
            cleaned_text = self._remove_text_formatting(selected_text)
            wrapped_text = f"{prefix}{cleaned_text}{suffix}"
            cursor.insertText(wrapped_text)
        else:
            # No selection - insert markers and place cursor between them
            cursor.insertText(f"{prefix}{suffix}")
            # Move cursor back by suffix length
            for _ in range(len(suffix)):
                cursor.movePosition(QTextCursor.Left)
            self.editor.setTextCursor(cursor)

    def _insert_emphasis(self):
        """Insert emphasis (italic) markdown."""
        self._wrap_selection("*")

    def _insert_strong(self):
        """Insert strong (bold) markdown."""
        self._wrap_selection("**")

    def _insert_strong_emphasis(self):
        """Insert strong emphasis (bold italic) markdown."""
        self._wrap_selection("***")

    def _insert_highlight(self):
        """Insert highlight markdown."""
        self._wrap_selection("==")

    def _insert_strikethrough(self):
        """Insert strikethrough markdown."""
        self._wrap_selection("~~")

    def _insert_quote(self):
        """Insert quote markdown at the start of current line or selected lines."""
        cursor = self.editor.textCursor()
        
        if cursor.hasSelection():
            # Handle multiple lines
            start = cursor.selectionStart()
            end = cursor.selectionEnd()
            
            cursor.setPosition(start)
            cursor.movePosition(QTextCursor.StartOfBlock)
            start_block = cursor.blockNumber()
            
            cursor.setPosition(end)
            end_block = cursor.blockNumber()
            
            cursor.setPosition(start)
            cursor.movePosition(QTextCursor.StartOfBlock)
            cursor.beginEditBlock()
            
            for _ in range(end_block - start_block + 1):
                cursor.insertText("> ")
                cursor.movePosition(QTextCursor.NextBlock)
            
            cursor.endEditBlock()
        else:
            # Single line
            cursor.movePosition(QTextCursor.StartOfBlock)
            cursor.insertText("> ")
        
        self.editor.setTextCursor(cursor)

    def _insert_code_block(self):
        """Insert code block markdown."""
        cursor = self.editor.textCursor()
        
        if cursor.hasSelection():
            selected_text = cursor.selectedText()
            # Replace paragraph separator with newline
            selected_text = selected_text.replace("\u2029", "\n")
            code_block = f"```\n{selected_text}\n```"
            cursor.insertText(code_block)
        else:
            cursor.insertText("```\n\n```")
            # Move cursor to the middle line
            cursor.movePosition(QTextCursor.Left, QTextCursor.MoveAnchor, 4)
            self.editor.setTextCursor(cursor)

    def _create_url_validate_fn(self, url_input, status_label, validated_url, insert_btn, validate_btn=None):
        """Return a validate() closure shared by the image and hyperlink dialogs.

        Validation runs in a background thread so the UI stays responsive.
        The polling QTimer is parented to url_input and is therefore stopped
        automatically if the dialog is closed before validation completes.
        """
        def validate():
            url = url_input.text().strip()
            if not url:
                status_label.setText("Please enter a URL")
                status_label.setStyleSheet("color: red;")
                return
            status_label.setText("Validating…")
            status_label.setStyleSheet("color: blue;")
            insert_btn.setEnabled(False)
            if validate_btn is not None:
                validate_btn.setEnabled(False)

            result_box = [None]  # None = pending; (bool, str) = result ready

            def _worker():
                result_box[0] = self._validate_url(url)

            threading.Thread(target=_worker, daemon=True).start()

            # Parent the timer to url_input: Qt will stop and delete it
            # automatically if the dialog is closed before we finish.
            timer = QTimer(url_input)
            timer.setInterval(50)

            def _check():
                if result_box[0] is None:
                    return  # still running
                timer.stop()
                if validate_btn is not None:
                    validate_btn.setEnabled(True)
                is_valid, result = result_box[0]
                if is_valid:
                    validated_url[0] = result
                    status_label.setText("✓ URL is valid")
                    status_label.setStyleSheet("color: green;")
                    insert_btn.setEnabled(True)
                else:
                    validated_url[0] = None
                    status_label.setText(f"✗ {result}")
                    status_label.setStyleSheet("color: red;")

            timer.timeout.connect(_check)
            timer.start()
        return validate

    def _validate_url(self, url: str) -> tuple[bool, str]:
        """Validate URL by attempting to connect to it.
        
        Returns:
            tuple: (is_valid, normalized_url or error_message)
        """
        # Normalize URL
        url = url.strip()
        if not url:
            return False, "URL cannot be empty"
        
        # Add https:// if no scheme specified
        if not url.startswith(("http://", "https://", "ftp://")):
            url = "https://" + url
        
        # Basic URL validation
        try:
            # Try to parse the URL
            import urllib.error
            import urllib.request
            from urllib.parse import urlparse
            parsed = urlparse(url)
            if not parsed.netloc:
                return False, "Invalid URL format"
            
            # Try to connect
            req = urllib.request.Request(url, method='HEAD')
            req.add_header('User-Agent', 'Mozilla/5.0')
            
            try:
                with urllib.request.urlopen(req, timeout=5) as response:
                    if response.status == 200 or response.status == 301 or response.status == 302:
                        return True, url
                    else:
                        return False, f"Server returned status code: {response.status}"
            except urllib.error.HTTPError as e:
                if e.code in (200, 301, 302, 403):  # 403 might still be a valid URL
                    return True, url
                return False, f"HTTP Error: {e.code} - {e.reason}"
            except urllib.error.URLError as e:
                return False, f"Connection failed: {e.reason}"
            except Exception as e:
                return False, f"Connection error: {str(e)}"
        except Exception as e:
            return False, f"Invalid URL: {str(e)}"

    def _insert_image(self):
        """Insert image with URL validation."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Insert Image")
        dialog.setMinimumWidth(500)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        layout = QVBoxLayout()
        
        # URL input
        url_label = QLabel("Image URL:", dialog)
        url_input = QLineEdit(dialog)
        url_input.setPlaceholderText("https://example.com/image.png")
        
        # Alt text input
        alt_label = QLabel("Image description (alt text):", dialog)
        alt_input = QLineEdit(dialog)
        alt_input.setPlaceholderText("Image description")
        
        # Status label
        status_label = QLabel("", dialog)
        status_label.setStyleSheet("color: red;")
        
        # Buttons
        button_layout = QHBoxLayout()
        insert_btn = QPushButton("Insert", dialog)
        cancel_btn = QPushButton("Cancel", dialog)
        validate_btn = QPushButton("Validate URL", dialog)
        
        button_layout.addWidget(validate_btn)
        button_layout.addStretch()
        button_layout.addWidget(insert_btn)
        button_layout.addWidget(cancel_btn)
        
        layout.addWidget(url_label)
        layout.addWidget(url_input)
        layout.addWidget(alt_label)
        layout.addWidget(alt_input)
        layout.addWidget(status_label)
        layout.addLayout(button_layout)
        
        dialog.setLayout(layout)
        
        validated_url = [None]  # Use list to store in closure
        validate = self._create_url_validate_fn(url_input, status_label, validated_url, insert_btn, validate_btn)
        
        def insert():
            url = url_input.text().strip()
            alt = alt_input.text().strip()
            
            if not url:
                status_label.setText("Please enter a URL")
                status_label.setStyleSheet("color: red;")
                return
            
            # If not validated yet, validate now
            if validated_url[0] is None:
                is_valid, result = self._validate_url(url)
                if is_valid:
                    validated_url[0] = result
                else:
                    reply = QMessageBox.question(
                        dialog,
                        "URL Validation Failed",
                        f"{result}\n\nDo you want to insert anyway?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No
                    )
                    if reply == QMessageBox.No:
                        return
                    validated_url[0] = url if url.startswith(("http://", "https://")) else ("https://" + url)
            
            # Insert markdown
            markdown = f"![{alt}]({validated_url[0]})"
            self.editor.insertPlainText(markdown)
            dialog.accept()
        
        validate_btn.clicked.connect(validate)
        insert_btn.clicked.connect(insert)
        cancel_btn.clicked.connect(dialog.reject)
        
        dialog.exec()

    def _insert_hyperlink(self):
        """Insert hyperlink with URL validation."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Insert Hyperlink")
        dialog.setMinimumWidth(500)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        layout = QVBoxLayout()
        
        # Text input
        text_label = QLabel("Link text:", dialog)
        text_input = QLineEdit(dialog)
        text_input.setPlaceholderText("Click here")
        
        # URL input
        url_label = QLabel("URL:", dialog)
        url_input = QLineEdit(dialog)
        url_input.setPlaceholderText("https://example.com")
        
        # Pre-fill with selection if any
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            text_input.setText(cursor.selectedText())
        
        # Status label
        status_label = QLabel("", dialog)
        status_label.setStyleSheet("color: red;")
        
        # Buttons
        button_layout = QHBoxLayout()
        insert_btn = QPushButton("Insert", dialog)
        cancel_btn = QPushButton("Cancel", dialog)
        validate_btn = QPushButton("Validate URL", dialog)
        
        button_layout.addWidget(validate_btn)
        button_layout.addStretch()
        button_layout.addWidget(insert_btn)
        button_layout.addWidget(cancel_btn)
        
        layout.addWidget(text_label)
        layout.addWidget(text_input)
        layout.addWidget(url_label)
        layout.addWidget(url_input)
        layout.addWidget(status_label)
        layout.addLayout(button_layout)
        
        dialog.setLayout(layout)
        
        validated_url = [None]  # Use list to store in closure
        validate = self._create_url_validate_fn(url_input, status_label, validated_url, insert_btn, validate_btn)
        
        def insert():
            text = text_input.text().strip()
            url = url_input.text().strip()
            
            if not url:
                status_label.setText("Please enter a URL")
                status_label.setStyleSheet("color: red;")
                return
            
            if not text:
                text = url
            
            # If not validated yet, validate now
            if validated_url[0] is None:
                is_valid, result = self._validate_url(url)
                if is_valid:
                    validated_url[0] = result
                else:
                    reply = QMessageBox.question(
                        dialog,
                        "URL Validation Failed",
                        f"{result}\n\nDo you want to insert anyway?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No
                    )
                    if reply == QMessageBox.No:
                        return
                    validated_url[0] = url if url.startswith(("http://", "https://")) else ("https://" + url)
            
            # Insert markdown - replace selection or insert at cursor
            markdown = f"[{text}]({validated_url[0]})"
            cursor = self.editor.textCursor()
            cursor.insertText(markdown)
            dialog.accept()
        
        validate_btn.clicked.connect(validate)
        insert_btn.clicked.connect(insert)
        cancel_btn.clicked.connect(dialog.reject)
        
        dialog.exec()

    def _insert_horizontal_rule(self):
        """Insert horizontal rule markdown."""
        cursor = self.editor.textCursor()
        cursor.insertText("\n---\n")

    def _insert_table(self):
        """Insert a basic markdown table template."""
        table = """| Header 1 | Header 2 | Header 3 |
| -------- | -------- | -------- |
| Cell 1   | Cell 2   | Cell 3   |
| Cell 4   | Cell 5   | Cell 6   |
"""
        cursor = self.editor.textCursor()
        cursor.insertText(table)

    # --- PDF Export methods ---
    def _export_text_to_pdf(self):
        """Export plain text file to PDF with filename header and page numbers."""
        # Check if current file is .txt
        if self.current_path:
            ext = Path(self.current_path).suffix.lower()
            if ext not in ['.txt', '']:
                QMessageBox.information(
                    self,
                    "Export Text to PDF",
                    "This feature is for plain text files (.txt).\nFor Markdown files (.md), use 'Export Markdown to PDF'."
                )
                return
        
        # Get save location
        default_name = "Untitled.pdf"
        if self.current_path:
            default_name = Path(self.current_path).stem + ".pdf"
        
        self._pre_file_dialog()
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Text to PDF",
            str(self.default_directory / default_name),
            "PDF Files (*.pdf)",
        )
        self._post_file_dialog()

        if not save_path:
            return

        if not HAS_PRINT_SUPPORT:
            QMessageBox.critical(self, "Export Failed",
                                 "PDF export requires QtPrintSupport, which is not available.")
            return
        
        try:
            # Create printer
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(save_path)
            printer.setPageSize(QPageSize(QPageSize.A4))
            # Set margins: left, top, right, bottom in millimeters
            margins = QMarginsF(15, 20, 15, 20)
            printer.setPageMargins(margins, _MARGIN_UNIT_MM)
            
            # Create document
            doc = QTextDocument()
            doc.setDefaultFont(self.editor.font())
            
            # Build content with header
            content = ""
            if self.current_path:
                filename = Path(self.current_path).name
                content = f"{filename}\n{'─' * 80}\n\n"
            
            content += self.editor.toPlainText()
            doc.setPlainText(content)
            
            # Print to PDF
            doc.print_(printer)
            self._verify_pdf_written(save_path)

            self.status.showMessage(f"Exported to: {save_path}", 3000)
            self._show_export_success_dialog("Text file", save_path)
            
        except Exception as e:
            QMessageBox.critical(
                self,
                "Export Failed",
                f"Could not export to PDF:\n{str(e)}"
            )

    @staticmethod
    def _verify_pdf_written(save_path: str) -> None:
        """Raise if QPrinter did not actually produce the PDF.

        QPrinter opens its output through QFile -- so inside the sandbox the
        panel's grant does apply, the same way it does for a text save -- but
        neither setOutputFileName() nor QTextDocument.print_() reports a
        failure to the caller.  Without this the export path shows its success
        dialog over a file that was never written.

        QFileInfo rather than Path.exists(), so the check goes through the same
        file engine that did the writing.
        """
        info = QFileInfo(save_path)
        if not info.exists() or info.size() <= 0:
            raise OSError(
                "The PDF was not written.  macOS may have denied access to "
                f"this location:\n{save_path}"
            )

    def _show_export_success_dialog(self, export_label: str, save_path: str, note: str = ""):
        """Show export success dialog with quick path actions."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Export Successful")
        dialog.setMinimumWidth(560)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(f"{export_label} exported to:"))

        path_row = QHBoxLayout()
        path_edit = QLineEdit(save_path)
        path_edit.setReadOnly(True)
        path_edit.setCursorPosition(0)
        path_row.addWidget(path_edit)

        copy_btn = QPushButton()
        copy_icon = QIcon.fromTheme("edit-copy")
        if copy_icon.isNull():
            copy_btn.setIcon(self.style().standardIcon(QStyle.SP_FileDialogDetailedView))
        else:
            copy_btn.setIcon(copy_icon)
        copy_btn.setToolTip("Copy path")
        copy_btn.setFixedWidth(34)

        open_btn = QPushButton()
        open_icon = QIcon.fromTheme("document-open")
        if open_icon.isNull():
            open_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogOpenButton))
        else:
            open_btn.setIcon(open_icon)
        open_btn.setToolTip("Open exported PDF")
        open_btn.setFixedWidth(34)

        path_row.addWidget(copy_btn)
        path_row.addWidget(open_btn)
        layout.addLayout(path_row)

        if note:
            note_label = QLabel(note)
            note_label.setWordWrap(True)
            layout.addWidget(note_label)

        button_box = QDialogButtonBox(QDialogButtonBox.Close, dialog)
        layout.addWidget(button_box)

        def copy_path_to_clipboard():
            QApplication.clipboard().setText(save_path)
            self.status.showMessage("Export path copied to clipboard", 2500)

        def open_exported_pdf():
            # save_path exactly as the panel returned it -- resolving it first
            # would miss the grant Qt stored under that string.
            if not _sandbox_open_externally(save_path):
                QMessageBox.warning(
                    dialog,
                    "Could Not Open",
                    f"The PDF was exported successfully, but Neight could not "
                    f"hand it to another application:\n\n{save_path}\n\n"
                    "Open it from Finder instead.",
                )

        copy_btn.clicked.connect(copy_path_to_clipboard)
        open_btn.clicked.connect(open_exported_pdf)
        button_box.rejected.connect(dialog.reject)

        dialog.exec()

    # Markdown extensions used for BOTH preview and PDF export.
    #
    # sane_lists matters: without it python-markdown merges an ordered list that
    # is immediately followed by a bulleted one into a single <ol>, flattening
    # both.  That silently mis-rendered lists in exported PDFs.
    MARKDOWN_EXTENSIONS = ('extra', 'codehilite', 'tables', 'toc', 'sane_lists')

    # Markdown source larger than this re-renders on demand rather than live, so
    # a debounced preview cannot stall the UI thread on a big document.
    PREVIEW_LIVE_LIMIT_CHARS = 200_000

    @staticmethod
    def _markdown_task_lists_to_symbols(html_text: str) -> str:
        """Render GitHub task list markers as check boxes.

        Qt's rich-text engine has no <input type=checkbox>, so the raw "[ ]" and
        "[x]" survive into the output as literal brackets.  Substituting the
        box characters costs nothing and reads correctly in both preview and PDF.
        """
        # Markdown emits a tight item as "<li>[ ] text</li>" but a loose one —
        # any list containing a blank line — as "<li><p>[ ] text</p></li>".
        # Both shapes have to be handled or checkboxes appear in some lists only.
        html_text = re.sub(r'(<li>\s*(?:<p>\s*)?)\[ \]\s*', r'\1☐ ', html_text)
        return re.sub(r'(<li>\s*(?:<p>\s*)?)\[[xX]\]\s*', r'\1☑ ', html_text)

    def _markdown_to_styled_html(self, markdown_text: str, *, for_screen: bool) -> Optional[str]:
        """Convert Markdown to styled HTML for Qt's rich-text engine.

        One renderer for the on-screen preview and the PDF export, so the two can
        never drift: what the preview shows is what the PDF will contain.

        ``for_screen`` selects theme-aware colours (the preview must not flash
        white in dark mode) and a slightly roomier layout; the PDF keeps the
        print-oriented palette.  Returns None when the markdown package is
        unavailable, letting the caller fall back.
        """
        try:
            import markdown
        except ImportError:
            return None

        html_content = markdown.markdown(
            markdown_text, extensions=list(self.MARKDOWN_EXTENSIONS)
        )
        html_content = self._markdown_task_lists_to_symbols(html_content)

        font = self.editor.font()
        family = font.family()
        size_pt = font.pointSize() if font.pointSize() > 0 else 12

        dark = for_screen and self._is_dark_mode_active()
        if dark:
            fg, muted = "#e8eaed", "#9aa0a6"
            code_bg, rule = "#2a2d2e", "#5f6368"
            table_head_bg, border = "#35383a", "#5f6368"
            link = "#8ab4f8"
        else:
            fg, muted = "#202124", "#666666"
            code_bg, rule = "#f4f4f4", "#cccccc"
            table_head_bg, border = "#f2f2f2", "#dddddd"
            link = "#1a73e8"

        # The codehilite extension marks up code as <span class="k"> and friends;
        # without Pygments' stylesheet those classes are invisible and highlighting
        # silently does nothing.  The style is chosen per theme so code is never
        # rendered dark-on-dark.  Pygments is a pinned dependency, but the app must
        # still render if a source checkout lacks it.
        highlight_css = ""
        try:
            from pygments.formatters import HtmlFormatter
            highlight_css = HtmlFormatter(
                style="monokai" if dark else "default"
            ).get_style_defs(".codehilite")
        except Exception:
            pass

        # Qt's rich text supports roughly HTML4 + CSS 2.1.  Notably border-left
        # is ignored, so a blockquote is marked with a background tint and an
        # indent rather than the usual left bar.
        return f"""<html><head><style>
body {{ font-family: {family}; font-size: {size_pt}pt; color: {fg}; }}
h1 {{ font-size: 2em; margin-top: 0.67em; margin-bottom: 0.67em; }}
h2 {{ font-size: 1.5em; margin-top: 0.83em; margin-bottom: 0.83em; }}
h3 {{ font-size: 1.17em; margin-top: 1em; margin-bottom: 1em; }}
a {{ color: {link}; }}
code {{ background-color: {code_bg}; padding: 2px 4px; font-family: monospace; }}
pre {{ background-color: {code_bg}; padding: 10px; }}
blockquote {{ background-color: {code_bg}; color: {muted};
              margin-left: 0px; padding-left: 12px; padding-right: 12px; }}
hr {{ height: 1px; background-color: {rule}; }}
table {{ border-collapse: collapse; width: 100%; margin: 1em 0; }}
th, td {{ border: 1px solid {border}; padding: 8px; text-align: left; }}
th {{ background-color: {table_head_bg}; }}
{highlight_css}
</style></head><body>
{html_content}
</body></html>"""

    # ------------------------------------------------------------------
    # Markdown preview (split view)
    # ------------------------------------------------------------------

    def _current_file_is_markdown(self) -> bool:
        """True when the open document is a Markdown file.

        Preview is offered only for .md/.markdown, matching how Export Markdown
        to PDF is already gated in _update_export_menu_visibility.
        """
        if not self.current_path:
            return False
        return Path(self.current_path).suffix.lower() in ('.md', '.markdown')

    def _toggle_markdown_preview(self, enabled: bool) -> None:
        """Show or hide the preview pane and remember the choice."""
        enabled = bool(enabled)
        if enabled and not self._current_file_is_markdown():
            self._sync_action_checked(self.markdown_preview_act, False)
            self.status.showMessage(
                "Markdown preview is available for .md files — save this document as .md first",
                4000,
            )
            return

        if not enabled and self._markdown_preview_visible:
            # Remember the divider position so re-opening restores the layout.
            sizes = self.editor_splitter.sizes()
            if len(sizes) == 2 and sizes[1] > 0:
                self._preview_split_sizes = sizes

        self._markdown_preview_visible = enabled
        self.preview.setVisible(enabled)

        if enabled:
            self._apply_preview_split_sizes()
            self._refresh_markdown_preview()
            self.status.showMessage("Markdown preview shown", 2000)
        else:
            self._preview_timer.stop()
            self.status.showMessage("Markdown preview hidden", 2000)

        self._save_preferences()

    def _apply_preview_split_sizes(self) -> None:
        """Restore the saved divider position, defaulting to an even split."""
        total = max(self.editor_splitter.width(), 400)
        sizes = self._preview_split_sizes
        if not (isinstance(sizes, list) and len(sizes) == 2
                and all(isinstance(s, int) and s > 0 for s in sizes)):
            sizes = [total // 2, total - total // 2]
        else:
            # Saved sizes come from a possibly different window width; scale them
            # so the *ratio* is preserved rather than the absolute pixels.
            saved_total = sizes[0] + sizes[1]
            if saved_total > 0:
                left = int(total * sizes[0] / saved_total)
                sizes = [max(120, left), max(120, total - left)]
        self.editor_splitter.setSizes(sizes)

    def _schedule_preview_refresh(self) -> None:
        """Queue a preview re-render after the user pauses typing."""
        if not self._markdown_preview_visible:
            return
        if not self._preview_live:
            # Large document: mark stale and let the user refresh explicitly
            # rather than re-converting the whole file on every pause.
            self._preview_stale = True
            return
        self._preview_timer.start()

    def _refresh_markdown_preview(self) -> None:
        """Re-render the preview from the current editor contents."""
        if not self._markdown_preview_visible:
            return
        text = self.editor.toPlainText()

        # Decide live vs on-demand from the document size, and say so once.
        was_live = self._preview_live
        self._preview_live = len(text) <= self.PREVIEW_LIVE_LIMIT_CHARS
        if was_live and not self._preview_live:
            self.status.showMessage(
                "Large document — preview now updates on demand "
                "(Markdown › Refresh Preview)", 6000,
            )

        # Keep the reader's place across a re-render.
        scroll = self.preview.verticalScrollBar()
        previous = scroll.value()
        at_bottom = previous >= scroll.maximum() - 2

        html_text = self._markdown_to_styled_html(text, for_screen=True)
        if html_text is None:
            self.preview.setPlainText(
                "Markdown preview needs the 'markdown' package, which is not available "
                "in this build."
            )
            return
        self.preview.setFont(self.editor.font())
        self.preview.showHtml(html_text)

        scroll.setValue(scroll.maximum() if at_bottom
                        else min(previous, scroll.maximum()))
        self._preview_stale = False

    def _refresh_markdown_preview_now(self) -> None:
        """Manual refresh — also used to clear the stale state on large files."""
        if not self._markdown_preview_visible:
            self.status.showMessage("Markdown preview is not shown", 2000)
            return
        self._preview_timer.stop()
        self._refresh_markdown_preview()
        self.status.showMessage("Preview refreshed", 1500)

    def _update_markdown_preview_availability(self) -> None:
        """Enable/disable preview actions, and close the pane for non-Markdown files."""
        is_md = self._current_file_is_markdown()
        self.markdown_preview_act.setEnabled(is_md)
        self.markdown_refresh_preview_act.setEnabled(is_md and self._markdown_preview_visible)
        if not is_md and self._markdown_preview_visible:
            self._sync_action_checked(self.markdown_preview_act, False)
            self._toggle_markdown_preview(False)
        elif is_md and self._markdown_preview_visible:
            self._refresh_markdown_preview()

    def _is_dark_mode_active(self) -> bool:
        """True when the editor is currently showing a dark palette."""
        mode = getattr(self, '_appearance_theme_mode', 'follow_os')
        if mode == 'dark':
            return True
        if mode == 'light':
            return False
        if mode == 'custom':
            return QColor(getattr(self, '_appearance_custom_bg', '#202124')).lightness() < 128
        try:
            return self._is_os_dark_mode()
        except Exception:
            return False

    def _export_markdown_to_pdf(self):
        """Export markdown file to PDF with proper rendering."""
        # Check if current file is .md
        if self.current_path:
            ext = Path(self.current_path).suffix.lower()
            if ext not in ['.md', '.markdown']:
                QMessageBox.information(
                    self,
                    "Export Markdown to PDF",
                    "This feature is for Markdown files (.md).\nFor plain text files (.txt), use 'Export Text to PDF'."
                )
                return
        
        # Get save location
        default_name = "Untitled.pdf"
        if self.current_path:
            default_name = Path(self.current_path).stem + ".pdf"
        
        self._pre_file_dialog()
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Markdown to PDF",
            str(self.default_directory / default_name),
            "PDF Files (*.pdf)",
        )
        self._post_file_dialog()

        if not save_path:
            return

        try:
            # Try to import markdown library
            try:
                import markdown
                has_markdown = True
            except ImportError:
                has_markdown = False
            
            if not HAS_PRINT_SUPPORT:
                QMessageBox.critical(self, "Export Failed",
                                     "PDF export requires QtPrintSupport, which is not available.")
                return
            
            # Create printer
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(save_path)
            printer.setPageSize(QPageSize(QPageSize.A4))
            # Set margins: left, top, right, bottom in millimeters
            margins = QMarginsF(15, 20, 15, 20)
            printer.setPageMargins(margins, _MARGIN_UNIT_MM)
            
            # Create document
            doc = _ExportDocument()
            doc.setDefaultFont(self.editor.font())
            
            markdown_text = self.editor.toPlainText()
            
            styled_html = (
                self._markdown_to_styled_html(markdown_text, for_screen=False)
                if has_markdown else None
            )
            if styled_html is not None:
                # Same renderer the on-screen preview uses, so the PDF cannot
                # disagree with what the user just previewed.
                doc.setHtml(styled_html)
                _remove_unsafe_images(doc)
            else:
                # Fallback: simple text with basic markdown rendering
                # This is a simplified version if markdown library is not available
                lines = markdown_text.split('\n')
                html_lines = []
                
                for line in lines:
                    # HTML-escape content so user text cannot corrupt PDF HTML structure.
                    # html.escape does not affect markdown syntax chars (*, #, ~, `).
                    safe = html.escape(line)
                    # Headers
                    if safe.startswith('######'):
                        html_lines.append(f'<h6>{safe[6:].strip()}</h6>')
                    elif safe.startswith('#####'):
                        html_lines.append(f'<h5>{safe[5:].strip()}</h5>')
                    elif safe.startswith('####'):
                        html_lines.append(f'<h4>{safe[4:].strip()}</h4>')
                    elif safe.startswith('###'):
                        html_lines.append(f'<h3>{safe[3:].strip()}</h3>')
                    elif safe.startswith('##'):
                        html_lines.append(f'<h2>{safe[2:].strip()}</h2>')
                    elif safe.startswith('#'):
                        html_lines.append(f'<h1>{safe[1:].strip()}</h1>')
                    # Horizontal rule
                    elif safe.strip() in ['---', '***', '___']:
                        html_lines.append('<hr>')
                    # Lists
                    elif safe.strip().startswith('- '):
                        html_lines.append(f'<li>{safe.strip()[2:]}</li>')
                    # Bold italic
                    elif '***' in safe:
                        safe = re.sub(r'\*\*\*(.*?)\*\*\*', r'<strong><em>\1</em></strong>', safe)
                        html_lines.append(f'<p>{safe}</p>')
                    # Bold
                    elif '**' in safe:
                        safe = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', safe)
                        html_lines.append(f'<p>{safe}</p>')
                    # Italic
                    elif '*' in safe:
                        safe = re.sub(r'\*(.*?)\*', r'<em>\1</em>', safe)
                        html_lines.append(f'<p>{safe}</p>')
                    else:
                        if safe.strip():
                            html_lines.append(f'<p>{safe}</p>')
                        else:
                            html_lines.append('<br>')
                
                basic_html = f"""
                <html>
                <head>
                    <style>
                        body {{ font-family: {self.editor.font().family()}; font-size: {self.editor.font().pointSize()}pt; }}
                        h1 {{ font-size: 2em; }}
                        h2 {{ font-size: 1.5em; }}
                        h3 {{ font-size: 1.17em; }}
                    </style>
                </head>
                <body>
                    {''.join(html_lines)}
                </body>
                </html>
                """
                doc.setHtml(basic_html)
            
            # Print to PDF
            doc.print_(printer)
            self._verify_pdf_written(save_path)

            self.status.showMessage(f"Exported to: {save_path}", 3000)
            
            msg = ""
            if not has_markdown:
                msg = "Note: For better markdown rendering, install the 'markdown' package:\npip install markdown"

            self._show_export_success_dialog("Markdown file", save_path, msg)
            
        except Exception as e:
            QMessageBox.critical(
                self,
                "Export Failed",
                f"Could not export to PDF:\n{str(e)}"
            )

    @staticmethod
    def _whats_new_html() -> str:
        """The About box's summary of this version and the one before it.

        The previous version differs by platform: 2026.090 was Windows only.
        Update with every release; CHANGELOG.md has the full record.
        """
        previous = (
            "<b>Before that, in 2026.090</b><br>"
            "• Opens on PCs with Smart App Control turned on"
            if sys.platform == "win32" else
            "<b>Before that, in 2026.089</b><br>"
            "• Reliable saving in OneDrive, Dropbox and iCloud Drive<br>"
            "• Blocked saves are kept safe and retried<br>"
            "• Writing Folders, in the Mac App Store version"
        )
        return (
            "<b>New in 2026.091</b><br>"
            "• Fixed Neight freezing at launch or while resizing the window<br>"
            "• A file that stops Neight starting is not reopened the next time<br>"
            "• Saving no longer freezes when a network or cloud disk stops responding<br>"
            "• Safer Markdown preview for files from other people<br><br>"
            f"{previous}<br><br>"
            "<a href='https://github.com/venkatarangan/neight/blob/main/CHANGELOG.md'>All changes</a>"
        )

    def show_about(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("About")
        msg.setText(
            f"<b>Neight v{VERSION}</b> · pronounced \"N8\" · Handcrafted with AI<br><br>"
            "A text editor made for writers who write in Tamil and English on Windows and macOS — built for real writing.<br><br>"

            f"{self._whats_new_html()}<br><br>"

            "Brewed at <a href='https://venkatarangan.com'>venkatarangan.com</a> with GitHub Copilot and Madras filter coffee.<br><br>"
            "<span style='color:#666;'>Provided AS IS. No warranty of performance, accuracy, or fitness for a particular purpose.</span><br><br>"
            "<span style='color:#666;'>Full details: "
            "<a href='https://github.com/venkatarangan/neight/blob/main/README.md'>README</a> | "
            "<a href='https://github.com/venkatarangan/neight/blob/main/PRIVACY.md'>Privacy</a></span>"
        )
        # Use the app's own icon instead of the platform information icon.
        icon = self.windowIcon()
        if icon.isNull():
            # macOS frozen build: icon is in Contents/Resources/ next to the bundle.
            if sys.platform == "darwin" and getattr(sys, "frozen", False):
                icns_path = Path(sys.executable).resolve().parent.parent / "Resources" / "neight.icns"
                if icns_path.exists():
                    icon = QIcon(str(icns_path))
            if icon.isNull():
                # Source / dev run fallback — check both icon formats.
                for _name in ("neight.icns", "neight.ico"):
                    _p = Path(__file__).resolve().parent / _name
                    if _p.exists():
                        icon = QIcon(str(_p))
                        if not icon.isNull():
                            break
        if not icon.isNull():
            msg.setIconPixmap(icon.pixmap(64, 64))
        msg.exec()

    def _open_project_page(self):
        """Open the Neight project page in the user's browser.

        Neight does not check for updates itself: Store installs update
        automatically, and this is simply a link out for anyone running a
        direct download.
        """
        QDesktopServices.openUrl(
            QUrl("https://github.com/venkatarangan/neight")
        )

    def _grant_writing_folder(self) -> bool:
        """Ask for one folder and remember it for good.

        The bookmark is minted inside this call, while the panel's grant is
        still live.  That is the only moment macOS will vend one -- the reason
        the 2026.086 attempt at durable permissions failed is that it tried
        afterwards, when Qt had already taken the grant.
        """
        self._pre_file_dialog()
        folder = QFileDialog.getExistingDirectory(
            self, "Choose a folder Neight may always save in",
            str(self.default_directory),
        )
        self._post_file_dialog()
        if not folder:
            return False
        ok, reason = _sandbox_grants.remember_folder(folder)
        self._write_autosave_log(f"GRANTS: folder {folder!r} granted={ok} ({reason})")
        if not ok:
            QMessageBox.warning(self, "Folder Not Remembered", reason)
            return False
        self.status.showMessage(
            f"Neight can now always save in {Path(folder).name}", 4000)
        # A queued write may have been waiting for exactly this.
        if self.saver.has_pending() and self.current_path \
                and _is_within(self.current_path, folder):
            self.saver.flush()
        return True

    def _show_writing_folders(self):
        """Review and change the folders Neight may always save in."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Writing Folders")
        dialog.setMinimumWidth(560)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        layout = QVBoxLayout(dialog)
        blurb = QLabel(
            "Neight can always save in these folders — including after OneDrive "
            "or Dropbox has synced a file, which is when a per-file permission "
            "is otherwise lost. One folder covers everything inside it, and "
            "saves there are written atomically.",
            dialog,
        )
        blurb.setWordWrap(True)
        layout.addWidget(blurb)
        listing = QListWidget(dialog)
        layout.addWidget(listing)

        def _refresh():
            listing.clear()
            folders = _sandbox_grants.folders()
            if not folders:
                listing.addItem("No folders granted yet.")
                return
            for folder in folders:
                mark = "✓" if folder["verified"] else "⚠"
                note = "" if folder["verified"] else f"   ({folder['note']})"
                item = QListWidgetItem(f"{mark}  {folder['path']}{note}")
                item.setData(Qt.UserRole, folder["path"])
                listing.addItem(item)

        _refresh()
        row = QHBoxLayout()
        add_btn = QPushButton("Add Folder…", dialog)
        forget_btn = QPushButton("Forget Selected", dialog)
        done_btn = QPushButton("Done", dialog)
        done_btn.setDefault(True)
        row.addWidget(add_btn)
        row.addWidget(forget_btn)
        row.addStretch(1)
        row.addWidget(done_btn)
        layout.addLayout(row)

        def _add():
            if self._grant_writing_folder():
                _refresh()

        def _forget():
            item = listing.currentItem()
            path = item.data(Qt.UserRole) if item is not None else None
            if not path:
                return
            _sandbox_grants.forget_folder(path)
            self._write_autosave_log(f"GRANTS: folder forgotten {path!r}")
            _refresh()

        add_btn.clicked.connect(_add)
        forget_btn.clicked.connect(_forget)
        done_btn.clicked.connect(dialog.accept)
        dialog.exec()

    def _offer_writing_folders_setup(self):
        """Ask once, after updating, for the folders this person writes in.

        A per-file permission in a cloud-synced folder will be lost sooner or
        later -- that is the whole finding behind this release -- and Neight now
        recovers from it on its own.  A folder permission is better than
        recovering: the loss cannot happen in the first place, and saves there
        become atomic again.  It costs one dialog, once, which is why it is
        asked for plainly at a moment when nobody is mid-sentence, rather than
        the first time a save is refused.

        Asked once per version that introduces it, and never again if declined:
        everything works without it, just with retries behind the scenes.
        """
        if not _macos_is_sandboxed():
            return
        if self._settings_cache.get("writing_folders_setup"):
            return
        if _sandbox_grants.folders():
            self._settings_cache["writing_folders_setup"] = VERSION
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle("Keep Saving Reliable")
        box.setText(
            "Neight can save more reliably if you tell it which folders you "
            "write in.\n\n"
            "In the Mac App Store build, macOS grants permission one file at a "
            "time, and a cloud folder like OneDrive or Dropbox can quietly "
            "withdraw it when it syncs. Granting a folder once removes that "
            "problem for everything inside it, and lets Neight write your "
            "saves atomically.\n\n"
            "You can do this later from Settings › Writing Folders."
        )
        choose = box.addButton("Choose a Folder…", QMessageBox.AcceptRole)
        box.addButton("Not Now", QMessageBox.RejectRole)
        box.setDefaultButton(choose)
        box.exec()
        # Recorded whichever way they answered: this is an offer, not a nag.
        self._settings_cache["writing_folders_setup"] = VERSION
        if box.clickedButton() is choose:
            while self._grant_writing_folder():
                more = QMessageBox.question(
                    self, "Another Folder?",
                    "Add another folder you write in?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
                )
                if more != QMessageBox.Yes:
                    break
        self._save_preferences()

    def _show_debug_info(self):
        """Show a dialog with diagnostic information useful for bug reports."""
        lines = []

        # Neight version
        try:
            lines.append(f"Neight Version      : {VERSION}")
        except Exception:
            lines.append("Neight Version      : N/A")

        # OS version (Windows, macOS, or generic)
        try:
            if sys.platform == "win32":
                release, ver, csd, ptype = platform.win32_ver()
                lines.append(f"Windows Version     : {release}  (Build {ver})")
            elif sys.platform == "darwin":
                release, versioninfo, machine = platform.mac_ver()
                lines.append(f"macOS Version       : {release}  ({machine})")
            else:
                lines.append(f"OS Version          : {platform.platform()}")
        except Exception:
            try:
                lines.append(f"OS Version          : {platform.platform()}")
            except Exception:
                lines.append("OS Version          : N/A")

        # Screen resolution
        try:
            screen = QGuiApplication.primaryScreen()
            sz = screen.size()
            dpr = screen.devicePixelRatio()
            lines.append(f"Screen Resolution   : {sz.width()} x {sz.height()} px  (DPR {dpr:.1f})")
        except Exception:
            lines.append("Screen Resolution   : N/A")

        # Python version
        try:
            lines.append(f"Python Version      : {sys.version}")
        except Exception:
            lines.append("Python Version      : N/A")

        # Qt / binding version
        try:
            import PySide6.QtCore as _qtcore
            import PySide6 as _ps6
            lines.append(f"Qt Runtime          : PySide6 {_ps6.__version__}  (Qt {_qtcore.qVersion()})")
        except Exception:
            lines.append("Qt Runtime          : PySide6 (version unavailable)")

        # Installed keyboard layouts / IMEs
        lines.append("")
        lines.append("Installed Keyboard Layouts / IMEs:")
        try:
            ime_list = get_installed_ime_list()
            if ime_list:
                for klid, name in ime_list:
                    lines.append(f"  [{klid}]  {name}")
            else:
                lines.append("  (none found)")
        except Exception:
            lines.append("  N/A")

        # ── Appearance / editor settings ─────────────────────────────────────
        lines.append("")
        lines.append("Appearance & Editor Settings:")
        try:
            ef = self.editor.font()
            fam = ef.family() or "(system default)"
            fsize = ef.pointSize()
            lines.append(f"  Font                : {fam} {fsize} pt")
        except Exception:
            lines.append("  Font                : N/A")
        try:
            theme_labels = {
                "follow_os": "Follow OS",
                "light": "Light",
                "dark": "Dark",
            }
            theme = getattr(self, "_appearance_theme_mode", "follow_os")
            lines.append(f"  Color Mode          : {theme_labels.get(theme, theme)}")
        except Exception:
            lines.append("  Color Mode          : N/A")
        try:
            spacing_labels = {
                "condensed": "Condensed",
                "single_line": "Single Line",
                "one_half_lines": "1.5 Lines",
                "double": "Double",
                "triple": "Triple",
            }
            sp = getattr(self, "_line_spacing_preset", "single_line")
            lines.append(f"  Line Spacing        : {spacing_labels.get(sp, sp)}")
        except Exception:
            lines.append("  Line Spacing        : N/A")
        try:
            margin = getattr(self.editor, "_text_margin_percent", 0)
            lines.append(f"  Text Margins        : {margin}%")
        except Exception:
            lines.append("  Text Margins        : N/A")
        try:
            interval = getattr(self, "_autosave_interval_minutes", 0)
            autosave_str = f"Every {interval} min" if interval > 0 else "Disabled"
            lines.append(f"  Auto-Save           : {autosave_str}")
        except Exception:
            lines.append("  Auto-Save           : N/A")
        try:
            counters = []
            if getattr(self, "_status_show_words", True):
                counters.append("Words")
            if getattr(self, "_status_show_sentences", True):
                counters.append("Sentences")
            if getattr(self, "_status_show_chars", True):
                counters.append("Characters")
            if getattr(self, "_reading_time_enabled", False):
                counters.append("Reading Time")
            if getattr(self, "_status_show_line", True):
                counters.append("Line")
            if getattr(self, "_status_show_col", True):
                counters.append("Column")
            lines.append(f"  Status Bar Counters : {', '.join(counters) if counters else '(none)'}")
        except Exception:
            lines.append("  Status Bar Counters : N/A")
        try:
            lines.append(f"  Continue Last File  : {'On' if getattr(self, '_restore_last_session', False) else 'Off'}")
        except Exception:
            lines.append("  Continue Last File  : N/A")
        try:
            lines.append(f"  Auto-Hide Scrollbar : {'On' if getattr(self, '_auto_hide_scrollbar', False) else 'Off'}")
        except Exception:
            lines.append("  Auto-Hide Scrollbar : N/A")
        try:
            ln = self.editor._line_numbers_visible if hasattr(self.editor, "_line_numbers_visible") else False
            lines.append(f"  Gutter Line Numbers : {'On' if ln else 'Off'}")
        except Exception:
            lines.append("  Gutter Line Numbers : N/A")
        try:
            lines.append(f"  Partial Word Highlight: {'On' if getattr(self, '_unicode_substring_highlight', False) else 'Off'}")
        except Exception:
            lines.append("  Partial Word Highlight: N/A")
        try:
            lines.append(f"  Word Wrap           : {'On' if self.editor.wordWrapMode() != 0 else 'Off'}")
        except Exception:
            lines.append("  Word Wrap           : N/A")

        # Saving, in enough detail to diagnose a report without another signed
        # round trip.  Which permission is carrying the writes is the whole
        # question in the Store build, and until this was written down the only
        # way to answer it was to guess.
        try:
            lines.append("")
            lines.append("SAVING")
            if self.saver.has_pending():
                lines.append(f"  Pending write       : yes — {self.saver.pending_error()}")
                lines.append(f"  Text kept at        : {self.saver.pending_copy()}")
            else:
                lines.append("  Pending write       : none")
            lines.append(f"  Writes since grant  : {self.saver.writes_since_grant()}")
            if _macos_is_sandboxed():
                folder = (_sandbox_grants.writable_folder_for(self.current_path)
                          if self.current_path else None)
                lines.append(f"  This file writes via: "
                             f"{'granted folder ' + folder if folder else 'Qt grant (not atomic)'}")
                lines.append(f"  Access pinned       : "
                             f"{'yes' if _sandbox_grants.pinned(self._grant_path) else 'no'}")
            for line in _sandbox_grants.describe():
                lines.append(f"  {line}")
        except Exception as exc:
            lines.append(f"  Saving              : N/A ({exc!r})")

        text = "\n".join(lines)

        dialog = QDialog(self)
        dialog.setWindowTitle("Debug Info")
        dialog.setMinimumSize(600, 460)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        layout = QVBoxLayout(dialog)

        intro = QLabel(
            "The information below describes your system environment. "
            "You can copy and paste it when reporting issues or bugs.",
            dialog
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        text_box = QTextEdit(dialog)
        text_box.setReadOnly(True)
        text_box.setPlainText(text)
        text_box.setFont(QFont("Consolas", 9))
        layout.addWidget(text_box)

        # ── File paths section ────────────────────────────────────────────
        paths_header = QLabel("File Paths", dialog)
        paths_header.setStyleSheet("font-weight: 600; margin-top: 6px;")
        layout.addWidget(paths_header)

        warning_label = QLabel(
            "⚠  Caution: modifying or deleting these files may cause data loss or "
            "reset your preferences.",
            dialog
        )
        warning_label.setWordWrap(True)
        # Use palette-aware colors so the warning is readable in both light and dark mode.
        _warn_is_dark = self._is_os_dark_mode() if self._appearance_theme_mode == "follow_os" \
            else (self._appearance_theme_mode == "dark")
        if _warn_is_dark:
            _warn_style = (
                "color: #f0b860; background: #3a3000; "
                "border: 1px solid #7a6000; border-radius: 4px; padding: 6px;"
            )
        else:
            _warn_style = (
                "color: #8B4513; background: #FFF8DC; "
                "border: 1px solid #DEB887; border-radius: 4px; padding: 6px;"
            )
        warning_label.setStyleSheet(_warn_style)
        layout.addWidget(warning_label)

        def _path_row(label_text: str, file_path: Path) -> QWidget:
            row_widget = QWidget(dialog)
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            lbl = QLabel(f"<b>{label_text}</b>", row_widget)
            lbl.setFixedWidth(130)
            path_edit = QLineEdit(str(file_path), row_widget)
            path_edit.setReadOnly(True)
            path_edit.setCursorPosition(0)
            copy_btn = QPushButton()
            copy_btn.setFixedWidth(28)
            copy_btn.setFixedHeight(24)
            copy_icon = QIcon.fromTheme("edit-copy")
            if copy_icon.isNull():
                copy_btn.setText("⧉")
            else:
                copy_btn.setIcon(copy_icon)
            copy_btn.setToolTip("Copy path")
            open_btn = QPushButton()
            open_btn.setFixedWidth(28)
            open_btn.setFixedHeight(24)
            open_icon = QIcon.fromTheme("document-open")
            if open_icon.isNull():
                open_btn.setText("▶")
            else:
                open_btn.setIcon(open_icon)
            open_btn.setToolTip("Open in default application")
            exists_lbl = QLabel(
                "exists" if file_path.exists() else "not yet created", row_widget
            )
            exists_lbl.setStyleSheet(
                "color: green;" if file_path.exists() else "color: gray;"
            )
            exists_lbl.setFixedWidth(110)
            path_str = str(file_path)
            copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(path_str))
            open_btn.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path_str))
            )
            row.addWidget(lbl)
            row.addWidget(path_edit)
            row.addWidget(copy_btn)
            row.addWidget(open_btn)
            row.addWidget(exists_lbl)
            return row_widget

        settings_row_widget = _path_row("Settings JSON:", self.settings.path)
        settings_row_layout = settings_row_widget.layout()
        reset_btn = QPushButton()
        reset_btn.setFixedWidth(28)
        reset_btn.setFixedHeight(24)
        reset_icon = QIcon.fromTheme("view-refresh")
        if reset_icon.isNull():
            reset_btn.setText("↺")
        else:
            reset_btn.setIcon(reset_icon)
        reset_btn.setToolTip("Reset configuration")

        def _confirm_reset():
            reply = QMessageBox.warning(
                dialog,
                "Reset Configuration",
                "This will permanently erase your current configuration and restore all "
                "settings to their factory defaults.\n\n"
                "All customizations — including appearance, preferences, and behavior "
                "options — will be lost and cannot be recovered.\n\n"
                "Use with caution. Restart Neight after resetting for changes to take effect.\n\n"
                "Are you sure you want to proceed?",
                QMessageBox.Yes | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if reply == QMessageBox.Yes:
                if not self.settings.save({}):
                    QMessageBox.critical(
                        dialog,
                        "Reset Failed",
                        "Could not reset the configuration file:\n\n"
                        f"{self.settings.last_save_error or 'Unknown error'}",
                    )
                    return
                log_path = self.settings.log_path
                if log_path.exists():
                    try:
                        log_path.write_text("", encoding="utf-8")
                    except Exception as exc:
                        QMessageBox.warning(
                            dialog,
                            "Log Clear Failed",
                            f"Configuration was reset, but the autosave log could not be cleared:\n\n{exc}",
                        )
                # Clear the in-memory cache so _save_preferences cannot
                # overwrite the empty file with stale current-session values.
                self._settings_cache = {}
                self._settings_reset_pending = True
                self.status.showMessage(
                    "Configuration reset to defaults. Restart Neight to apply.", 5000
                )

        reset_btn.clicked.connect(_confirm_reset)
        # Insert reset button between the open button and the status label
        settings_row_layout.insertWidget(settings_row_layout.count() - 1, reset_btn)
        layout.addWidget(settings_row_widget)
        layout.addWidget(_path_row("Autosave Log:", self.settings.log_path))

        # On-disk format of the open document, and what saving will change.
        fmt_lines = [f"Document format: {self._describe_source_format()}"]
        _conversions = self._pending_conversions()
        if _conversions:
            fmt_lines.append("Saving will convert: " + "; ".join(_conversions))
        fmt_lbl = QLabel("\n".join(fmt_lines), dialog)
        fmt_lbl.setWordWrap(True)
        if _conversions:
            fmt_lbl.setStyleSheet("color: #b06000; margin-top: 4px;")
        layout.addWidget(fmt_lbl)

        # Settings-store health: a failed write or a permanent relocation to the
        # fallback directory used to be entirely silent, so a preference could
        # appear applied while never reaching disk.
        _store_notes = []
        if self.settings.relocated_reason:
            _store_notes.append(self.settings.relocated_reason)
        if getattr(self, "_last_settings_save_error", ""):
            _store_notes.append(f"Last settings write failed: {self._last_settings_save_error}")
        if _store_notes:
            warn_lbl = QLabel("\n".join(_store_notes), dialog)
            warn_lbl.setWordWrap(True)
            warn_lbl.setStyleSheet("color: #d93025; margin-top: 4px;")
            layout.addWidget(warn_lbl)

        # ── File associations ─────────────────────────────────────────────
        if sys.platform in ("win32", "darwin"):
            assoc_header = QLabel("File Associations", dialog)
            assoc_header.setStyleSheet("font-weight: 600; margin-top: 10px;")
            layout.addWidget(assoc_header)

        if sys.platform == "win32":
            # Neight used to offer checkboxes here that wrote HKCU directly.  They
            # are gone: the mechanism cannot work for a Store install, and it left
            # dangling entries behind when it failed.  Clear those up quietly —
            # they are Neight's own mess, and each one is a dead entry in the
            # user's Open With menu.  A registry we cannot write is not a reason
            # to fail opening Debug Info.
            try:
                _win_repair_orphaned_associations()
            except Exception:
                pass

            if _win_is_packaged():
                assoc_text = (
                    "This copy is installed from the <b>Microsoft Store</b>, so "
                    "<b>.txt</b>, <b>.md</b> and <b>.markdown</b> are registered by the "
                    "app package itself. Neight appears under right-click → "
                    "<b>Open With</b> for those file types."
                )
            else:
                assoc_text = (
                    "This copy is a <b>direct download</b>, which is not registered with "
                    "the Windows shell, so Neight will not appear under right-click → "
                    "<b>Open With</b>. The <b>Microsoft Store</b> version registers "
                    "<b>.txt</b>, <b>.md</b> and <b>.markdown</b> automatically."
                )

            assoc_lbl = QLabel(assoc_text, dialog)
            assoc_lbl.setWordWrap(True)
            layout.addWidget(assoc_lbl)

            # Windows deliberately prevents an application from making itself the
            # default handler — the UserChoice value is hash-protected, precisely
            # so software cannot take file types over silently.  Appearing in the
            # Open With list is the most any app may do; the promotion is the
            # user's, so point them at the one place it can be made.
            default_note = QLabel(
                "Windows only lets <i>you</i> choose the default app, never the app "
                "itself. To open these files in Neight by default, set it in "
                "Windows Settings.",
                dialog,
            )
            default_note.setWordWrap(True)
            default_note.setStyleSheet("color: palette(mid); margin-top: 2px;")
            layout.addWidget(default_note)

            default_btn = QPushButton("Open Windows Default Apps settings…", dialog)
            default_btn.clicked.connect(lambda: _win_open_default_apps_settings())
            layout.addWidget(default_btn)

            help_lbl = QLabel(
                '<a href="https://support.microsoft.com/windows/'
                'change-default-programs-in-windows-'
                'e5d82cad-17d1-c53b-3505-f10a32e1894d">'
                "How to change default apps in Windows</a>",
                dialog,
            )
            help_lbl.setWordWrap(True)
            help_lbl.setOpenExternalLinks(True)
            help_lbl.setStyleSheet("margin-top: 2px;")
            layout.addWidget(help_lbl)

        elif sys.platform == "darwin":
            bundle_id = _macos_bundle_identifier()
            if not bundle_id:
                mac_note = QLabel(
                    "Setting the default application requires the built "
                    "<b>Neight.app</b>. Launch Services identifies handlers by "
                    "bundle identifier, which a source checkout does not have.",
                    dialog,
                )
                mac_note.setWordWrap(True)
                mac_note.setStyleSheet("color: palette(mid);")
                layout.addWidget(mac_note)
            else:
                is_default = _macos_markdown_is_default()
                md_status = QLabel(dialog)
                md_status.setWordWrap(True)

                def _refresh_md_status() -> None:
                    if _macos_markdown_is_default():
                        md_status.setText("Neight <b>is</b> the default app for .md files.")
                        md_btn.setEnabled(False)
                    else:
                        current = _macos_default_handler(_MACOS_MARKDOWN_UTI) or "none"
                        md_status.setText(
                            f"Default app for .md files: <b>{html.escape(current)}</b>"
                        )
                        md_btn.setEnabled(not _macos_is_sandboxed())

                sandbox_note = None
                md_btn = QPushButton("Open .md files with Neight", dialog)
                md_btn.setToolTip(
                    "Makes Neight the default application for Markdown files "
                    "(net.daringfireball.markdown) via Launch Services."
                )
                if _macos_is_sandboxed():
                    # The Mac App Store build cannot write the Launch Services
                    # handler database.  Offering a button that always fails is
                    # worse than saying so and naming the one route that works,
                    # which is the same honesty the Windows side already shows.
                    md_btn.setEnabled(False)
                    md_btn.setToolTip(
                        "The App Store version of Neight is sandboxed and cannot "
                        "change this setting."
                    )
                    sandbox_note = QLabel(
                        "To make Neight the default: select a <b>.md</b> file in "
                        "Finder, press <b>\u2318I</b>, choose Neight under "
                        "<b>Open with</b>, then click <b>Change All\u2026</b>",
                        dialog,
                    )
                    sandbox_note.setWordWrap(True)
                    sandbox_note.setStyleSheet("color: palette(mid);")

                def _on_set_md_default() -> None:
                    if _macos_set_default_handler(_MACOS_MARKDOWN_UTI, bundle_id):
                        self.status.showMessage(
                            "Neight is now the default app for .md files", 4000
                        )
                    else:
                        QMessageBox.warning(
                            dialog,
                            "Could Not Set Default",
                            "macOS refused the change.\n\n"
                            "This usually means Neight.app is not registered with "
                            "Launch Services yet — move it to /Applications and "
                            "launch it once from there, then try again.",
                        )
                    _refresh_md_status()

                md_btn.clicked.connect(_on_set_md_default)
                layout.addWidget(md_status)
                layout.addWidget(md_btn)
                if sandbox_note is not None:
                    layout.addWidget(sandbox_note)
                _refresh_md_status()
                del is_default

        btn_box = QDialogButtonBox(QDialogButtonBox.Close, dialog)
        btn_box.rejected.connect(dialog.reject)
        layout.addWidget(btn_box)

        dialog.exec()

    def _on_reopen_last_toggled(self, checked: bool) -> None:
        """Persist the 'Continue where you left off' preference immediately."""
        self._restore_last_session = checked
        self._save_preferences()

    def _show_keyboards_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Language Switch")
        dialog.setMinimumWidth(520)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        outer = QVBoxLayout(dialog)
        outer.setSpacing(10)
        outer.setContentsMargins(16, 16, 16, 16)

        def _hint(text: str) -> QLabel:
            lbl = QLabel(text, dialog)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: gray; margin-left: 20px; margin-bottom: 2px;")
            return lbl

        def _separator() -> QWidget:
            line = QWidget(dialog)
            line.setFixedHeight(1)
            line.setStyleSheet("background: #aaaaaa;")
            return line

        _ctrl_name = "\u2303 Control" if sys.platform == "darwin" else "Ctrl"
        # ── Intro ──────────────────────────────────────────────────────────
        intro = QLabel(
            "<b>Switch between two keyboard languages instantly</b><br><br>"
            "If you write in more than one language \u2014 for example, mixing Tamil and English \u2014 "
            f"you can press the <b>{_ctrl_name} key twice in quick succession</b> to toggle your keyboard "
            "layout without leaving the editor. No need to open System Settings or click the menu bar.",
            dialog
        )
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        outer.addWidget(intro)
        outer.addWidget(_separator())

        installed_imes = getattr(self, '_installed_imes', [])
        ime_count = len(installed_imes)

        try:
            saved = self.settings.load()
        except Exception:
            saved = {}
        saved_qs = bool(saved.get("quick_switch_enabled", True))
        saved_force = bool(saved.get("force_anjal_english", True))

        # ── Master toggle ─────────────────────────────────────────────────
        quick_switch_cb = QCheckBox("Enable double-Ctrl language switch", dialog)
        quick_switch_cb.setChecked(saved_qs)
        outer.addWidget(quick_switch_cb)
        qs_hint_lbl = _hint(f"Tap {_ctrl_name} twice quickly to cycle between two keyboard layouts.")
        outer.addWidget(qs_hint_lbl)

        if ime_count < 2:
            quick_switch_cb.setChecked(False)
            quick_switch_cb.setEnabled(False)
            unavail_label = QLabel(
                "\u26a0  Only one keyboard layout is installed on this system. "
                "Add a second layout in System Settings \u2192 Keyboard to enable this feature.",
                dialog
            )
            unavail_label.setWordWrap(True)
            unavail_label.setStyleSheet("color: #b05010; margin-left: 20px;")
            outer.addWidget(unavail_label)

        # ── >2 IMEs warning ───────────────────────────────────────────────
        info_label = QLabel(dialog)
        info_label.setWordWrap(True)
        if ime_count > 2 and len(installed_imes) >= 2:
            first_name = installed_imes[0][1]
            second_name = installed_imes[1][1]
            if TAMIL_CHOICE and ENGLISH_CHOICE:
                pair_desc = f"\u201c{TAMIL_CHOICE_NAME}\u201d and \u201c{ENGLISH_CHOICE_NAME}\u201d"
                force_hint = f"To always switch between the detected Tamil and English keyboards ({pair_desc}) instead, enable the option below."
            else:
                force_hint = "No Tamil/English keyboard pair could be auto-detected on this system."
            info_label.setText(
                f"\u26a0\u202f You have more than two keyboard layouts installed. "
                f"The quick switch will toggle between the first two in your system list \u2014 "
                f"currently \u201c{first_name}\u201d and \u201c{second_name}\u201d. "
                f"{force_hint}"
            )
            info_label.setStyleSheet(
                "color: #8B6914; background: #FFF8DC; "
                "border: 1px solid #DEB887; border-radius: 4px; "
                "padding: 6px; margin-left: 20px;"
            )
        outer.addWidget(info_label)

        # ── Force Tamil/English pair ───────────────────────────────────────
        if TAMIL_CHOICE and ENGLISH_CHOICE:
            force_label = (
                f"Always switch between {TAMIL_CHOICE_NAME} and {ENGLISH_CHOICE_NAME} "
                f"(auto-detected Tamil \u2194 English pair)"
            )
            force_cb_enabled = True
        else:
            missing = "Tamil" if not TAMIL_CHOICE else "English"
            force_label = (
                f"Always switch between auto-detected Tamil and English keyboards "
                f"(no {missing} keyboard detected \u2014 option unavailable)"
            )
            force_cb_enabled = False

        force_cb = QCheckBox(force_label, dialog)
        force_cb.setChecked(saved_force and force_cb_enabled)
        if not force_cb_enabled:
            force_cb.setEnabled(False)
        outer.addWidget(force_cb)
        force_hint_lbl = _hint(
            "Useful when you have other layouts installed alongside Tamil and English. "
            "This keeps the switch always between Tamil and English, ignoring everything else."
        )
        outer.addWidget(force_hint_lbl)

        # ── Dynamic visibility ────────────────────────────────────────────
        def _refresh_visibility():
            enabled = quick_switch_cb.isEnabled() and quick_switch_cb.isChecked()
            info_label.setVisible(enabled and ime_count > 2)
            force_cb.setVisible(enabled)
            force_hint_lbl.setVisible(enabled)
            force_cb.setEnabled(enabled and force_cb_enabled)

        quick_switch_cb.toggled.connect(lambda _checked: _refresh_visibility())
        _refresh_visibility()

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dialog)
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        outer.addWidget(btn_box)

        if dialog.exec():
            new_qs = bool(quick_switch_cb.isChecked() and quick_switch_cb.isEnabled())
            new_force = bool(force_cb.isChecked())

            self._quick_switch_enabled = new_qs
            self._force_anjal_english = new_force

            if not new_qs:
                self._ctrl_press_time = 0
                try:
                    self._ctrl_press_timer.stop()
                except Exception:
                    pass

            # Both keys are already serialised by _save_preferences, so go through
            # it rather than doing a bespoke whole-dictionary write: that bypassed
            # the cross-window lock and merge, and left _settings_cache stale.
            self._save_preferences()

    def _show_reading_time_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Reading Time")
        dialog.setMinimumWidth(560)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        outer = QVBoxLayout(dialog)
        outer.setSpacing(10)

        enabled_cb = QCheckBox("Enable reading time estimate in the status bar", dialog)
        enabled_cb.setChecked(bool(getattr(self, "_reading_time_enabled", False)))
        outer.addWidget(enabled_cb)

        tamil_row = QHBoxLayout()
        tamil_label = QLabel("Tamil Reading Speed:", dialog)
        tamil_combo = QComboBox(dialog)
        for value in range(50, 401, 50):
            tamil_combo.addItem(f"{value} words per minute", value)
        tamil_value = self._normalize_reading_speed(getattr(self, "_tamil_reading_wpm", 150), 150)
        tamil_combo.setCurrentText(f"{tamil_value} words per minute")
        tamil_row.addWidget(tamil_label)
        tamil_row.addWidget(tamil_combo)
        outer.addLayout(tamil_row)

        english_row = QHBoxLayout()
        english_label = QLabel("English Reading Speed:", dialog)
        english_combo = QComboBox(dialog)
        for value in range(50, 401, 50):
            english_combo.addItem(f"{value} words per minute", value)
        english_value = self._normalize_reading_speed(getattr(self, "_english_reading_wpm", 250), 250)
        english_combo.setCurrentText(f"{english_value} words per minute")
        english_row.addWidget(english_label)
        english_row.addWidget(english_combo)
        outer.addLayout(english_row)

        explanation = QLabel(
            "How this is calculated: Each word is classified as Tamil, English, or Other. "
            "We then compute weighted reading time using T = (W_t / R_t) + (W_e / R_e) + (W_o / R_o), "
            "where W = word counts and R = reading speeds in words per minute. "
            "For Other words, R_o is fixed at 180 wpm. This handles mixed Tamil-English text naturally.",
            dialog,
        )
        explanation.setWordWrap(True)
        explanation.setStyleSheet("color: gray;")
        outer.addWidget(explanation)

        def _refresh_enabled_state():
            enabled = enabled_cb.isChecked()
            tamil_label.setVisible(enabled)
            tamil_combo.setVisible(enabled)
            english_label.setVisible(enabled)
            english_combo.setVisible(enabled)
            tamil_label.setEnabled(enabled)
            tamil_combo.setEnabled(enabled)
            english_label.setEnabled(enabled)
            english_combo.setEnabled(enabled)

        enabled_cb.toggled.connect(lambda _checked: _refresh_enabled_state())
        _refresh_enabled_state()

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dialog)
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        outer.addWidget(btn_box)

        if dialog.exec():
            self._reading_time_enabled = bool(enabled_cb.isChecked())
            self._tamil_reading_wpm = self._normalize_reading_speed(tamil_combo.currentData(), 150)
            self._english_reading_wpm = self._normalize_reading_speed(english_combo.currentData(), 250)
            self._save_preferences()
            self._update_status_bar()

    def _show_appearance_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Appearance")
        dialog.setMinimumWidth(520)
        dialog.setStyleSheet(self._make_dialog_stylesheet())

        outer = QVBoxLayout(dialog)
        outer.setSpacing(8)
        outer.setContentsMargins(16, 16, 16, 16)

        def _separator() -> QWidget:
            line = QWidget(dialog)
            line.setFixedHeight(1)
            line.setStyleSheet("background: #aaaaaa;")
            return line

        def _info_btn(hint_text: str) -> QPushButton:
            btn = QPushButton("\u24d8", dialog)
            btn.setFixedSize(22, 22)
            btn.setFlat(True)
            btn.setStyleSheet("color: #0078d4; font-size: 14px; padding: 0; border: none;")
            btn.setToolTip(hint_text)
            btn.clicked.connect(lambda: QToolTip.showText(
                btn.mapToGlobal(QPoint(0, btn.height())), hint_text, btn
            ))
            return btn

        # ── THEME ─────────────────────────────────────────────────────────
        theme_header_row = QHBoxLayout()
        theme_hdr = QLabel("Theme", dialog)
        theme_hdr.setStyleSheet("font-weight: 600; margin-top: 4px;")
        theme_header_row.addWidget(theme_hdr)
        theme_header_row.addStretch(1)
        reset_theme_btn = QPushButton("Reset to defaults", dialog)
        reset_theme_btn.setFixedWidth(130)
        theme_header_row.addWidget(reset_theme_btn)
        outer.addLayout(theme_header_row)

        _mode_hint = (
            "Follow OS adapts automatically to your system Light or Dark mode.\n"
            "Force modes lock the editor regardless of system settings.\n"
            "Custom Colors lets you pick exact background and text colors."
        )
        mode_row = QHBoxLayout()
        mode_label = QLabel("Color mode:", dialog)
        mode_combo = QComboBox(dialog)
        mode_combo.addItem("Follow OS", "follow_os")
        mode_combo.addItem("Force Dark", "dark")
        mode_combo.addItem("Force Light", "light")
        mode_combo.addItem("Custom Colors", "custom")
        current_mode = self._normalize_theme_mode(getattr(self, "_appearance_theme_mode", "follow_os"))
        mode_index = mode_combo.findData(current_mode)
        mode_combo.setCurrentIndex(mode_index if mode_index >= 0 else 0)
        mode_combo.setToolTip(_mode_hint)
        mode_row.addWidget(mode_label)
        mode_row.addWidget(mode_combo)
        mode_row.addWidget(_info_btn(_mode_hint))
        outer.addLayout(mode_row)

        chosen_bg = self._normalize_hex_color(getattr(self, "_appearance_custom_bg", "#202124"), "#202124")
        chosen_fg = self._normalize_hex_color(getattr(self, "_appearance_custom_fg", "#f1f3f4"), "#f1f3f4")

        def _refresh_color_preview(preview: QLabel, hex_color: str):
            text_color = "#000000" if QColor(hex_color).lightness() > 140 else "#ffffff"
            preview.setText(hex_color.upper())
            preview.setStyleSheet(
                f"background: {hex_color}; color: {text_color}; border: 1px solid #888; padding: 2px;"
            )

        def _pick_color(current_hex: str) -> Optional[str]:
            selected = QColorDialog.getColor(QColor(current_hex), dialog, "Choose Color")
            if not selected.isValid():
                return None
            return selected.name(QColor.HexRgb)

        _bg_hint = "The writing area color behind your text. Only applies in Custom Colors mode."
        _fg_hint = "The color of the text you type. Only applies in Custom Colors mode."
        custom_grid = QGridLayout()
        bg_label = QLabel("Background color:", dialog)
        fg_label = QLabel("Text color:", dialog)
        bg_button = QPushButton("Choose\u2026", dialog)
        fg_button = QPushButton("Choose\u2026", dialog)
        bg_preview = QLabel(dialog)
        fg_preview = QLabel(dialog)
        bg_info = _info_btn(_bg_hint)
        fg_info = _info_btn(_fg_hint)
        bg_button.setToolTip(_bg_hint)
        fg_button.setToolTip(_fg_hint)
        for preview in (bg_preview, fg_preview):
            preview.setFixedWidth(78)
            preview.setAlignment(Qt.AlignCenter)

        def _pick_background():
            nonlocal chosen_bg
            selected = _pick_color(chosen_bg)
            if selected:
                chosen_bg = selected
                _refresh_color_preview(bg_preview, chosen_bg)

        def _pick_foreground():
            nonlocal chosen_fg
            selected = _pick_color(chosen_fg)
            if selected:
                chosen_fg = selected
                _refresh_color_preview(fg_preview, chosen_fg)

        bg_button.clicked.connect(_pick_background)
        fg_button.clicked.connect(_pick_foreground)
        _refresh_color_preview(bg_preview, chosen_bg)
        _refresh_color_preview(fg_preview, chosen_fg)

        custom_grid.addWidget(bg_label, 0, 0)
        custom_grid.addWidget(bg_button, 0, 1)
        custom_grid.addWidget(bg_preview, 0, 2)
        custom_grid.addWidget(bg_info, 0, 3)
        custom_grid.addWidget(fg_label, 1, 0)
        custom_grid.addWidget(fg_button, 1, 1)
        custom_grid.addWidget(fg_preview, 1, 2)
        custom_grid.addWidget(fg_info, 1, 3)
        outer.addLayout(custom_grid)

        outer.addWidget(_separator())

        # ── WORD INDEX OVERLAY ────────────────────────────────────────────
        overlay_header_row = QHBoxLayout()
        overlay_hdr = QLabel("Word Index Overlay", dialog)
        overlay_hdr.setStyleSheet("font-weight: 600; margin-top: 4px;")
        overlay_header_row.addWidget(overlay_hdr)
        overlay_header_row.addStretch(1)
        reset_overlay_btn = QPushButton("Reset to defaults", dialog)
        reset_overlay_btn.setFixedWidth(130)
        overlay_header_row.addWidget(reset_overlay_btn)
        outer.addLayout(overlay_header_row)

        _density_hint = (
            "When many words are on screen at once, numbers scale down slightly to avoid crowding.\n"
            "Turn off to keep numbers at a fixed size at all times."
        )
        density_row = QHBoxLayout()
        overlay_density_cb = QCheckBox("Shrink numbers when many words are visible", dialog)
        overlay_density_cb.setChecked(bool(getattr(self, "_word_index_adaptive_density", True)))
        overlay_density_cb.setToolTip(_density_hint)
        density_row.addWidget(overlay_density_cb)
        density_row.addWidget(_info_btn(_density_hint))
        density_row.addStretch(1)
        outer.addLayout(density_row)

        _color_hint = "Color of the word number labels. Pick one that stands out against your current theme."
        overlay_color_row = QHBoxLayout()
        overlay_color_label = QLabel("Number color:", dialog)
        overlay_color_combo = QComboBox(dialog)
        for value in ("white", "grey", "black", "yellow", "green", "blue"):
            overlay_color_combo.addItem(value.capitalize(), value)
        current_overlay_color = self._normalize_word_index_color(getattr(self, "_word_index_color", "white"))
        color_index = overlay_color_combo.findData(current_overlay_color)
        overlay_color_combo.setCurrentIndex(color_index if color_index >= 0 else 0)
        overlay_color_combo.setToolTip(_color_hint)
        overlay_color_row.addWidget(overlay_color_label)
        overlay_color_row.addWidget(overlay_color_combo)
        overlay_color_row.addWidget(_info_btn(_color_hint))
        outer.addLayout(overlay_color_row)

        _align_hint = "Where each number appears relative to its word."
        overlay_align_row = QHBoxLayout()
        overlay_align_label = QLabel("Number position:", dialog)
        overlay_align_combo = QComboBox(dialog)
        overlay_align_combo.addItem("Left of word", "left")
        overlay_align_combo.addItem("Centered above word", "center")
        overlay_align_combo.addItem("Right of word", "right")
        current_alignment = self._normalize_word_index_alignment(
            getattr(self, "_word_index_alignment", "right")
        )
        align_index = overlay_align_combo.findData(current_alignment)
        overlay_align_combo.setCurrentIndex(align_index if align_index >= 0 else 1)
        overlay_align_combo.setToolTip(_align_hint)
        overlay_align_row.addWidget(overlay_align_label)
        overlay_align_row.addWidget(overlay_align_combo)
        overlay_align_row.addWidget(_info_btn(_align_hint))
        outer.addLayout(overlay_align_row)

        _top_margin_hint = "Leaves this many pixels at the top of the editor uncovered, so the first line stays clean."
        overlay_top_margin_row = QHBoxLayout()
        overlay_top_margin_label = QLabel("Clear space at top (px):", dialog)
        overlay_top_margin_spin = QSpinBox(dialog)
        overlay_top_margin_spin.setRange(0, 60)
        overlay_top_margin_spin.setValue(max(0, min(60, int(getattr(self, "_word_index_top_margin", 20)))))
        overlay_top_margin_spin.setToolTip(_top_margin_hint)
        overlay_top_margin_row.addWidget(overlay_top_margin_label)
        overlay_top_margin_row.addWidget(overlay_top_margin_spin)
        overlay_top_margin_row.addWidget(_info_btn(_top_margin_hint))
        outer.addLayout(overlay_top_margin_row)

        opacity_section_lbl = QLabel("Opacity fine-tuning  (0 = invisible  \u00b7  255 = fully solid)", dialog)
        opacity_section_lbl.setStyleSheet("font-weight: 500; margin-top: 6px;")
        outer.addWidget(opacity_section_lbl)

        def _make_spin(value: int) -> QSpinBox:
            spin = QSpinBox(dialog)
            spin.setRange(0, 255)
            spin.setValue(value)
            return spin

        overlay_grid = QGridLayout()
        _bd_dark_hint = "A faint semi-transparent wash over the writing area that makes numbers easier to read (dark theme)."
        backdrop_dark_spin = _make_spin(self._normalize_opacity(getattr(self, "_word_index_backdrop_opacity_dark", 72), 72))
        backdrop_dark_spin.setToolTip(_bd_dark_hint)
        overlay_grid.addWidget(QLabel("Backdrop \u2014 dark background:", dialog), 0, 0)
        overlay_grid.addWidget(backdrop_dark_spin, 0, 1)
        overlay_grid.addWidget(_info_btn(_bd_dark_hint), 0, 2)
        _bd_light_hint = "Same backdrop wash, for light theme."
        backdrop_light_spin = _make_spin(self._normalize_opacity(getattr(self, "_word_index_backdrop_opacity_light", 64), 64))
        backdrop_light_spin.setToolTip(_bd_light_hint)
        overlay_grid.addWidget(QLabel("Backdrop \u2014 light background:", dialog), 1, 0)
        overlay_grid.addWidget(backdrop_light_spin, 1, 1)
        overlay_grid.addWidget(_info_btn(_bd_light_hint), 1, 2)
        _text_hint = "How opaque the word numbers themselves are."
        text_spin = _make_spin(self._normalize_opacity(getattr(self, "_word_index_text_opacity", 255), 255))
        text_spin.setToolTip(_text_hint)
        overlay_grid.addWidget(QLabel("Number text:", dialog), 2, 0)
        overlay_grid.addWidget(text_spin, 2, 1)
        overlay_grid.addWidget(_info_btn(_text_hint), 2, 2)
        _halo_dark_hint = "A soft contrasting aura around each number so it stays legible against any text beneath it (dark theme)."
        halo_dark_spin = _make_spin(self._normalize_opacity(getattr(self, "_word_index_halo_opacity_dark", 220), 220))
        halo_dark_spin.setToolTip(_halo_dark_hint)
        overlay_grid.addWidget(QLabel("Glow \u2014 dark background:", dialog), 3, 0)
        overlay_grid.addWidget(halo_dark_spin, 3, 1)
        overlay_grid.addWidget(_info_btn(_halo_dark_hint), 3, 2)
        _halo_light_hint = "Same glow, for light theme."
        halo_light_spin = _make_spin(self._normalize_opacity(getattr(self, "_word_index_halo_opacity_light", 230), 230))
        halo_light_spin.setToolTip(_halo_light_hint)
        overlay_grid.addWidget(QLabel("Glow \u2014 light background:", dialog), 4, 0)
        overlay_grid.addWidget(halo_light_spin, 4, 1)
        overlay_grid.addWidget(_info_btn(_halo_light_hint), 4, 2)
        outer.addLayout(overlay_grid)

        def _apply_overlay_preset_for_selected_color():
            preset = self._word_index_visual_preset_for_color(overlay_color_combo.currentData())
            backdrop_dark_spin.setValue(preset["backdrop_dark"])
            backdrop_light_spin.setValue(preset["backdrop_light"])
            text_spin.setValue(preset["text"])
            halo_dark_spin.setValue(preset["halo_dark"])
            halo_light_spin.setValue(preset["halo_light"])

        def _refresh_custom_controls():
            is_custom = mode_combo.currentData() == "custom"
            for widget in (bg_label, fg_label, bg_button, fg_button, bg_preview, fg_preview,
                           bg_info, fg_info):
                widget.setVisible(is_custom)

        def _reset_theme_section():
            nonlocal chosen_bg, chosen_fg
            default_mode = "follow_os"
            mode_idx = mode_combo.findData(default_mode)
            if mode_idx >= 0:
                mode_combo.setCurrentIndex(mode_idx)
            chosen_bg = "#202124"
            chosen_fg = "#f1f3f4"
            _refresh_color_preview(bg_preview, chosen_bg)
            _refresh_color_preview(fg_preview, chosen_fg)
            _refresh_custom_controls()

        def _reset_overlay_section():
            overlay_density_cb.setChecked(True)
            overlay_top_margin_spin.setValue(20)
            default_color = "white"
            color_idx = overlay_color_combo.findData(default_color)
            if color_idx >= 0:
                overlay_color_combo.setCurrentIndex(color_idx)
            default_align = "right"
            align_idx = overlay_align_combo.findData(default_align)
            if align_idx >= 0:
                overlay_align_combo.setCurrentIndex(align_idx)
            _apply_overlay_preset_for_selected_color()

        reset_theme_btn.clicked.connect(_reset_theme_section)
        reset_overlay_btn.clicked.connect(_reset_overlay_section)
        overlay_color_combo.currentIndexChanged.connect(lambda _idx: _apply_overlay_preset_for_selected_color())

        mode_combo.currentIndexChanged.connect(lambda _idx: _refresh_custom_controls())
        _refresh_custom_controls()

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dialog)
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        outer.addWidget(btn_box)

        if dialog.exec():
            self._appearance_theme_mode = self._normalize_theme_mode(mode_combo.currentData())
            self._appearance_custom_bg = self._normalize_hex_color(chosen_bg, "#202124")
            self._appearance_custom_fg = self._normalize_hex_color(chosen_fg, "#f1f3f4")

            self._word_index_adaptive_density = bool(overlay_density_cb.isChecked())
            self._word_index_color = self._normalize_word_index_color(overlay_color_combo.currentData())
            self._word_index_alignment = self._normalize_word_index_alignment(overlay_align_combo.currentData())
            self._word_index_top_margin = max(0, min(60, int(overlay_top_margin_spin.value())))
            self._word_index_backdrop_opacity_dark = self._normalize_opacity(backdrop_dark_spin.value(), 72)
            self._word_index_backdrop_opacity_light = self._normalize_opacity(backdrop_light_spin.value(), 64)
            self._word_index_text_opacity = self._normalize_opacity(text_spin.value(), 255)
            self._word_index_halo_opacity_dark = self._normalize_opacity(halo_dark_spin.value(), 220)
            self._word_index_halo_opacity_light = self._normalize_opacity(halo_light_spin.value(), 230)

            _editor_font = self.editor.font()
            self._apply_theme_preferences()
            # Re-assert editor font: app.setPalette() can trigger a style repolish
            # on some platforms (e.g. Windows) that resets widget fonts.  Restoring
            # the saved font ensures _save_preferences() captures the correct value.
            self.editor.setFont(_editor_font)
            self._apply_word_index_preferences()
            self._save_preferences()

    def _make_dialog_stylesheet(self) -> str:
        """Return a comprehensive CSS stylesheet to apply to every custom QDialog.

        On macOS the native QMacStyle uses AppKit to draw widgets and mostly ignores
        QPalette.  Setting an explicit stylesheet forces Qt to use its own cross-
        platform renderer for every widget inside the dialog, giving us full control
        over colors in both dark and light modes.

        Widget-level stylesheets set directly on individual widgets (e.g. the ⓘ info
        button, separator lines, or special warning labels) take precedence over this
        dialog-level stylesheet for those specific widgets, so they are unaffected.
        """
        # Determine current visual mode from the app palette.
        # By the time any dialog is opened, _apply_theme_preferences() has already
        # set the palette correctly, so the Window color is a reliable proxy.
        app = QApplication.instance()
        # On macOS, AppKit draws the dialog WINDOW BACKGROUND based on the OS
        # dark/light setting and completely ignores the Qt stylesheet rule
        # `QDialog { background-color: ... }`.  If we derive dark/light from our
        # forced/custom app palette instead of the OS setting, we end up with
        # e.g. white label text on a white AppKit window (user has "Force Dark"
        # on a light-mode Mac) — invisible text.  Using the actual OS dark/light
        # state ensures label and control text colors contrast against whatever
        # AppKit draws for the window background.
        # On Windows, Qt owns the window background, so CSS and app palette both
        # work and we correctly honour the forced preference.
        if sys.platform == "darwin":
            dark = self._is_os_dark_mode()
        else:
            dark = app is not None and app.palette().window().color().lightness() < 128

        if dark:
            bg       = "#1e1f22"
            bg_input = "#2b2d30"
            bg_alt   = "#26282b"
            bg_btn   = "#2d2f33"
            bg_hov   = "#3a3d42"
            border   = "#555759"
            text     = "#f1f3f4"
            sel_bg   = "#3574f0"
            sel_fg   = "#ffffff"
            scroll_h = "#5a5d62"
        else:
            bg       = "#f5f5f5"
            bg_input = "#ffffff"
            bg_alt   = "#ebebeb"
            bg_btn   = "#e0e0e0"
            bg_hov   = "#d0d0d0"
            border   = "#c0c0c0"
            text     = "#1f1f1f"
            sel_bg   = "#0078d4"
            sel_fg   = "#ffffff"
            scroll_h = "#a0a0a0"

        return (
            # ── Dialog & container backgrounds ───────────────────────────────
            # QWidget rule comes FIRST. QDialog rule comes AFTER so it wins
            # (equal-specificity type selectors: last rule in the string wins).
            # On Windows, Qt owns the window background and respects this ordering.
            # On macOS, AppKit draws the dialog background and ignores QDialog's
            # background-color entirely — so this ordering has no macOS side-effect.
            # Container QWidgets (HBoxLayout/VBoxLayout holders) are transparent
            # so the dialog background shows through.
            f"QWidget {{ background-color: transparent; color: {text}; }}"
            f"QDialog {{ background-color: {bg}; color: {text}; }}"
            # ── Labels ───────────────────────────────────────────────────────
            f"QLabel {{ color: {text}; background-color: transparent; }}"
            # ── Buttons ──────────────────────────────────────────────────────
            f"QPushButton {{"
            f"  background-color: {bg_btn}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 4px;"
            f"  padding: 4px 12px; min-height: 20px;"
            f"}}"
            f"QPushButton:hover {{ background-color: {bg_hov}; }}"
            f"QPushButton:pressed {{ background-color: {border}; }}"
            # Flat buttons (ⓘ info buttons) keep their own widget stylesheet.
            f"QPushButton:flat {{ background-color: transparent; border: none; }}"
            f"QPushButton:flat:hover {{ background-color: {bg_hov}; }}"
            # ── Text inputs ───────────────────────────────────────────────────
            f"QLineEdit {{"
            f"  background-color: {bg_input}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 3px; padding: 2px 4px;"
            f"}}"
            f"QLineEdit:read-only {{ background-color: {bg_alt}; }}"
            f"QTextEdit, QPlainTextEdit {{"
            f"  background-color: {bg_input}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 3px;"
            f"}}"
            # ── SpinBox ───────────────────────────────────────────────────────
            f"QSpinBox {{"
            f"  background-color: {bg_input}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 3px; padding: 1px 20px 1px 3px;"
            f"}}"
            f"QSpinBox::up-button {{"
            f"  subcontrol-origin: border; subcontrol-position: top right;"
            f"  width: 18px; background-color: {bg_btn};"
            f"  border-left: 1px solid {border}; border-bottom: 1px solid {border};"
            f"  border-top-right-radius: 3px;"
            f"}}"
            f"QSpinBox::down-button {{"
            f"  subcontrol-origin: border; subcontrol-position: bottom right;"
            f"  width: 18px; background-color: {bg_btn};"
            f"  border-left: 1px solid {border}; border-bottom-right-radius: 3px;"
            f"}}"
            f"QSpinBox::up-arrow {{"
            f"  width: 0; height: 0;"
            f"  border-left: 4px solid transparent; border-right: 4px solid transparent;"
            f"  border-bottom: 5px solid {text};"
            f"}}"
            f"QSpinBox::down-arrow {{"
            f"  width: 0; height: 0;"
            f"  border-left: 4px solid transparent; border-right: 4px solid transparent;"
            f"  border-top: 5px solid {text};"
            f"}}"
            # ── ComboBox ──────────────────────────────────────────────────────
            f"QComboBox {{"
            f"  background-color: {bg_btn}; color: {text};"
            f"  border: 1px solid {border}; border-radius: 3px; padding: 1px 20px 1px 6px;"
            f"}}"
            f"QComboBox::drop-down {{"
            f"  subcontrol-origin: padding; subcontrol-position: top right;"
            f"  width: 18px; border-left: 1px solid {border};"
            f"}}"
            f"QComboBox::down-arrow {{"
            f"  width: 0; height: 0;"
            f"  border-left: 4px solid transparent; border-right: 4px solid transparent;"
            f"  border-top: 5px solid {text};"
            f"}}"
            f"QComboBox QAbstractItemView {{"
            f"  background-color: {bg}; color: {text};"
            f"  selection-background-color: {sel_bg}; selection-color: {sel_fg};"
            f"  border: 1px solid {border};"
            f"}}"
            # ── CheckBox ──────────────────────────────────────────────────────
            # Only style text; let Qt's built-in renderer draw the indicator using
            # the app palette (Button / ButtonText roles) so the checkmark shows.
            f"QCheckBox {{ color: {text}; background-color: transparent; }}"
            # ── RadioButton ───────────────────────────────────────────────────
            f"QRadioButton {{ color: {text}; background-color: transparent; }}"
            # ── GroupBox ─────────────────────────────────────────────────────
            f"QGroupBox {{"
            f"  color: {text}; border: 1px solid {border}; border-radius: 4px;"
            f"  margin-top: 8px; padding-top: 8px;"
            f"}}"
            f"QGroupBox::title {{ color: {text}; subcontrol-origin: margin; left: 8px; }}"
            # ── ScrollBar ────────────────────────────────────────────────────
            f"QScrollBar:vertical {{"
            f"  background: {bg_alt}; width: 10px; border-radius: 5px; margin: 0;"
            f"}}"
            f"QScrollBar::handle:vertical {{"
            f"  background: {scroll_h}; border-radius: 5px; min-height: 20px;"
            f"}}"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}"
            # ── Slider ───────────────────────────────────────────────────────
            f"QSlider::groove:horizontal {{"
            f"  background: {border}; height: 4px; border-radius: 2px;"
            f"}}"
            f"QSlider::handle:horizontal {{"
            f"  background: {sel_bg}; width: 14px; height: 14px;"
            f"  border-radius: 7px; margin: -5px 0;"
            f"}}"
            # ── DialogButtonBox ───────────────────────────────────────────────
            f"QDialogButtonBox QPushButton {{ min-width: 72px; }}"
        )

    def _is_os_dark_mode(self) -> bool:
        """Return True when the OS is currently in dark mode.

        Tries methods in order of reliability:
        1. QStyleHints.colorScheme() — Qt 6.5+, reads directly from the OS/platform
           plugin and is completely unaffected by any app.setPalette() calls we made.
        2. The OS-palette snapshot stored before the first theme change (see main()).
        3. The current app palette as a last resort (unreliable if already modified).
        """
        app = QApplication.instance()
        if app is None:
            return False
        # Method 1: Qt 6.5+ styleHints — most reliable, OS-level signal.
        try:
            from PySide6.QtCore import Qt as _Qt
            if hasattr(_Qt, "ColorScheme"):
                cs = app.styleHints().colorScheme()
                return cs == _Qt.ColorScheme.Dark
        except Exception:
            pass
        # Method 2: pre-theme OS palette snapshot captured in main().
        native = getattr(app, "_neight_os_palette", None)
        if native is not None:
            return native.window().color().lightness() < 128
        # Method 3: current palette (may already be our custom dark palette).
        return app.palette().window().color().lightness() < 128

    def _apply_theme_preferences(self):
        mode = self._normalize_theme_mode(getattr(self, "_appearance_theme_mode", "follow_os"))
        if mode == "follow_os":
            mode = "dark" if self._is_os_dark_mode() else "light"

        app = QApplication.instance()
        if app is None:
            return

        dark = mode == "dark"

        if dark:
            bg = QColor("#1e1f22")
            fg = QColor("#f1f3f4")
            btn_bg    = QColor("#2d2f33")  # button face — slightly lighter than Window
            highlight = QColor("#3574f0")  # selection / active item
            tip_bg    = QColor("#3c3f41")
            tip_fg    = QColor("#e8eaed")
            link_col  = QColor("#589df6")
            mid_col   = QColor("#555759")
            midlight  = QColor("#4a4c4e")
            light_col = QColor("#545659")
            dark_col  = QColor("#2b2d2f")
            shadow    = QColor("#0d0d0d")
            ph_col    = QColor("#888888")  # placeholder text
        elif mode == "light":
            bg = QColor("#ffffff")
            fg = QColor("#1f1f1f")
            btn_bg    = QColor("#e0e0e0")
            highlight = QColor("#0078d4")
            tip_bg    = QColor("#fffdd0")
            tip_fg    = QColor("#1f1f1f")
            link_col  = QColor("#0066cc")
            mid_col   = QColor("#a0a0a0")
            midlight  = QColor("#d0d0d0")
            light_col = QColor("#f8f8f8")
            dark_col  = QColor("#989898")
            shadow    = QColor("#696969")
            ph_col    = QColor("#888888")
        else:  # custom
            bg = QColor(self._normalize_hex_color(getattr(self, "_appearance_custom_bg", "#202124"), "#202124"))
            fg = QColor(self._normalize_hex_color(getattr(self, "_appearance_custom_fg", "#f1f3f4"), "#f1f3f4"))
            is_dark_custom = bg.lightness() < 128
            btn_bg    = bg.lighter(130) if is_dark_custom else bg.darker(110)
            highlight = QColor("#3574f0") if is_dark_custom else QColor("#0078d4")
            tip_bg    = bg.lighter(140) if is_dark_custom else bg.darker(108)
            tip_fg    = fg
            link_col  = QColor("#589df6") if is_dark_custom else QColor("#0066cc")
            mid_col   = bg.lighter(160) if is_dark_custom else bg.darker(125)
            midlight  = bg.lighter(145) if is_dark_custom else bg.darker(112)
            light_col = bg.lighter(155) if is_dark_custom else bg.lighter(110)
            dark_col  = bg.lighter(120) if is_dark_custom else bg.darker(115)
            shadow    = bg.darker(180)  if is_dark_custom else bg.darker(150)
            ph_col    = QColor("#888888")

        palette = QPalette()  # Start fresh — avoids inheriting stale platform roles.

        # Qt6 (PySide6) uses scoped enums: QPalette.ColorRole.Window, etc.
        color_role_enum = getattr(type(palette), "ColorRole", None)

        def _role(name: str):
            if color_role_enum is not None and hasattr(color_role_enum, name):
                return getattr(color_role_enum, name)
            return getattr(type(palette), name)

        if bg.lightness() < 128:
            alt_base = bg.lighter(118)
        else:
            alt_base = bg.darker(104)

        # ── Core content roles ───────────────────────────────────────────
        palette.setColor(_role("Window"),        bg)
        palette.setColor(_role("WindowText"),    fg)
        palette.setColor(_role("Base"),          bg)
        palette.setColor(_role("AlternateBase"), alt_base)
        palette.setColor(_role("Text"),          fg)
        palette.setColor(_role("BrightText"),    fg)
        palette.setColor(_role("PlaceholderText"), ph_col)
        # ── Button roles ─────────────────────────────────────────────────
        palette.setColor(_role("Button"),        btn_bg)
        palette.setColor(_role("ButtonText"),    fg)
        # ── Selection roles ──────────────────────────────────────────────
        palette.setColor(_role("Highlight"),         highlight)
        palette.setColor(_role("HighlightedText"),   QColor("#ffffff"))
        # ── Tooltip roles ────────────────────────────────────────────────
        palette.setColor(_role("ToolTipBase"), tip_bg)
        palette.setColor(_role("ToolTipText"), tip_fg)
        # ── Link ─────────────────────────────────────────────────────────
        palette.setColor(_role("Link"),        link_col)
        palette.setColor(_role("LinkVisited"), link_col.darker(120))
        # ── Border / 3-D shading roles ───────────────────────────────────
        palette.setColor(_role("Mid"),      mid_col)
        palette.setColor(_role("Midlight"), midlight)
        palette.setColor(_role("Light"),    light_col)
        palette.setColor(_role("Dark"),     dark_col)
        palette.setColor(_role("Shadow"),   shadow)

        app.setPalette(palette)

        # On Windows, the native menu renderer (Win32) ignores app.setPalette()
        # and draws menus using the OS system theme.  When the user has chosen
        # "Force Dark" on a Light-mode OS (or vice versa), menus become unreadable.
        # An explicit app-level stylesheet overrides Win32 rendering so menus
        # follow the chosen Neight theme.  On macOS, AppKit owns the native menu
        # bar and ignores this stylesheet entirely — no side-effect there.
        if sys.platform == "win32":
            app.setStyleSheet(self._make_menu_stylesheet(
                bg.name(),          # window background
                btn_bg.name(),      # menu item hover background
                mid_col.name(),     # border / separator color
                fg.name(),          # text color
                highlight.name(),   # selected item background
                "#ffffff",          # selected item text (always white against highlight)
            ))

        self.editor.viewport().update()
        self.editor.lineNumberArea.update()
        # The preview's colours are baked into the generated CSS, so a theme
        # change has to re-render it or it keeps the previous palette.
        if getattr(self, '_markdown_preview_visible', False):
            self._refresh_markdown_preview()

    def _make_menu_stylesheet(
        self, bg: str, bg_hov: str, border: str,
        text: str, sel_bg: str, sel_fg: str
    ) -> str:
        """Return an app-level stylesheet that forces Qt to render QMenuBar and
        QMenu widgets using the Neight theme colors instead of the Win32 system
        theme.  Only applied on Windows; harmless but ignored on macOS."""
        return (
            f"QMenuBar {{"
            f"  background-color: {bg}; color: {text};"
            f"  border-bottom: 1px solid {border};"
            f"}}"
            f"QMenuBar::item {{"
            f"  background-color: transparent; color: {text};"
            f"  padding: 4px 8px;"
            f"}}"
            f"QMenuBar::item:selected {{"
            f"  background-color: {bg_hov}; color: {text};"
            f"}}"
            f"QMenuBar::item:pressed {{"
            f"  background-color: {sel_bg}; color: {sel_fg};"
            f"}}"
            f"QMenu {{"
            f"  background-color: {bg}; color: {text};"
            f"  border: 1px solid {border};"
            f"}}"
            f"QMenu::item {{"
            f"  background-color: transparent; color: {text};"
            f"  padding: 4px 24px 4px 24px;"
            f"}}"
            f"QMenu::item:selected {{"
            f"  background-color: {sel_bg}; color: {sel_fg};"
            f"}}"
            f"QMenu::item:disabled {{"
            f"  color: {border};"
            f"}}"
            f"QMenu::separator {{"
            f"  height: 1px; background: {border}; margin: 3px 6px;"
            f"}}"
            f"QMenu::indicator {{"
            f"  width: 14px; height: 14px; margin-left: 4px;"
            f"}}"
        )

    def _apply_word_index_preferences(self):
        self.editor.setWordIndexVisualOpacities(
            self._word_index_backdrop_opacity_dark,
            self._word_index_backdrop_opacity_light,
            self._word_index_text_opacity,
            self._word_index_halo_opacity_dark,
            self._word_index_halo_opacity_light,
        )
        self.editor.setWordIndexColorName(self._word_index_color)
        self.editor.setWordIndexAlignmentName(self._word_index_alignment)
        self.editor.setWordIndexAdaptiveDensity(self._word_index_adaptive_density)
        self.editor.setWordIndexTopMargin(self._word_index_top_margin)

    @staticmethod
    def _sync_action_checked(action, checked: bool) -> None:
        """Set a checkable QAction's state from stored settings without emitting
        toggled().  Every such handler calls _save_preferences(), so an unblocked
        setChecked() during settings application persists half-applied state."""
        was_blocked = action.blockSignals(True)
        try:
            action.setChecked(bool(checked))
        finally:
            action.blockSignals(was_blocked)

    def _apply_settings_dict(self, data: dict) -> None:
        """Apply a settings dict to the live UI without any disk I/O.

        Shared by _load_preferences() (startup / full reload) and the user-preset
        loader so neither code path duplicates widget-sync logic.

        Runs as a transaction: _applying_preferences suppresses _save_preferences()
        for the whole call.  Without it, synchronising a checkable QAction whose
        stored value differs from its construction default emits toggled(), whose
        handler saves the *partially applied* window state.  During startup that
        meant writing Qt's default font to settings.json, because the font is
        applied at the end of this method \u2014 which is how a second window could
        come up with the wrong font.  Guarded by
        tests/test_startup_settings.py; see CHANGELOG.md under 2026.070.

        Deliberately excluded \u2014 handled by the caller:
          \u2022 default_directory  (machine-local path)
          \u2022 window_size / window_maximized  (startup-only resize)
          \u2022 last_opened_file  (startup-only side-effect)
        """
        self._applying_preferences = True
        try:
            self._apply_settings_dict_inner(data)
        finally:
            self._applying_preferences = False

    def _apply_settings_dict_inner(self, data: dict) -> None:
        # Auto-save interval \u2014 clamp to known valid values
        _VALID_AUTOSAVE = {0, 2, 5, 15, 30}
        try:
            autosave_interval = int(data.get("autosave_interval", 5))
        except (TypeError, ValueError, OverflowError):  # Overflow: Infinity
            autosave_interval = 5
        if autosave_interval not in _VALID_AUTOSAVE:
            autosave_interval = 5
        self._autosave_interval_minutes = autosave_interval
        self._update_autosave_menu(autosave_interval)

        # Word wrap
        wrap = data.get("word_wrap", True)
        self._sync_action_checked(self.wrap_act, wrap)
        self.editor.setWordWrap(bool(wrap))

        # Line numbers
        line_numbers_visible = data.get("line_numbers_visible", True)
        self._sync_action_checked(self.line_numbers_act, line_numbers_visible)
        self.editor.setLineNumbersVisible(bool(line_numbers_visible))

        # Keys below fall back to the CURRENT in-memory value rather than to a
        # hardcoded literal: a saved Writer/Techie preset written before a
        # setting existed does not carry its key, and a literal default would
        # silently reset a choice the user had deliberately made.  Every
        # attribute used as a fallback here is assigned in Notepad.__init__, so
        # a fresh install with no settings file still lands on the documented
        # default.

        # Auto-hide scrollbar
        auto_hide_scrollbar = bool(data.get(
            "auto_hide_scrollbar", getattr(self, "_auto_hide_scrollbar", False)
        ))
        self._auto_hide_scrollbar = auto_hide_scrollbar
        self._sync_action_checked(self.auto_hide_scrollbar_act, auto_hide_scrollbar)
        self.editor.setAutoHideScrollbar(auto_hide_scrollbar)

        # Status bar item visibility
        self._status_show_words = bool(data.get(
            "status_show_words", getattr(self, "_status_show_words", True)))
        self._status_show_sentences = bool(data.get(
            "status_show_sentences", getattr(self, "_status_show_sentences", True)))
        self._status_show_chars = bool(data.get(
            "status_show_chars", getattr(self, "_status_show_chars", True)))
        self._status_show_line = bool(data.get(
            "status_show_line", getattr(self, "_status_show_line", True)))
        self._status_show_col = bool(data.get(
            "status_show_col", getattr(self, "_status_show_col", True)))
        self._sync_action_checked(self.status_words_act, self._status_show_words)
        self._sync_action_checked(self.status_sentences_act, self._status_show_sentences)
        self._sync_action_checked(self.status_chars_act, self._status_show_chars)
        self._sync_action_checked(self.status_line_act, self._status_show_line)
        self._sync_action_checked(self.status_col_act, self._status_show_col)
        self.words_label.setVisible(self._status_show_words)
        self.sentences_label.setVisible(self._status_show_sentences)
        self.chars_label.setVisible(self._status_show_chars)
        self.line_label.setVisible(self._status_show_line)
        self.col_label.setVisible(self._status_show_col)

        # Text margins
        margin_percent = data.get("text_margin_percent", 0)
        self._set_text_margin_percent(margin_percent, save=False, show_status=False)

        # Line spacing
        line_spacing_preset = data.get("line_spacing_preset", "single_line")
        self._set_line_spacing_preset(line_spacing_preset, save=False, show_status=False)

        # Keyboard quick switch settings
        try:
            self._installed_imes = get_installed_ime_list()
        except Exception:
            self._installed_imes = []
        _init_keyboard_choices(self._installed_imes)
        ime_count = len(self._installed_imes)
        if ime_count < 2:
            # Nothing to switch between, so the stored preference is irrelevant.
            self._quick_switch_enabled = False
        else:
            self._quick_switch_enabled = bool(data.get(
                "quick_switch_enabled", getattr(self, "_quick_switch_enabled", True)
            ))
        self._force_anjal_english = bool(data.get(
            "force_anjal_english", getattr(self, "_force_anjal_english", True)
        ))

        # Appearance
        raw_theme_mode = data.get(
            "appearance_theme_mode", getattr(self, "_appearance_theme_mode", "follow_os"))
        raw_custom_bg = data.get(
            "appearance_custom_bg", getattr(self, "_appearance_custom_bg", "#202124"))
        raw_custom_fg = data.get(
            "appearance_custom_fg", getattr(self, "_appearance_custom_fg", "#f1f3f4"))
        self._appearance_theme_mode = self._normalize_theme_mode(raw_theme_mode)
        self._appearance_custom_bg = self._normalize_hex_color(raw_custom_bg, "#202124")
        self._appearance_custom_fg = self._normalize_hex_color(raw_custom_fg, "#f1f3f4")
        self._apply_theme_preferences()

        # Experimental features
        self._unicode_substring_highlight = bool(data.get(
            "unicode_substring_highlight", getattr(self, "_unicode_substring_highlight", False)))
        self._sync_action_checked(self.unicode_substring_highlight_act, self._unicode_substring_highlight)
        self._reading_time_enabled = bool(data.get(
            "reading_time_enabled", getattr(self, "_reading_time_enabled", False)))
        self.reading_time_label.setVisible(self._reading_time_enabled)
        self._word_index_enabled = bool(data.get(
            "word_index_enabled", getattr(self, "_word_index_enabled", False)))
        self._word_index_adaptive_density = bool(data.get(
            "word_index_adaptive_density", getattr(self, "_word_index_adaptive_density", True)))
        raw_word_index_color = data.get(
            "word_index_color", getattr(self, "_word_index_color", "white"))
        overlay_defaults = self._word_index_visual_preset_for_color(raw_word_index_color)
        raw_backdrop_dark = data.get("word_index_backdrop_opacity_dark", overlay_defaults["backdrop_dark"])
        raw_backdrop_light = data.get("word_index_backdrop_opacity_light", overlay_defaults["backdrop_light"])
        raw_text_opacity = data.get("word_index_text_opacity", overlay_defaults["text"])
        raw_halo_dark = data.get("word_index_halo_opacity_dark", overlay_defaults["halo_dark"])
        raw_halo_light = data.get("word_index_halo_opacity_light", overlay_defaults["halo_light"])
        raw_word_index_alignment = data.get(
            "word_index_alignment", getattr(self, "_word_index_alignment", "right"))
        raw_word_index_top_margin = data.get("word_index_top_margin", 20)
        self._word_index_backdrop_opacity_dark = self._normalize_opacity(raw_backdrop_dark, 72)
        self._word_index_backdrop_opacity_light = self._normalize_opacity(raw_backdrop_light, 64)
        self._word_index_text_opacity = self._normalize_opacity(raw_text_opacity, 255)
        self._word_index_halo_opacity_dark = self._normalize_opacity(raw_halo_dark, 220)
        self._word_index_halo_opacity_light = self._normalize_opacity(raw_halo_light, 230)
        self._word_index_color = self._normalize_word_index_color(raw_word_index_color)
        self._word_index_alignment = self._normalize_word_index_alignment(raw_word_index_alignment)
        self._word_index_top_margin = max(0, min(60, int(raw_word_index_top_margin) if str(raw_word_index_top_margin).lstrip('-').isdecimal() else 20))
        self._tamil_reading_wpm = self._normalize_reading_speed(data.get("tamil_reading_wpm", 150), 150)
        self._english_reading_wpm = self._normalize_reading_speed(data.get("english_reading_wpm", 250), 250)
        raw_google_prefix = data.get("google_search_url_prefix")
        raw_sorkuvai_prefix = data.get("sorkuvai_search_url_prefix")
        self._google_search_url_prefix = self._normalize_search_url_prefix(
            raw_google_prefix, DEFAULT_GOOGLE_SEARCH_URL_PREFIX
        )
        self._sorkuvai_search_url_prefix = self._normalize_search_url_prefix(
            raw_sorkuvai_prefix, DEFAULT_SORKUVAI_SEARCH_URL_PREFIX
        )
        self._apply_word_index_preferences()
        self._sync_action_checked(self.word_index_act, self._word_index_enabled)

        # Font \u2014 applied last so _apply_theme_preferences() cannot reset widget font
        family = data.get("font_family")
        size = data.get("font_size")
        # Normalise size: accept int or float (e.g. 12.0 written by an older version)
        if isinstance(size, float) and size.is_integer():  # False for inf and nan
            size = int(size)
        # If family is absent or empty, fall back to a platform-appropriate default
        # so the editor never silently inherits whatever Qt picks as its default.
        if not (family and isinstance(family, str)):
            if sys.platform == "win32":
                family = "Segoe UI"
            elif sys.platform == "darwin":
                family = ".AppleSystemUIFont"
            else:
                family = ""
        # Default size when missing or out of range
        if not (isinstance(size, int) and 4 <= size <= 256):
            size = 12
        try:
            font = QFont(family, size) if family else QFont()
            if not family:
                font.setPointSize(size)
            raw_weight = data.get("font_weight")
            if raw_weight is not None:
                try:
                    font.setWeight(QFont.Weight(int(raw_weight)))
                except Exception:
                    pass
            self.editor.setFont(font)
        except Exception:
            pass

        # Startup behaviour flag (checkbox only; actual file-open is the caller's job)
        reopen = data.get("reopen_last_file_on_launch", True)
        self._restore_last_session = bool(reopen)
        self._sync_action_checked(self.reopen_last_act, self._restore_last_session)

        # Markdown preview: remembered so re-opening a .md file restores the
        # layout.  Falls back to the current value for the same reason the update
        # check does — a preset written before this existed must not toggle it.
        raw_split = data.get("markdown_preview_split")
        if (isinstance(raw_split, list) and len(raw_split) == 2
                and all(isinstance(s, int) and s > 0 for s in raw_split)):
            self._preview_split_sizes = list(raw_split)
        want_preview = bool(data.get(
            "markdown_preview_visible",
            getattr(self, "_markdown_preview_visible", False),
        ))
        # Applied only if the open document is Markdown; _update_markdown_preview_
        # availability() re-evaluates this whenever the current file changes.
        self._sync_action_checked(self.markdown_preview_act, want_preview)
        self._markdown_preview_visible = False
        if want_preview and self._current_file_is_markdown():
            self._toggle_markdown_preview(True)
        else:
            self.preview.setVisible(False)

    # --- Preferences ---
    def _load_preferences(self):
        data = self.settings.load()

        if self.settings.corrupted_settings_path is not None:
            bad_path = str(self.settings.corrupted_settings_path)
            prompt = QMessageBox(self)
            prompt.setIcon(QMessageBox.Warning)
            prompt.setWindowTitle("Corrupted Settings")
            prompt.setText(
                "The settings file below is corrupted.\n\n"
                f"{bad_path}\n\n"
                "Do you want to reset settings to defaults, or exit and fix the file manually?"
            )
            reset_btn = prompt.addButton("Reset to Defaults", QMessageBox.AcceptRole)
            exit_btn = prompt.addButton("Exit", QMessageBox.RejectRole)
            copy_btn = prompt.addButton("Copy Path", QMessageBox.ActionRole)
            copy_icon = QIcon.fromTheme("edit-copy")
            if copy_icon.isNull():
                copy_icon = self.style().standardIcon(QStyle.SP_FileDialogDetailedView)
            copy_btn.setIcon(copy_icon)
            prompt.setDefaultButton(reset_btn)
            while True:
                prompt.exec()
                clicked = prompt.clickedButton()
                if clicked == copy_btn:
                    clipboard = QApplication.clipboard()
                    if clipboard is not None:
                        clipboard.setText(bad_path)
                    self.status.showMessage("Settings path copied to clipboard", 2500)
                    continue
                if clicked == exit_btn:
                    return False
                break

            try:
                self.settings.save({})
                self.settings.corrupted_settings_path = None
                self.settings.corrupted_settings_reason = ""
                data = self.settings.load()
                self.status.showMessage("Settings reset to defaults", 2500)
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    "Reset Failed",
                    "Could not reset settings. Please fix or remove the settings file manually.\n\n"
                    f"{bad_path}\n\n"
                    f"Error: {exc}",
                )
                return False

        default_dir = data.get("default_directory")
        if isinstance(default_dir, str) and default_dir:
            try:
                self.default_directory = Path(default_dir).expanduser()
            except Exception:
                try:
                    self.default_directory = Path(default_dir)
                except Exception:
                    self.default_directory = _default_start_directory()
        else:
            self.default_directory = _default_start_directory()
        # Builds before 2026.086 seeded this from Path.home(), which inside the
        # sandbox is the container -- so a stored container path is stale state
        # from a build that did not know better, not a place the user chose.
        if _macos_is_sandboxed() and _is_container_path(self.default_directory):
            self.default_directory = _default_start_directory()

        size_info = data.get("window_size") if isinstance(data, dict) else None
        if isinstance(size_info, dict):
            width = size_info.get("width")
            height = size_info.get("height")
            try:
                width = int(width)
                height = int(height)
            except (TypeError, ValueError):
                width = height = None
            if width and height and width >= 300 and height >= 200:
                self.resize(width, height)

        self._restore_maximized = bool(data.get("window_maximized", False))

        # Seed the cache BEFORE applying, so that any save triggered while
        # settings are being applied serialises from the real loaded values
        # rather than from an empty dict.  Belt-and-braces with the
        # _applying_preferences transaction guard in _apply_settings_dict.
        # A copy, not the same object: the seed step below mutates `data`, and
        # the merge in _commit_settings needs the pre-seed values to recognise
        # the seeded keys as this window's own changes.
        self._settings_cache = dict(data)

        self._apply_settings_dict(data)

        # Seed defaults: on first run or after a partial settings file, persist
        # any values that were normalised to canonical form so they survive the
        # next load without re-normalising.
        _seed = {
            "google_search_url_prefix":           self._google_search_url_prefix,
            "sorkuvai_search_url_prefix":         self._sorkuvai_search_url_prefix,
            "word_index_backdrop_opacity_dark":   self._word_index_backdrop_opacity_dark,
            "word_index_backdrop_opacity_light":  self._word_index_backdrop_opacity_light,
            "word_index_text_opacity":            self._word_index_text_opacity,
            "word_index_halo_opacity_dark":       self._word_index_halo_opacity_dark,
            "word_index_halo_opacity_light":      self._word_index_halo_opacity_light,
            "word_index_color":                   self._word_index_color,
            "word_index_alignment":               self._word_index_alignment,
            "appearance_theme_mode":              self._appearance_theme_mode,
            "appearance_custom_bg":               self._appearance_custom_bg,
            "appearance_custom_fg":               self._appearance_custom_fg,
        }
        if any(data.get(k) != v for k, v in _seed.items()):
            try:
                data.update(_seed)
                # Through _commit_settings, not settings.save(): this was the last
                # remaining wholesale write, and two windows starting at the same
                # time could use it to clobber each other's preferences.
                ok, merged = self._commit_settings(data)
                if ok:
                    data = merged
            except Exception:
                pass

        # Last opened file
        last_file = data.get("last_opened_file")
        if self._restore_last_session and isinstance(last_file, str) and last_file:
            if getattr(self, "_initial_file", None):
                self._last_session_file = last_file
            else:
                self._reopen_last_file(last_file)

        self._settings_cache = data
        # Start the autosave timer now so recovery writes fire even for brand-new
        # sessions where the user has not yet opened or saved any file.
        # (If a last-session file was just opened above, the timer is already
        # running from _open_file_path → _start_autosave; restarting is harmless.)
        self._start_autosave()
        return True

    # How long the window must have been responding, after reopening the last
    # file, before that file is trusted at the next launch.
    _REOPEN_SETTLE_MS = 2000

    def _reopen_marker_path(self) -> Path:
        return self.settings.path.with_name("reopening-last-file.txt")

    def _reopen_last_file(self, last_file: str) -> None:
        """Continue where the user left off, unless that is what hung last time.

        Reopening the last file turns any hang it causes into one at *every*
        launch, with no way in to change the setting: a word-wrap bug did this
        to 2026.089.  So a marker is written first and removed by a timer, which
        can only fire once the window is responding.  A marker still there at
        launch means the previous attempt never got that far, and the file is
        left alone this once.
        """
        marker = self._reopen_marker_path()
        try:
            if marker.exists():
                marker.unlink()
                self._write_autosave_log(
                    f"STARTUP: last file not reopened, the previous launch did "
                    f"not finish opening it.  path={last_file!r}")
                QTimer.singleShot(0, lambda: self._explain_file_not_reopened(last_file))
                return
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass  # without a marker this is simply the old behaviour
        self._open_file_path(last_file, notify_errors=False, show_status=False)
        QTimer.singleShot(self._REOPEN_SETTLE_MS, self, self._clear_reopen_marker)

    def _clear_reopen_marker(self) -> None:
        """Remove the marker, if it is this window's own."""
        marker = self._reopen_marker_path()
        try:
            if marker.read_text(encoding="utf-8") == str(os.getpid()):
                marker.unlink()
        except (OSError, UnicodeDecodeError):
            pass

    def _explain_file_not_reopened(self, last_file: str) -> None:
        box = QMessageBox(self)
        box.setAttribute(Qt.WA_DeleteOnClose, True)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle("Last File Not Reopened")
        box.setTextFormat(Qt.PlainText)
        box.setText(
            "Neight did not finish starting last time, so it has not reopened "
            f"this file:\n{last_file}\n\n"
            "The file has not been changed. You can open it with File › Open."
        )
        box.open()  # not exec(): the editor stays usable for whatever comes next

    def _save_preferences(self) -> bool:
        """Persist current window state.  Returns True when the write succeeded.

        No-ops while a settings/preset transaction is in progress: during
        _apply_settings_dict the window is only half-updated, so saving there
        would persist a mixture of new and stale values.
        """
        if getattr(self, '_settings_reset_pending', False):
            return False
        if getattr(self, '_applying_preferences', False):
            return False
        try:
            font = self.editor.font()
            data = dict(self._settings_cache)
            if self.isMinimized():
                normal_geom = self.normalGeometry()
                size_obj = normal_geom.size() if normal_geom.isValid() else self.size()
            else:
                size_obj = self.size()
            width = int(size_obj.width()) if size_obj.width() > 0 else 1000
            height = int(size_obj.height()) if size_obj.height() > 0 else 650
            width = max(width, 300)
            height = max(height, 200)
            autosave_interval = getattr(self, '_autosave_interval_minutes', data.get("autosave_interval", 5))
            if self.current_path:
                # The grant's own spelling, so a relaunch hands Qt back the key
                # its bookmark is stored under and "continue where you left
                # off" can still read the file in the sandboxed build.
                last_opened_file = self._grant_path or self.current_path
            elif not self._restore_last_session:
                # Keep the previously remembered file when this window was created
                # as an explicit empty window via the New Window menu action.
                last_opened_file = data.get("last_opened_file", "")
            else:
                last_opened_file = ""
            data.update({
                "word_wrap": self.editor.isWordWrap(),
                "line_numbers_visible": self.editor.isLineNumbersVisible(),
                "auto_hide_scrollbar": getattr(self, '_auto_hide_scrollbar', False),
                "status_show_words": getattr(self, "_status_show_words", True),
                "status_show_sentences": getattr(self, "_status_show_sentences", True),
                "status_show_chars": getattr(self, "_status_show_chars", True),
                "status_show_line": getattr(self, "_status_show_line", True),
                "status_show_col": getattr(self, "_status_show_col", True),
                "line_spacing_preset": self._normalize_line_spacing_preset(
                    getattr(self, '_line_spacing_preset', 'single_line')
                ),
                "text_margin_percent": self.editor.textMarginPercent(),
                "font_family": font.family() or (
                    "Segoe UI" if sys.platform == "win32"
                    else ".AppleSystemUIFont" if sys.platform == "darwin"
                    else ""
                ),
                "font_size": int(font.pointSize()) if font.pointSize() > 0 else 12,
                "font_weight": int(font.weight()),
                "default_directory": str(self.default_directory),
                "window_size": {"width": width, "height": height},
                "window_maximized": bool(self.isMaximized()),
                "autosave_interval": autosave_interval,
                "last_opened_file": last_opened_file,
                "reopen_last_file_on_launch": self._restore_last_session,
                "markdown_preview_visible": bool(getattr(self, '_markdown_preview_visible', False)),
                "markdown_preview_split": list(getattr(self, '_preview_split_sizes', []) or []),
                "appearance_theme_mode": self._normalize_theme_mode(
                    getattr(self, '_appearance_theme_mode', 'follow_os')
                ),
                "appearance_custom_bg": self._normalize_hex_color(
                    getattr(self, '_appearance_custom_bg', '#202124'), '#202124'
                ),
                "appearance_custom_fg": self._normalize_hex_color(
                    getattr(self, '_appearance_custom_fg', '#f1f3f4'), '#f1f3f4'
                ),
                "quick_switch_enabled": getattr(self, '_quick_switch_enabled', True),
                "force_anjal_english": getattr(self, '_force_anjal_english', True),
                "unicode_substring_highlight": getattr(self, '_unicode_substring_highlight', False),
                "reading_time_enabled": getattr(self, '_reading_time_enabled', False),
                "word_index_enabled": getattr(self, '_word_index_enabled', False),
                "word_index_adaptive_density": getattr(self, '_word_index_adaptive_density', True),
                "word_index_backdrop_opacity_dark": self._normalize_opacity(
                    getattr(self, '_word_index_backdrop_opacity_dark', 78), 78
                ),
                "word_index_backdrop_opacity_light": self._normalize_opacity(
                    getattr(self, '_word_index_backdrop_opacity_light', 70), 70
                ),
                "word_index_text_opacity": self._normalize_opacity(
                    getattr(self, '_word_index_text_opacity', 255), 255
                ),
                "word_index_halo_opacity_dark": self._normalize_opacity(
                    getattr(self, '_word_index_halo_opacity_dark', 230), 230
                ),
                "word_index_halo_opacity_light": self._normalize_opacity(
                    getattr(self, '_word_index_halo_opacity_light', 245), 245
                ),
                "word_index_color": self._normalize_word_index_color(
                    getattr(self, '_word_index_color', 'white')
                ),
                "word_index_alignment": self._normalize_word_index_alignment(
                    getattr(self, '_word_index_alignment', 'right')
                ),
                "word_index_top_margin": max(0, min(60, int(getattr(self, '_word_index_top_margin', 20)))),
                "tamil_reading_wpm": self._normalize_reading_speed(getattr(self, '_tamil_reading_wpm', 150), 150),
                "english_reading_wpm": self._normalize_reading_speed(getattr(self, '_english_reading_wpm', 250), 250),
                "google_search_url_prefix": self._normalize_search_url_prefix(
                    getattr(self, '_google_search_url_prefix', DEFAULT_GOOGLE_SEARCH_URL_PREFIX),
                    DEFAULT_GOOGLE_SEARCH_URL_PREFIX,
                ),
                "sorkuvai_search_url_prefix": self._normalize_search_url_prefix(
                    getattr(self, '_sorkuvai_search_url_prefix', DEFAULT_SORKUVAI_SEARCH_URL_PREFIX),
                    DEFAULT_SORKUVAI_SEARCH_URL_PREFIX,
                ),
            })
            ok, merged = self._commit_settings(data)
            if ok:
                self._settings_cache = merged
                self._settings_save_warned = False
            else:
                self._report_settings_save_failure(self.settings.last_save_error)
            return ok
        except Exception as exc:
            self._report_settings_save_failure(str(exc))
            return False

    def _commit_settings(self, data: dict) -> tuple[bool, dict]:
        """Write ``data`` to the settings file, merging at key level.

        New Window spawns a separate process per window (see new_window), so two
        windows hold independent whole-dictionary snapshots.  Writing a snapshot
        wholesale means the second window to save silently reverts whatever the
        first one changed.

        Instead, only the keys *this window actually changed* since it last read
        the store are written over a freshly re-read copy.  A window that changed
        only its margins therefore cannot revert another window's font.  The
        read-modify-write is serialised with an advisory lock; if the lock cannot
        be taken the merge still runs, since a merged write is strictly better
        than the whole-snapshot write it replaces.
        """
        lock = self.settings.lock()
        locked = False
        try:
            locked = lock.tryLock(2000)
            disk = self.settings.read_current()
            changed = {
                key: value for key, value in data.items()
                if key not in self._settings_cache or self._settings_cache[key] != value
            }
            merged = dict(disk)
            # Keys this window changed win; keys it never knew about (written by a
            # newer version, or by another window) are preserved untouched.
            merged.update(changed)
            # Seed anything the store has never held, e.g. a first run or a reset.
            for key, value in data.items():
                merged.setdefault(key, value)
            try:
                merged["settings_revision"] = int(disk.get("settings_revision", 0)) + 1
            except (TypeError, ValueError):
                merged["settings_revision"] = 1
            ok = self.settings.save(merged)
            return ok, (merged if ok else self._settings_cache)
        finally:
            if locked:
                lock.unlock()

    def _report_settings_save_failure(self, error: str) -> None:
        """Surface a settings write failure once per failure run.

        Previously every _save_preferences() failure was swallowed, so the UI
        could report a preference as applied when it had not been persisted.
        """
        self._last_settings_save_error = error or "unknown error"
        if getattr(self, '_settings_save_warned', False):
            return
        self._settings_save_warned = True
        try:
            self.status.showMessage(
                "Could not save settings — see Help › Debug Info for details", 6000
            )
        except Exception:
            pass

    @staticmethod
    def _normalize_reading_speed(value, default: int) -> int:
        allowed = set(range(50, 401, 50))
        try:
            speed = int(value)
        except Exception:
            speed = int(default)
        if speed in allowed:
            return speed
        if default in allowed:
            return int(default)
        return 150

    @staticmethod
    def _normalize_opacity(value, default: int) -> int:
        try:
            opacity = int(value)
        except Exception:
            opacity = int(default)
        if opacity < 0:
            return 0
        if opacity > 255:
            return 255
        return opacity

    @staticmethod
    def _normalize_word_index_color(value) -> str:
        allowed = {"white", "grey", "black", "yellow", "green", "blue"}
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in allowed:
                return normalized
        return "white"

    @staticmethod
    def _normalize_word_index_alignment(value) -> str:
        allowed = {"left", "center", "right"}
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in allowed:
                return normalized
        return "right"

    @staticmethod
    def _word_index_visual_preset_for_color(color_name: str) -> dict:
        normalized = Notepad._normalize_word_index_color(color_name)
        presets = {
            "white": {"backdrop_dark": 78, "backdrop_light": 70, "text": 255, "halo_dark": 230, "halo_light": 245},
            "grey": {"backdrop_dark": 74, "backdrop_light": 66, "text": 245, "halo_dark": 220, "halo_light": 240},
            "black": {"backdrop_dark": 88, "backdrop_light": 76, "text": 235, "halo_dark": 240, "halo_light": 240},
            "yellow": {"backdrop_dark": 72, "backdrop_light": 64, "text": 255, "halo_dark": 220, "halo_light": 230},
            "green": {"backdrop_dark": 74, "backdrop_light": 66, "text": 255, "halo_dark": 225, "halo_light": 235},
            "blue": {"backdrop_dark": 76, "backdrop_light": 68, "text": 255, "halo_dark": 230, "halo_light": 240},
        }
        return presets.get(normalized, presets["white"]).copy()

    @staticmethod
    def _normalize_theme_mode(value) -> str:
        allowed = {"follow_os", "dark", "light", "custom"}
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in allowed:
                return normalized
        return "follow_os"

    def _on_os_color_scheme_changed(self) -> None:
        """Called when the OS switches between light and dark mode (Qt 6.5+).

        Only acts when the user has chosen 'Follow OS' — forced modes are
        intentional overrides and should not be overridden by an OS switch.
        On macOS this signal fires too, but _apply_theme_preferences() already
        reads the OS state correctly via _is_os_dark_mode(), so it is safe.
        """
        if self._normalize_theme_mode(
            getattr(self, "_appearance_theme_mode", "follow_os")
        ) == "follow_os":
            self._apply_theme_preferences()

    @staticmethod
    def _normalize_hex_color(value, default: str) -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            if re.fullmatch(r"#[0-9a-fA-F]{6}", cleaned):
                return cleaned.lower()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", default):
            return default.lower()
        return "#202124"

    @staticmethod
    def _normalize_search_url_prefix(value, default: str) -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned and cleaned.startswith(("https://", "http://")):
                return cleaned
        return default

    @staticmethod
    def _normalize_line_spacing_preset(value) -> str:
        allowed = {"condensed", "single_line", "one_half_lines", "double", "triple"}
        if isinstance(value, str):
            normalized = value.strip().lower().replace(" ", "_")
            if normalized in allowed:
                return normalized
        return "single_line"

    @staticmethod
    def _line_spacing_percent_for_preset(preset: str) -> int:
        mapping = {
            "condensed": 75,
            "single_line": 100,
            "one_half_lines": 150,
            "double": 200,
            "triple": 300,
        }
        key = Notepad._normalize_line_spacing_preset(preset)
        return mapping.get(key, 100)

    # Presets and recovery copies share one folder.  Spelled once, because it
    # used to be spelled two ways: presets wrote to a lowercase "neight" while
    # recovery used "Neight".  On macOS and Windows the filesystem is
    # case-insensitive by default, so those were the same directory and the
    # split was invisible; on a case-sensitive filesystem they were two, which
    # is the bug this constant closes.
    USER_DOCUMENTS_DIR_NAME = "Neight"
    _LEGACY_USER_DOCUMENTS_DIR_NAME = "neight"

    @staticmethod
    def _get_app_data_dir() -> Path:
        """Return the folder holding presets and recovery copies, creating it.

        Off the sandbox that is ~/Documents/Neight/: a named subfolder end
        users can find, without cluttering the top of Documents.  macOS,
        Linux and modern Windows all behave the same here.

        **Inside the Mac App Store sandbox it is Application Support instead.**
        There ~/Documents is the *container's* Documents -- writes succeed, but
        the files land in ~/Library/Containers/<id>/Data/Documents/Neight/,
        which the user never sees in Finder and which is deleted with the app.
        A preset that claims to survive app deletion, sitting somewhere it does
        not, is worse than one that is honestly app-private, so the sandboxed
        build puts both kinds of file where a sandboxed app is meant to put its
        own state.  Every dialog that names this folder shows the resolved
        path, not a hardcoded one.

        Adopts presets from the old lowercase spelling if they are in a
        genuinely separate directory, which only happens on a case-sensitive
        filesystem.  Copying rather than moving, on the same reasoning as the
        settings migration: copying is reversible, deleting is not.
        """
        home = Path.home()
        if _macos_is_sandboxed():
            docs = home / "Library" / "Application Support" / Notepad.USER_DOCUMENTS_DIR_NAME
            legacy = home / "Documents" / Notepad.USER_DOCUMENTS_DIR_NAME
        else:
            docs = home / "Documents" / Notepad.USER_DOCUMENTS_DIR_NAME
            legacy = home / "Documents" / Notepad._LEGACY_USER_DOCUMENTS_DIR_NAME
        try:
            docs.mkdir(parents=True, exist_ok=True)
        except OSError:
            return docs  # read-only or unusual FS — callers handle write failures

        try:
            # samefile() is the check that matters: where the filesystem folds
            # case these two paths are one directory and there is nothing to do.
            # Sandboxed, the legacy folder is the container's Documents, where
            # builds before this one wrote -- same adoption, same reasoning.
            if legacy.is_dir() and not legacy.samefile(docs):
                for name in ("writer_mode.json", "techie_mode.json"):
                    source, target = legacy / name, docs / name
                    if source.is_file() and not target.exists():
                        shutil.copy2(str(source), str(target))
        except OSError:
            pass  # nothing to adopt, or unreadable — presets simply start fresh
        return docs

    def _apply_solveli_preset(self):
        """Apply the சொல்வெளி (Writer) Mode professional-writer preset.

        Settings applied:
          - Margins: 25 %
          - Line spacing: Double
          - Font: macOS — default Tamil script font at 24 pt
                  Windows — Nirmala UI at 24 pt (if available), else size only
          - Status bar: Words ON; Sentences/Chars/Reading Time/Line/Col OFF
          - Auto-save: 2 minutes
          - Word wrap: ON
          - Continue where you left off: OFF
          - Gutter line numbers: OFF
          - Auto-hide scrollbar: ON
          - Partial word highlighting: OFF
          - Typing layout: Tamil Anjal (if available on this machine)

        Everything is applied to the live UI immediately and persisted with a
        single JSON write so the file is never left in a partial/corrupt state.
        """
        # ── 0. Check for a saved user preset ─────────────────────────────────
        # Preset files are small JSON objects; anything larger than 512 KB is
        # treated as corrupt / malicious and silently ignored.
        _PRESET_MAX_BYTES = 512 * 1024
        preset_path = self._get_app_data_dir() / "writer_mode.json"
        _writer_preset_bad = False   # set True when the file must be rewritten
        _writer_preset_bad_reason = ""  # human-readable reason for the status bar
        if preset_path.exists():
            try:
                file_size = preset_path.stat().st_size
            except OSError:
                file_size = 0
            if file_size > _PRESET_MAX_BYTES:
                _writer_preset_bad = True
                _writer_preset_bad_reason = "Writer Mode preset was too large — reset to factory defaults"
            else:
                try:
                    preset_data = json.loads(preset_path.read_text(encoding="utf-8"))
                except Exception:
                    preset_data = None
                    _writer_preset_bad = True
                    _writer_preset_bad_reason = "Writer Mode preset was corrupt — reset to factory defaults"
                if not _writer_preset_bad:
                    if isinstance(preset_data, dict):
                        try:
                            # Preserve machine-local keys so applying a preset from
                            # another machine never opens a stale file path or
                            # resizes the window.
                            merged = {**preset_data}
                            for k in MACHINE_LOCAL_SETTINGS_KEYS:
                                if k in self._settings_cache:
                                    merged[k] = self._settings_cache[k]
                            self._apply_settings_dict(merged)
                            self._settings_cache = merged
                            _interval = self._autosave_interval_minutes
                            if _interval > 0:
                                self.autosave_timer.start(_interval * 60 * 1000)
                                self.autosave_enabled = True
                            else:
                                self.autosave_timer.stop()
                                self.autosave_enabled = False
                            self._save_preferences()
                            self._update_status_bar()
                            self.status.showMessage(
                                "Writer (\u0b9a\u0bca\u0bb2\u0bcd\u0bb5\u0bc6\u0bb3\u0bbf) Mode applied from your saved preset", 3000
                            )
                            return
                        except Exception:
                            # Preset could not be applied — fall through to factory defaults
                            # and rewrite the file so the next invocation is clean.
                            _writer_preset_bad = True
                            _writer_preset_bad_reason = "Writer Mode preset failed to apply — reset to factory defaults"
                    else:
                        _writer_preset_bad = True
                        _writer_preset_bad_reason = "Writer Mode preset was invalid — reset to factory defaults"
        # File missing, corrupt, oversized, or unapplyable — use factory defaults.

        # ── 1. Margins ──────────────────────────────────────────────────────
        self.editor.setTextMarginPercent(25)
        for act, val in [
            (self.margin_5_act, 5), (self.margin_10_act, 10),
            (self.margin_15_act, 15), (self.margin_20_act, 20),
            (self.margin_25_act, 25),
        ]:
            act.blockSignals(True)
            act.setChecked(val == 25)
            act.blockSignals(False)

        # ── 2. Line spacing ─────────────────────────────────────────────────
        self._line_spacing_preset = "double"
        self._apply_line_spacing_to_document(self._line_spacing_percent_for_preset("double"))
        self._update_line_spacing_menu("double")

        # ── 4. Status bar ────────────────────────────────────────────────────
        # Words: ON
        self._status_show_words = True
        self.words_label.setVisible(True)
        self.status_words_act.blockSignals(True)
        self.status_words_act.setChecked(True)
        self.status_words_act.blockSignals(False)

        # Sentences: OFF
        self._status_show_sentences = False
        self.sentences_label.setVisible(False)
        self.sentences_label.setText("")
        self.status_sentences_act.blockSignals(True)
        self.status_sentences_act.setChecked(False)
        self.status_sentences_act.blockSignals(False)

        # Chars: OFF
        self._status_show_chars = False
        self.chars_label.setVisible(False)
        self.chars_label.setText("")
        self.status_chars_act.blockSignals(True)
        self.status_chars_act.setChecked(False)
        self.status_chars_act.blockSignals(False)

        # Reading Time: OFF
        self._reading_time_enabled = False
        self.reading_time_label.setVisible(False)
        self.reading_time_label.setText("")

        # Cursor Line: OFF
        self._status_show_line = False
        self.line_label.setVisible(False)
        self.line_label.setText("")
        self.status_line_act.blockSignals(True)
        self.status_line_act.setChecked(False)
        self.status_line_act.blockSignals(False)

        # Cursor Column: OFF
        self._status_show_col = False
        self.col_label.setVisible(False)
        self.col_label.setText("")
        self.status_col_act.blockSignals(True)
        self.status_col_act.setChecked(False)
        self.status_col_act.blockSignals(False)

        # ── 5. Auto-save ─────────────────────────────────────────────────────
        self._autosave_interval_minutes = 2
        self._update_autosave_menu(2)
        self.autosave_timer.start(2 * 60 * 1000)
        self.autosave_enabled = True

        # ── 6. Word wrap ─────────────────────────────────────────────────────
        self.editor.setWordWrap(True)
        self.wrap_act.blockSignals(True)
        self.wrap_act.setChecked(True)
        self.wrap_act.blockSignals(False)

        # ── 7. Continue where you left off ───────────────────────────────────
        self._restore_last_session = False
        self.reopen_last_act.blockSignals(True)
        self.reopen_last_act.setChecked(False)
        self.reopen_last_act.blockSignals(False)

        # ── 8. Gutter line numbers ───────────────────────────────────────────
        self.editor.setLineNumbersVisible(False)
        self.line_numbers_act.blockSignals(True)
        self.line_numbers_act.setChecked(False)
        self.line_numbers_act.blockSignals(False)

        # ── 9. Auto-hide scrollbar ───────────────────────────────────────────
        self._auto_hide_scrollbar = True
        self.editor.setAutoHideScrollbar(True)
        self.auto_hide_scrollbar_act.blockSignals(True)
        self.auto_hide_scrollbar_act.setChecked(True)
        self.auto_hide_scrollbar_act.blockSignals(False)

        # ── 10. Partial word highlighting ────────────────────────────────────
        self._unicode_substring_highlight = False
        self.unicode_substring_highlight_act.blockSignals(True)
        self.unicode_substring_highlight_act.setChecked(False)
        self.unicode_substring_highlight_act.blockSignals(False)

        # ── 11. Appearance theme — Follow OS ────────────────────────────────────
        self._appearance_theme_mode = "follow_os"
        self._apply_theme_preferences()

        # ── 11b. Font — applied AFTER _apply_theme_preferences() so the palette
        #         repolish from app.setPalette() cannot reset the widget font.
        # macOS: try "Tamil MN" at 24 pt; fall back to size-only if absent.
        # Windows: try Nirmala UI at 24 pt; fall back to size-only.
        try:
            if sys.platform == "darwin":
                if QFontDatabase.hasFamily("Tamil MN"):
                    new_font = QFont("Tamil MN", 24)
                else:
                    new_font = QFont()
                    new_font.setPointSize(24)
            else:
                all_families = QFontDatabase.families()
                nirmala = next((f for f in all_families if f.lower() == "nirmala ui"), None)
                if nirmala:
                    new_font = QFont(nirmala, 24)
                else:
                    new_font = QFont()
                    new_font.setPointSize(24)
            new_font.setWeight(QFont.Weight.Normal)
            self.editor.setFont(new_font)
        except Exception:
            _fb = QFont()
            _fb.setPointSize(24)
            self.editor.setFont(_fb)

        # ── 12. One atomic JSON write ─────────────────────────────────────────
        self._save_preferences()

        # ── 12a. Rewrite a bad preset file with the fresh factory defaults ────
        # Done silently — no dialog, no interruption.
        if _writer_preset_bad and _writer_preset_bad_reason:
            self._write_preset_file(preset_path)

        # ── 13. Tamil Anjal typing layout ────────────────────────────────────
        # Done after the save so a layout-switch failure cannot corrupt JSON.
        if TAMIL_CHOICE:
            try:
                switch_to_tamil_anjal()
                self._current_layout = 1
            except Exception:
                pass   # Layout unavailable on this machine — silently skip.

        # Refresh word count display immediately.
        self._update_status_bar()
        if _writer_preset_bad and _writer_preset_bad_reason:
            self.status.showMessage(_writer_preset_bad_reason, 4000)
        else:
            self.status.showMessage("Writer (சொல்வெளி) Mode applied", 3000)

    def _apply_engineer_preset(self):
        """Apply the நுட்பர் (Techie) Mode preset.

        Settings applied:
          - Margins: 0 %
          - Line spacing: Single Line
          - Font: macOS — default Tamil script font at 14 pt
                  Windows — Nirmala UI at 14 pt (if available), else size only
          - Status bar: Words, Sentences, Chars, Reading Time, Line, Col — all ON
          - Auto-save: 2 minutes
          - Word wrap: ON
          - Continue where you left off: ON
          - Gutter line numbers: ON
          - Auto-hide scrollbar: OFF
          - Partial word highlighting: ON

        Everything is applied to the live UI immediately and persisted with a
        single atomic JSON write so the file is never left in a partial state.
        """
        # ── 0. Check for a saved user preset ─────────────────────────────────
        # Preset files are small JSON objects; anything larger than 512 KB is
        # treated as corrupt / malicious and silently ignored.
        _PRESET_MAX_BYTES = 512 * 1024
        preset_path = self._get_app_data_dir() / "techie_mode.json"
        _techie_preset_bad = False   # set True when the file must be rewritten
        _techie_preset_bad_reason = ""  # human-readable reason for the status bar
        if preset_path.exists():
            try:
                file_size = preset_path.stat().st_size
            except OSError:
                file_size = 0
            if file_size > _PRESET_MAX_BYTES:
                _techie_preset_bad = True
                _techie_preset_bad_reason = "Techie Mode preset was too large — reset to factory defaults"
            else:
                try:
                    preset_data = json.loads(preset_path.read_text(encoding="utf-8"))
                except Exception:
                    preset_data = None
                    _techie_preset_bad = True
                    _techie_preset_bad_reason = "Techie Mode preset was corrupt — reset to factory defaults"
                if not _techie_preset_bad:
                    if isinstance(preset_data, dict):
                        try:
                            # Preserve machine-local keys so applying a preset from
                            # another machine never opens a stale file path or
                            # resizes the window.
                            merged = {**preset_data}
                            for k in MACHINE_LOCAL_SETTINGS_KEYS:
                                if k in self._settings_cache:
                                    merged[k] = self._settings_cache[k]
                            self._apply_settings_dict(merged)
                            self._settings_cache = merged
                            _interval = self._autosave_interval_minutes
                            if _interval > 0:
                                self.autosave_timer.start(_interval * 60 * 1000)
                                self.autosave_enabled = True
                            else:
                                self.autosave_timer.stop()
                                self.autosave_enabled = False
                            self._save_preferences()
                            self._update_status_bar()
                            self.status.showMessage(
                                "Techie (\u0ba8\u0bc1\u0b9f\u0bcd\u0baa\u0bb0\u0bcd) Mode applied from your saved preset", 3000
                            )
                            return
                        except Exception:
                            # Preset could not be applied — fall through to factory defaults
                            # and rewrite the file so the next invocation is clean.
                            _techie_preset_bad = True
                            _techie_preset_bad_reason = "Techie Mode preset failed to apply — reset to factory defaults"
                    else:
                        _techie_preset_bad = True
                        _techie_preset_bad_reason = "Techie Mode preset was invalid — reset to factory defaults"
        # File missing, corrupt, oversized, or unapplyable — use factory defaults.

        # ── 1. Margins ──────────────────────────────────────────────────────
        self._set_text_margin_percent(0, save=False, show_status=False)

        # ── 2. Line spacing ─────────────────────────────────────────────────
        self._line_spacing_preset = "single_line"
        self._apply_line_spacing_to_document(
            self._line_spacing_percent_for_preset("single_line")
        )
        self._update_line_spacing_menu("single_line")

        # ── 4. Status bar — all counters ON ──────────────────────────────────
        # Words
        self._status_show_words = True
        self.words_label.setVisible(True)
        self.status_words_act.blockSignals(True)
        self.status_words_act.setChecked(True)
        self.status_words_act.blockSignals(False)

        # Sentences
        self._status_show_sentences = True
        self.sentences_label.setVisible(True)
        self.status_sentences_act.blockSignals(True)
        self.status_sentences_act.setChecked(True)
        self.status_sentences_act.blockSignals(False)

        # Chars
        self._status_show_chars = True
        self.chars_label.setVisible(True)
        self.status_chars_act.blockSignals(True)
        self.status_chars_act.setChecked(True)
        self.status_chars_act.blockSignals(False)

        # Reading Time
        self._reading_time_enabled = True
        self.reading_time_label.setVisible(True)

        # Cursor Line
        self._status_show_line = True
        self.line_label.setVisible(True)
        self.status_line_act.blockSignals(True)
        self.status_line_act.setChecked(True)
        self.status_line_act.blockSignals(False)

        # Cursor Column
        self._status_show_col = True
        self.col_label.setVisible(True)
        self.status_col_act.blockSignals(True)
        self.status_col_act.setChecked(True)
        self.status_col_act.blockSignals(False)

        # ── 5. Auto-save ─────────────────────────────────────────────────────
        self._autosave_interval_minutes = 2
        self._update_autosave_menu(2)
        self.autosave_timer.start(2 * 60 * 1000)
        self.autosave_enabled = True

        # ── 6. Word wrap ─────────────────────────────────────────────────────
        self.editor.setWordWrap(True)
        self.wrap_act.blockSignals(True)
        self.wrap_act.setChecked(True)
        self.wrap_act.blockSignals(False)

        # ── 7. Continue where you left off ───────────────────────────────────
        self._restore_last_session = True
        self.reopen_last_act.blockSignals(True)
        self.reopen_last_act.setChecked(True)
        self.reopen_last_act.blockSignals(False)

        # ── 8. Gutter line numbers ───────────────────────────────────────────
        self.editor.setLineNumbersVisible(True)
        self.line_numbers_act.blockSignals(True)
        self.line_numbers_act.setChecked(True)
        self.line_numbers_act.blockSignals(False)

        # ── 9. Auto-hide scrollbar ───────────────────────────────────────────
        self._auto_hide_scrollbar = False
        self.editor.setAutoHideScrollbar(False)
        self.auto_hide_scrollbar_act.blockSignals(True)
        self.auto_hide_scrollbar_act.setChecked(False)
        self.auto_hide_scrollbar_act.blockSignals(False)

        # ── 10. Partial word highlighting ────────────────────────────────────
        self._unicode_substring_highlight = True
        self.unicode_substring_highlight_act.blockSignals(True)
        self.unicode_substring_highlight_act.setChecked(True)
        self.unicode_substring_highlight_act.blockSignals(False)

        # ── 11. Appearance theme — Follow OS ────────────────────────────────────
        self._appearance_theme_mode = "follow_os"
        self._apply_theme_preferences()

        # ── 11b. Font — applied AFTER _apply_theme_preferences() so the palette
        #         repolish from app.setPalette() cannot reset the widget font.
        # macOS: try "Tamil Sangam MN" at 14 pt; fall back to size-only if absent.
        # Windows: try Nirmala UI at 14 pt; fall back to size-only.
        try:
            if sys.platform == "darwin":
                if QFontDatabase.hasFamily("Tamil Sangam MN"):
                    new_font = QFont("Tamil Sangam MN", 14)
                else:
                    new_font = QFont()
                    new_font.setPointSize(14)
            else:
                all_families = QFontDatabase.families()
                nirmala = next((f for f in all_families if f.lower() == "nirmala ui"), None)
                if nirmala:
                    new_font = QFont(nirmala, 14)
                else:
                    new_font = QFont()
                    new_font.setPointSize(14)
            new_font.setWeight(QFont.Weight.Normal)
            self.editor.setFont(new_font)
        except Exception:
            _fb = QFont()
            _fb.setPointSize(14)
            self.editor.setFont(_fb)

        # ── 12. One atomic JSON write ─────────────────────────────────────────
        self._save_preferences()

        # ── 12a. Rewrite a bad preset file with the fresh factory defaults ────
        # Done silently — no dialog, no interruption.
        if _techie_preset_bad and _techie_preset_bad_reason:
            self._write_preset_file(preset_path)

        # Refresh status bar display immediately.
        self._update_status_bar()
        if _techie_preset_bad and _techie_preset_bad_reason:
            self.status.showMessage(_techie_preset_bad_reason, 4000)
        else:
            self.status.showMessage("Techie (நுட்பர்) Mode applied", 3000)

    def change_font(self):
        current_font = self.editor.font()
        # Use a QFontDialog instance instead of the static getFont() so we can:
        #   1. Force Qt's own cross-platform dialog on macOS (DontUseNativeDialog)
        #      — the native NSFontPanel does not reliably pre-select the font we pass.
        #   2. Apply our theme stylesheet so the dialog is readable in dark mode.
        dlg = QFontDialog(current_font, self)
        dlg.setWindowTitle("Choose Font")
        if sys.platform == "darwin":
            dlg.setOptions(QFontDialog.FontDialogOption.DontUseNativeDialog)
        dlg.setStyleSheet(self._make_dialog_stylesheet())
        if dlg.exec():
            font = dlg.selectedFont()
            self.editor.setFont(font)
            self._save_preferences()
            self.status.showMessage(f"Font: {font.family()} {font.pointSize()}pt", 1500)

    # Keys that are machine-local and must not be stored in portable preset files.
    # reopen_last_file_on_launch is intentionally kept — it is a per-mode preference.
    # Single definition shared by preset export, preset application and repair —
    # see MACHINE_LOCAL_SETTINGS_KEYS at module level.
    _PRESET_MACHINE_LOCAL_KEYS: frozenset = MACHINE_LOCAL_SETTINGS_KEYS

    def _portable_preset_data(self) -> dict:
        """Current settings with machine-local keys removed, ready to write as a preset.

        One serializer for normal Save-as-preset and for silent repair of a corrupt
        preset file.  Repair used to dump the whole settings cache, which put back
        exactly the keys normal export deliberately strips — so a repaired preset
        could carry another machine's window size and last-opened path.
        """
        return {k: v for k, v in self._settings_cache.items()
                if k not in self._PRESET_MACHINE_LOCAL_KEYS}

    def _write_preset_file(self, preset_path: Path) -> bool:
        """Write the portable preset atomically.  Returns True on success."""
        try:
            _atomic_write_text(
                preset_path,
                json.dumps(self._portable_preset_data(), indent=2, ensure_ascii=False),
            )
            return True
        except OSError:
            return False

    def _save_as_solveli_preset(self):
        """Save the current configuration to writer_mode.json in the app data folder.

        Loaded automatically the next time the user selects Help \u2192 Writer Mode,
        replacing the built-in defaults.  Off the sandbox that folder is
        ~/Documents/Neight/ and the file outlives the app; in the Mac App
        Store build it is Application Support inside the container, so it does
        *not* survive deleting the app -- _get_app_data_dir explains why.  The
        dialog below shows the resolved path either way, so what the user is
        told is true on their machine.
        """
        docs = self._get_app_data_dir()
        preset_path = docs / "writer_mode.json"
        reply = QMessageBox.question(
            self,
            "Save Writer Mode Preset",
            "This will overwrite the Writer Mode preset with your current "
            "settings:\n\n"
            f"{preset_path}\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        # Flush the latest in-memory state to disk and update _settings_cache.
        self._save_preferences()
        if self._write_preset_file(preset_path):
            self.status.showMessage(
                f"Writer Mode preset saved \u2192 {preset_path}", 4000
            )
        else:
            QMessageBox.critical(
                self,
                "Save Failed",
                f"Could not write the preset file.\n\n{preset_path}",
            )

    def _save_as_engineer_preset(self):
        """Save the current configuration to techie_mode.json in the app data folder.

        Loaded automatically the next time the user selects Help \u2192 Techie Mode,
        replacing the built-in defaults.  Off the sandbox that folder is
        ~/Documents/Neight/ and the file outlives the app; in the Mac App
        Store build it is Application Support inside the container, so it does
        *not* survive deleting the app -- _get_app_data_dir explains why.  The
        dialog below shows the resolved path either way, so what the user is
        told is true on their machine.
        """
        docs = self._get_app_data_dir()
        preset_path = docs / "techie_mode.json"
        reply = QMessageBox.question(
            self,
            "Save Techie Mode Preset",
            "This will overwrite the Techie Mode preset with your current "
            "settings:\n\n"
            f"{preset_path}\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self._save_preferences()
        if self._write_preset_file(preset_path):
            self.status.showMessage(
                f"Techie Mode preset saved \u2192 {preset_path}", 4000
            )
        else:
            QMessageBox.critical(
                self,
                "Save Failed",
                f"Could not write the preset file.\n\n{preset_path}",
            )

    def _toggle_unicode_substring_highlight(self, enabled: bool):
        self._unicode_substring_highlight = bool(enabled)
        self._save_preferences()

    def _toggle_word_index(self, enabled: bool):
        self._word_index_enabled = bool(enabled)
        self.editor.setWordIndexAdaptiveDensity(getattr(self, '_word_index_adaptive_density', True))
        self.editor.setWordIndexVisible(self._word_index_enabled)
        self._save_preferences()

    def _toggle_word_index_from_status_label(self):
        self.word_index_act.toggle()

    def _toggle_wrap(self, enabled: bool):
        self.editor.setWordWrap(bool(enabled))
        self._save_preferences()

    def _toggle_line_numbers(self, enabled: bool):
        self.editor.setLineNumbersVisible(bool(enabled))
        self._save_preferences()

    def _toggle_auto_hide_scrollbar(self, enabled: bool):
        self._auto_hide_scrollbar = bool(enabled)
        self.editor.setAutoHideScrollbar(self._auto_hide_scrollbar)
        self._save_preferences()

    def _set_line_spacing_preset(self, preset: str, *, save: bool = True, show_status: bool = True):
        key = self._normalize_line_spacing_preset(preset)
        self._line_spacing_preset = key
        self._apply_line_spacing_to_document(self._line_spacing_percent_for_preset(key))
        self._update_line_spacing_menu(key)
        if save:
            self._save_preferences()
        if show_status:
            pretty = {
                "condensed": "Condensed",
                "single_line": "Single Line",
                "one_half_lines": "1.5 Lines",
                "double": "Double",
                "triple": "Triple",
            }.get(key, "Single Line")
            self.status.showMessage(f"Line spacing: {pretty}", 1800)

    def _apply_line_spacing_to_document(self, line_height_percent: int):
        try:
            percent = float(max(50, min(300, int(line_height_percent))))
        except Exception:
            percent = 100.0
        self.editor.setLineSpacingPercent(percent)

    def _update_line_spacing_menu(self, preset: str):
        key = self._normalize_line_spacing_preset(preset)
        self.line_spacing_condensed_act.setChecked(key == "condensed")
        self.line_spacing_single_act.setChecked(key == "single_line")
        self.line_spacing_one_half_act.setChecked(key == "one_half_lines")
        self.line_spacing_double_act.setChecked(key == "double")
        self.line_spacing_triple_act.setChecked(key == "triple")

    def _set_text_margin_percent(self, percent: int, *, save: bool = True, show_status: bool = True):
        allowed = {0, 5, 10, 15, 20, 25}
        try:
            value = int(percent)
        except Exception:
            value = 0
        if value not in allowed:
            value = 0

        self.editor.setTextMarginPercent(value)

        self.margin_5_act.setChecked(value == 5)
        self.margin_10_act.setChecked(value == 10)
        self.margin_15_act.setChecked(value == 15)
        self.margin_20_act.setChecked(value == 20)
        self.margin_25_act.setChecked(value == 25)

        if show_status:
            if value == 0:
                self.status.showMessage("Margins reset", 2000)
            else:
                self.status.showMessage(f"Margins set to {value}%", 2000)

        if save:
            self._save_preferences()

    def _update_default_directory(self, directory: Path | str):
        if directory is None:
            return
        try:
            candidate = Path(directory)
        except Exception:
            return
        if candidate.is_file():
            candidate = candidate.parent
        try:
            candidate = candidate.expanduser()
        except Exception:
            pass
        # A container path here would come from Qt handing back a
        # container-relative location, never from a deliberate choice; storing
        # it would make the next panel open somewhere the user cannot see.
        if _macos_is_sandboxed() and _is_container_path(candidate):
            return
        if getattr(self, "default_directory", None) is not None:
            if str(candidate) == str(self.default_directory):
                self.default_directory = candidate
                return
        self.default_directory = candidate
        self._save_preferences()

    def _set_autosave_interval(self, minutes: int):
        self._autosave_interval_minutes = minutes
        # _save_preferences already writes autosave_interval, and does it through
        # the locked key-level merge.  The previous whole-cache write here could
        # revert a font or margin another window had just changed.
        self._save_preferences()
        self._update_autosave_menu(minutes)
        
        if minutes > 0:
            self.autosave_timer.start(minutes * 60 * 1000)
            self.autosave_enabled = True
            self.status.showMessage(f"Auto-save enabled ({minutes} min)", 2000)
        else:
            self._stop_autosave()
            self.status.showMessage("Auto-save disabled", 2000)

    def _update_autosave_menu(self, minutes: int):
        self.autosave_disabled_act.setChecked(minutes == 0)
        self.autosave_2min_act.setChecked(minutes == 2)
        self.autosave_5min_act.setChecked(minutes == 5)
        self.autosave_15min_act.setChecked(minutes == 15)
        self.autosave_30min_act.setChecked(minutes == 30)

    def _search_web_shortcut(self):
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            text = cursor.selectedText()
        else:
            cursor.select(QTextCursor.WordUnderCursor)
            text = cursor.selectedText()
        
        cleaned = CodeEditor._normalize_search_text(text)
        if cleaned:
            self.launch_web_search(cleaned)
        else:
            self.status.showMessage("No text selected for search", 1500)

    def launch_web_search(self, query: str):
        cleaned = CodeEditor._normalize_search_text(query)
        if not cleaned:
            self.status.showMessage("No text selected for search", 1500)
            return

        url = f"{self._google_search_url_prefix}{quote_plus(cleaned)}"
        try:
            import webbrowser
            webbrowser.open(url)
            self.status.showMessage(f'Google search: "{cleaned}"', 2000)
        except Exception as exc:
            QMessageBox.warning(self, "Search Failed", f"Could not launch browser:\n{exc}")

    def launch_sorkuvai_search(self, query: str):
        cleaned = CodeEditor._normalize_search_text(query)
        if not cleaned:
            self.status.showMessage("No word selected for Sorkuvai search", 1500)
            return

        # Sorkuvai works with URL-encoded UTF-8 query text.
        url = f"{self._sorkuvai_search_url_prefix}{quote_plus(cleaned)}"
        try:
            import webbrowser
            webbrowser.open(url)
            self.status.showMessage(f'Sorkuvai search: "{cleaned}"', 2000)
        except Exception as exc:
            QMessageBox.warning(self, "Search Failed", f"Could not launch browser:\n{exc}")

    def _normalize_unicode_text(self):
        cursor = self.editor.textCursor()
        has_selection = cursor.hasSelection()

        if has_selection:
            original = cursor.selectedText().replace("\u2029", "\n")
        else:
            original = self.editor.documentText()

        normalized = unicodedata.normalize("NFC", original)
        if normalized == original:
            self.status.showMessage("Unicode text is already normalized (NFC)", 2000)
            return

        if has_selection:
            cursor.beginEditBlock()
            cursor.insertText(normalized)
            cursor.endEditBlock()
            self.status.showMessage("Normalized selected text to Unicode NFC", 2000)
            return

        restore_cursor = self.editor.textCursor().position()
        update_cursor = self.editor.textCursor()
        update_cursor.beginEditBlock()
        update_cursor.select(QTextCursor.Document)
        update_cursor.insertText(normalized)
        update_cursor.endEditBlock()

        restore_cursor = min(restore_cursor, len(normalized))
        final_cursor = self.editor.textCursor()
        final_cursor.setPosition(restore_cursor)
        self.editor.setTextCursor(final_cursor)
        self.status.showMessage("Normalized document text to Unicode NFC", 2000)

    MIN_FONT_POINT_SIZE = 6
    MAX_FONT_POINT_SIZE = 100

    def _change_font_size(self, step: int):
        """Nudge the font size by one step (Ctrl +/-)."""
        self._apply_font_size_delta(step)

    def _apply_font_size_delta(self, steps: int):
        """Apply a whole zoom gesture as a single font-size change.

        A large wheel or trackpad delta used to be applied one point at a time in
        a loop, and every iteration re-laid out the document, rebuilt the
        overlays and wrote settings.json.  One clamped target size, applied once,
        does the same job for a fraction of the work.
        """
        if not steps:
            return
        font = self.editor.font()
        current_size = font.pointSize()
        if current_size <= 0:
            current_size = 12

        new_size = max(self.MIN_FONT_POINT_SIZE,
                       min(self.MAX_FONT_POINT_SIZE, current_size + steps))
        if new_size == current_size:
            self.status.showMessage("Font size limit reached", 1500)
            return

        font.setPointSize(new_size)
        self.editor.setFont(font)
        # The preview embeds the editor font in its CSS, so zooming must reflow it.
        if getattr(self, '_markdown_preview_visible', False):
            self._schedule_preview_refresh()
        # Persist once the gesture goes quiet rather than on every step — a fast
        # scroll otherwise produced a settings write per point of size change.
        self._font_size_save_timer.start()
        self.status.showMessage(f"Font size: {new_size}pt", 1500)

    # --- Helpers ---
    def _ask_about_pending_save(self) -> bool:
        """The text has not reached its file, and the document is going away.

        Returns whether it is all right to proceed.  One more attempt is made
        before anything is shown: the usual cause is a permission Neight can
        recover by itself, and in that case the right dialog is no dialog.

        _maybe_save_changes is reached from closing a window, from File > New
        and from File > Open, and what is about to happen differs -- so the
        wording and the button do too.  Telling someone that "closing this
        window" stops the retry when they pressed Ctrl+N is the kind of
        mismatch that makes a person distrust the rest of a dialog.
        """
        if self.saver.flush():
            self.status.showMessage("Saved", 2000)
            return True
        closing = self._pending_save_context == "close"
        copy = self.saver.pending_copy()
        kept = f"\n\nA copy of your text is kept here:\n{copy}" if copy else ""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Not Saved Yet")
        box.setText(
            f"Your changes have not reached this file:\n{self.current_path}\n\n"
            f"{self.saver.pending_error()}{kept}\n\n"
            + ("Neight has been retrying in the background. Closing this "
               "window stops that."
               if closing else
               "Neight has been retrying in the background. Replacing this "
               "document stops that.")
        )
        save_elsewhere = box.addButton("Save As…", QMessageBox.AcceptRole)
        proceed = box.addButton(
            "Close Anyway" if closing else "Discard and Continue",
            QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(save_elsewhere)
        box.exec()
        clicked = box.clickedButton()
        if clicked is save_elsewhere:
            return self.save_file_as()
        return clicked is proceed

    def _maybe_save_changes(self, context: str = "close") -> bool:
        self._pending_save_context = context
        if not self.editor.document().isModified() and not self.saver.has_pending():
            return True
        # A write that has not landed is the one thing worth a dialog, and this
        # is the moment: the window is about to go, and with it the retry that
        # would have carried the text.  Everywhere else this condition is
        # reported quietly -- see _on_save_deferred for why.
        if self.saver.has_pending():
            return self._ask_about_pending_save()
        # An untitled document with no text has nothing to save, whatever the
        # modified flag says — a stray flag from setting up the editor, or the
        # user typing and then deleting it all again.  Prompting here offers a
        # save that would only ever produce an empty file.  A document with a
        # path is different: emptying it is a real edit worth keeping.
        if self.current_path is None and not self.editor.documentText().strip():
            return True
        ret = QMessageBox.question(
            self,
            "Unsaved Changes",
            "The document has unsaved changes. Do you want to save them?",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            QMessageBox.Yes,
        )
        if ret == QMessageBox.Cancel:
            return False
        if ret == QMessageBox.Yes:
            if self.save_file():
                return True
            # The save did not reach the disk.  If it was queued rather than
            # rejected outright, silently refusing to close would be the worst
            # of both worlds -- the window simply would not go, with nothing
            # said -- so ask the question the queue exists to defer.
            if self.saver.has_pending():
                return self._ask_about_pending_save()
            return False
        return True

    def _update_title(self, *_):
        name = "Untitled" if self.current_path is None else QFileInfo(self.current_path).fileName()
        modified = "*" if self.editor.document().isModified() else ""
        # The "already open" dialog is gone in a second; this is not.  Without
        # it the one window that is not auto-saving looks exactly like the one
        # that is.
        shared = "" if self._holds_document_lock() else " (open in another window)"
        # A queued write is the one state the asterisk cannot express: the
        # document is modified *and* the file is not receiving it yet.  Said in
        # the title because the status bar message expires and this does not --
        # it is how someone who looked away knows before they close the window.
        pending = " (not saved yet)" if getattr(self, "saver", None) is not None \
            and self.saver.has_pending() else ""
        self.setWindowTitle(f"{name}{modified}{pending}{shared} - Neight")

    def _on_preview_splitter_moved(self, _pos: int, _index: int) -> None:
        """Remember a divider the user dragged, and persist it when they settle."""
        if not self._markdown_preview_visible:
            return
        sizes = self.editor_splitter.sizes()
        if len(sizes) == 2 and all(s > 0 for s in sizes):
            self._preview_split_sizes = sizes
            # Reuse the zoom debounce timer's idea of "gesture finished" — one
            # settings write per drag rather than one per pixel of movement.
            self._font_size_save_timer.start()

    def _on_text_changed(self):
        self._schedule_status_update()
        self._schedule_preview_refresh()
        # Invalidate the same-word cache so a post-edit highlight scan always runs.
        self._current_highlight_word = None
        # Route through the 80 ms timer rather than scanning inline.  A direct
        # call here meant every keystroke could run a whole-document doc.find()
        # loop (up to _HIGHLIGHT_MATCH_LIMIT matches), bypassing the debounce that
        # selection changes already use.  When there is nothing to highlight,
        # clear immediately and cancel any pending scan — that path is O(1).
        cursor = self.editor.textCursor()
        if not cursor.hasSelection():
            self._word_highlight_timer.stop()
            self._clear_word_highlights()
            self._update_word_match_status(None, 0)
            return
        self._schedule_word_highlight_update()

    def _schedule_status_update(self):
        # 250 ms is imperceptible after keyup but collapses rapid-fire bursts
        # from 10+ toPlainText() calls/sec down to ≤4.
        self._status_update_timer.start(250)

    def _schedule_word_highlight_update(self):
        self._word_highlight_timer.start()

    def _toggle_status_item(self, item: str, visible: bool):
        """Show/hide an individual status bar counter and persist the change."""
        attr_map = {
            "words":     ("_status_show_words",     self.words_label),
            "sentences": ("_status_show_sentences", self.sentences_label),
            "chars":     ("_status_show_chars",     self.chars_label),
            "line":      ("_status_show_line",      self.line_label),
            "col":       ("_status_show_col",       self.col_label),
        }
        if item not in attr_map:
            return
        attr, widget = attr_map[item]
        setattr(self, attr, bool(visible))
        widget.setVisible(bool(visible))
        if not visible:
            widget.setText("")
        else:
            # Refresh content immediately so label isn't blank after re-enabling
            self._update_status_bar()
        self._save_preferences()

    def _update_cursor_position_status(self):
        cursor = self.editor.textCursor()
        line = cursor.blockNumber() + 1
        col = cursor.positionInBlock() + 1
        if getattr(self, "_status_show_line", True):
            self.line_label.setText(f"Ln {line}")
        if getattr(self, "_status_show_col", True):
            self.col_label.setText(f"Col {col}")

    def _clear_word_highlight_on_blur(self):
        self._clear_word_highlights()
        self._update_word_match_status(None, 0)

    def _clear_word_highlight_on_navigation(self):
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            return
        self._clear_word_highlights()
        self._update_word_match_status(None, 0)

    @staticmethod
    def _is_single_word(text: str) -> bool:
        if not text:
            return False
        return not re.search(r"\s", text)

    def _update_word_highlights(self):
        # Highlight all occurrences of the selected word; clear when selection disappears
        cursor = self.editor.textCursor()
        if not cursor.hasSelection():
            self._clear_word_highlights()
            self._update_word_match_status(None, 0)
            return

        selected = self._normalize_selected_text(cursor.selectedText())
        if not self._is_single_word(selected):
            self._clear_word_highlights()
            self._update_word_match_status(None, 0)
            return

        # Same word already highlighted — skip the full-document scan.
        if selected == self._current_highlight_word:
            return

        self._clear_word_highlights()
        count = self._apply_word_highlights(selected)
        self._update_word_match_status(selected, count)

    _HIGHLIGHT_MATCH_LIMIT = 1000

    def _apply_word_highlights(self, word: str) -> int:
        doc = self.editor.document()
        search_cursor = QTextCursor(doc)
        matches = []
        flags = QTextDocument.FindFlags() if getattr(self, '_unicode_substring_highlight', False) else QTextDocument.FindWholeWords
        capped = False

        while True:
            match_cursor = doc.find(word, search_cursor, flags)
            if match_cursor.isNull():
                break

            selection = QTextEdit.ExtraSelection()
            selection.cursor = match_cursor
            fmt = selection.format
            fmt.setBackground(QColor("yellow"))
            selection.format = fmt
            matches.append(selection)

            if len(matches) >= self._HIGHLIGHT_MATCH_LIMIT:
                capped = True
                break

            search_cursor = QTextCursor(match_cursor)
            search_cursor.setPosition(match_cursor.selectionEnd())

        base_extras = list(self.editor.extraSelections())
        merged = base_extras + matches
        self.editor.setExtraSelections(merged)

        self._base_extra_selections = base_extras
        self._word_highlight_selections = matches
        self._current_highlight_word = word
        self._word_highlight_capped = capped
        return len(matches)

    def _clear_word_highlights(self):
        if not self._word_highlight_selections and not self._current_highlight_word:
            return
        self.editor.setExtraSelections(self._base_extra_selections)
        self._word_highlight_selections = []
        self._current_highlight_word = None
        self._base_extra_selections = []

    def _update_word_match_status(self, active_word: Optional[str], count: int):
        if active_word is None:
            self.word_match_label.setText("")
            return
        if getattr(self, '_word_highlight_capped', False):
            self.word_match_label.setText(f"Matches: {count}+")
            self.status.showMessage(f"Only first {count:,} matches are shown", 4000)
        else:
            self.word_match_label.setText(f"Matches: {count}")

    @staticmethod
    def _classify_word_script(word: str) -> str:
        return _classify_word_script_cached(word)

    @staticmethod
    def _count_sentences(text: str) -> int:
        if not text or not text.strip():
            return 0

        chunks = re.split(r"[.!?\u0964\u0965\u3002\uff01\uff1f\u061f]+", text)
        return sum(1 for chunk in chunks if re.search(r"\S", chunk))

    @staticmethod
    def _is_word_char(ch: str) -> bool:
        return _is_word_char_cached(ch)

    @classmethod
    def _extract_word_spans(cls, text: str) -> list[tuple[int, int]]:
        if not text:
            return []

        spans = []
        current_start = None
        connector_chars = {"'", "’", "-", "‐"}
        length = len(text)
        # Bound locally: this runs once per character of the document, so the
        # staticmethod attribute lookup is not free at that scale.
        is_word_char = _is_word_char_cached

        for idx, ch in enumerate(text):
            if is_word_char(ch):
                if current_start is None:
                    current_start = idx
                continue

            if (
                ch in connector_chars
                and current_start is not None
                and idx + 1 < length
                and is_word_char(text[idx + 1])
            ):
                continue

            if current_start is not None:
                spans.append((current_start, idx))
                current_start = None

        if current_start is not None:
            spans.append((current_start, length))

        return spans

    @classmethod
    def _extract_word_tokens(cls, text: str) -> list[str]:
        return [text[start:end] for start, end in cls._extract_word_spans(text)]

    def _reading_time_body(self, tokens: list[str]) -> str:
        """The reading-time estimate without its label prefix.

        Returns e.g. "2 min | Ta 28% En 72%".  Pure: the caller adds "Read: " or
        "Read (sel): ".  Keeping the prefix out matters because Ctrl+A points
        _sel_counts at the *same dict* as _doc_counts, so a cached string that
        already carried a prefix would render the wrong one.

        Classifying every token walks every character, so this result is cached
        by _count_text rather than recomputed on each render.
        """
        if not tokens:
            return "<1 min"

        tamil_words = 0
        english_words = 0
        other_words = 0
        # Bound locally: this runs once per token of the document.
        classify = _classify_word_script_cached
        for token in tokens:
            script = classify(token)
            if script == "tamil":
                tamil_words += 1
            elif script == "english":
                english_words += 1
            else:
                other_words += 1

        tamil_wpm = max(1, self._normalize_reading_speed(getattr(self, "_tamil_reading_wpm", 150), 150))
        english_wpm = max(1, self._normalize_reading_speed(getattr(self, "_english_reading_wpm", 250), 250))
        other_wpm = 180

        weighted_minutes = (
            (tamil_words / tamil_wpm) +
            (english_words / english_wpm) +
            (other_words / other_wpm)
        )
        total_words = max(1, len(tokens))
        tamil_pct = int(round((tamil_words * 100.0) / total_words))
        english_pct = int(round((english_words * 100.0) / total_words))

        if weighted_minutes < 1.0:
            estimate = "<1"
        else:
            estimate = str(int(math.ceil(weighted_minutes)))

        return f"{estimate} min | Ta {tamil_pct}% En {english_pct}%"

    def _status_counter_flags(self):
        """(words, sentences, chars, reading_time) visibility, in render order."""
        return (
            getattr(self, "_status_show_words", True),
            getattr(self, "_status_show_sentences", True),
            getattr(self, "_status_show_chars", True),
            getattr(self, "_reading_time_enabled", False),
        )

    def _count_text(self, text: str, flags) -> dict:
        """Count `text` for whichever counters are visible.

        A hidden counter is never computed, so its key is absent from the
        result.  Callers must therefore read with .get().

        Everything stored here is a *finished* value -- an int, or the rendered
        reading-time string.  The token list is deliberately not kept: it is
        both large (~6.7 MB on a 730 KB document) and, if kept, tempts callers
        into reclassifying it on every repaint.
        """
        show_words, show_sentences, show_chars, reading_time = flags
        counts = {}
        need_tokens = show_words or reading_time
        tokens = self._extract_word_tokens(text) if need_tokens else []
        if show_words:
            counts["words"] = len(tokens)
        if show_sentences:
            counts["sentences"] = self._count_sentences(text)
        if show_chars:
            counts["chars"] = len(text)
        if reading_time:
            counts["reading"] = self._reading_time_body(tokens)
        return counts

    # Reserved widths for the counters, narrow and wide.  Sized to the widest
    # content each state can hold, so the numbers never jitter as they grow.
    _COUNTER_WIDTHS = {
        False: ("Words: 000000", "Sentences: 00000", "Chars: 0000000",
                "Read: 000 min | Ta 100% En 100%"),
        True:  ("Words: 000000 of 000000", "Sentences: 00000 of 00000",
                "Chars: 0000000 of 0000000", "Read (sel): 000 min | Ta 100% En 100%"),
    }

    def _apply_counter_widths(self, wide: bool) -> None:
        """Reserve counter widths for the selected or unselected state.

        Reserving the "N of Total" width unconditionally would cost ~230 px of
        status bar even with nothing selected, which pushed the smallest usable
        window from 928 px to 1159 px with every counter enabled -- enough to
        clip the keyboard-layout label on a half-screen window.  Widening only
        while a selection is live keeps the narrow case exactly as it was.

        There are only two states and they are each fixed, so the labels shift
        once when a selection appears and once when it goes -- never while the
        numbers themselves change.
        """
        if self._counter_widths_wide == wide:
            return
        self._counter_widths_wide = wide
        fm = self.fontMetrics()
        for label, sample in zip(
            (self.words_label, self.sentences_label, self.chars_label,
             self.reading_time_label),
            self._COUNTER_WIDTHS[wide],
        ):
            label.setMinimumWidth(fm.horizontalAdvance(sample))

    def _render_counter_labels(self):
        """Paint the counters from the cached document and selection counts.

        With a selection live each counter reads "N of Total"; without one it
        reads exactly as it always has.  Either way a hidden counter is left
        untouched, so the show/hide preferences stay authoritative.
        """
        show_words, show_sentences, show_chars, reading_time = self._status_counter_flags()
        doc = self._doc_counts or {}
        sel = self._sel_counts
        self._apply_counter_widths(sel is not None)

        def _text(label: str, key: str) -> str:
            total = doc.get(key, 0)
            if sel is None:
                return f"{label}: {total}"
            return f"{label}: {sel.get(key, 0)} of {total}"

        if show_words:
            self.words_label.setText(_text("Words", "words"))
        if show_sentences:
            self.sentences_label.setText(_text("Sentences", "sentences"))
        if show_chars:
            self.chars_label.setText(_text("Chars", "chars"))

        if reading_time:
            source = sel if sel is not None else doc
            # "N of Total" makes no sense for a duration, so the reading time
            # marks itself instead.  The marker sits on the label rather than
            # after the estimate, where it would look like it qualified only
            # the trailing Ta/En percentages.
            prefix = "Read (sel)" if sel is not None else "Read"
            self.reading_time_label.setText(
                f"{prefix}: {source.get('reading', '<1 min')}"
            )
        else:
            self.reading_time_label.setText("")

    def _update_status_bar(self):
        flags = self._status_counter_flags()
        # Skip the O(n) toPlainText() copy entirely when nothing needs the document text.
        if not any(flags):
            self._doc_counts = None
            self._doc_counts_flags = None
            self._doc_revision = None
            self._sel_counts = None
            self._update_cursor_position_status()
            return
        # Counting the document is the expensive part of this method, so skip it
        # when nothing it depends on has moved.  The flags are part of the guard
        # as well as the revision: switching a counter on needs a recount even
        # though the text is identical.
        revision = self.editor.document().revision()
        if (self._doc_counts is None
                or self._doc_revision != revision
                or self._doc_counts_flags != flags):
            self._doc_counts = self._count_text(self.editor.toPlainText(), flags)
            self._doc_counts_flags = flags
            self._doc_revision = revision
        # Keep the selection in step with what was just counted.  Both a counter
        # switched on mid-selection and an edit made with text still selected
        # would otherwise leave _sel_counts missing a key or describing text
        # that has changed.
        if self._sel_counts is not None:
            self._recount_selection(flags)
        self._render_counter_labels()
        self._update_cursor_position_status()

    def _on_selection_changed_counts(self):
        """Selection counts appear on a delay, but vanish immediately.

        Deferring the *appearance* keeps transient selections — a double-click
        the user immediately abandons, a drag in progress — off the status bar
        entirely.  Deferring the *disappearance* would be worse than useless:
        the numbers on screen would describe a selection that no longer exists,
        which reads as a bug rather than as polish.  Clearing really is free:
        it re-renders finished numbers, counting nothing.
        """
        if self.editor.textCursor().hasSelection():
            self._selection_count_timer.start()
            return
        self._selection_count_timer.stop()
        if self._sel_counts is not None:
            self._sel_counts = None
            self._render_counter_labels()

    def _selection_is_whole_document(self) -> bool:
        """True when the selection spans the entire document.

        Compared through the cursor rather than by measuring the selected text,
        so this stays O(1) instead of pulling a second copy of the document.
        """
        cursor = self.editor.textCursor()
        if not cursor.hasSelection():
            return False
        # characterCount() includes the trailing block separator.
        return (cursor.selectionStart() == 0
                and cursor.selectionEnd() >= self.editor.document().characterCount() - 1)

    def _recount_selection(self, flags) -> None:
        """Recount the live selection under `flags`; assumes _doc_counts is current."""
        # Ctrl+A is both the most common large selection and the one case where
        # counting is pure waste: the answers are the document's by definition.
        if self._selection_is_whole_document():
            self._sel_counts = self._doc_counts
            return
        selected = self._get_selected_text()
        self._sel_counts = self._count_text(selected, flags) if selected else None

    def _update_selection_counts(self):
        """Count the current selection and repaint.  Runs on the 250 ms timer."""
        flags = self._status_counter_flags()
        if not any(flags):
            return
        # A selection can settle before any status tick has run, or under flags
        # the cached counts were not taken with.
        revision = self.editor.document().revision()
        if (self._doc_counts is None
                or self._doc_revision != revision
                or self._doc_counts_flags != flags):
            self._doc_counts = self._count_text(self.editor.toPlainText(), flags)
            self._doc_counts_flags = flags
            self._doc_revision = revision
        self._recount_selection(flags)
        self._render_counter_labels()

    # Confirm close with save prompt and persist settings
    def closeEvent(self, event):
        if self._maybe_save_changes():
            self._release_document_lock()
            self._clear_reopen_marker()
            # Release the scoped access this window was holding.  Qt would drop
            # it when the process exits anyway, but a window closed inside a
            # still-running app (New Window spawns processes, Finder reuses the
            # main one) should not leave a handle open on a file it no longer
            # shows.
            _sandbox_grants.unpin_all()
            self._clear_recovery_file()
            if not getattr(self, '_settings_reset_pending', False):
                self._save_preferences()
            event.accept()
        else:
            event.ignore()


class NeightApplication(QApplication):
    """QApplication subclass that handles macOS QFileOpenEvent (Apple Events / 'Open With')."""

    def __init__(self, argv):
        super().__init__(argv)
        self._pending_file_open: Optional[str] = None
        self._main_window = None  # Set to Notepad instance after window creation

    def event(self, event):
        if event.type() == QEvent.Type.FileOpen:
            path = event.file()
            if path:
                if self._main_window is not None:
                    # Post-startup: a file was opened while the app is already running.
                    win = self._main_window
                    if win._maybe_save_changes("open"):
                        win._open_file_path(path)
                else:
                    # Pre-startup: buffer so main() can pass it as initial_file.
                    self._pending_file_open = path
            return True
        return super().event(event)


def main():
    # Suppress Qt font-database warnings about missing OpenType support for certain
    # scripts (e.g. script 16 = Tamil on macOS with .AppleSystemUIFont).  Must be
    # set before QApplication is constructed.
    os.environ.setdefault("QT_LOGGING_RULES", "qt.text.font.db=false")

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("venkatarangan.neight")
        except Exception:
            pass

    app = NeightApplication(sys.argv)

    # On macOS, 'Open With' delivers the file via a QFileOpenEvent (Apple Event)
    # rather than sys.argv. Flush pending events now so any such event is captured
    # in app._pending_file_open before we decide on initial_file.
    if sys.platform == "darwin":
        app.processEvents()

    app_icon: Optional[QIcon] = None
    if sys.platform == "win32":
        def _resolve_app_icon() -> Optional[QIcon]:
            """Return a usable application icon for source and frozen Windows builds."""
            candidates: list[Path] = []

            if getattr(sys, "frozen", False):
                meipass = getattr(sys, "_MEIPASS", None)
                if meipass:
                    candidates.append(Path(meipass) / "neight.ico")
                # In onefile mode sys.executable is the packaged EXE, while in onedir
                # the icon file may be next to the executable.
                candidates.append(Path(sys.executable).resolve().parent / "neight.ico")
                candidates.append(Path(sys.executable))
            else:
                candidates.append(Path(__file__).resolve().parent / "neight.ico")

            for icon_path in candidates:
                try:
                    if icon_path.exists():
                        icon = QIcon(str(icon_path))
                        if not icon.isNull():
                            return icon
                except Exception:
                    continue
            return None

        app_icon = _resolve_app_icon()
        if app_icon is not None:
            app.setWindowIcon(app_icon)

    force_empty_window = "--new-window-empty" in sys.argv[1:]
    initial_file = next((arg for arg in sys.argv[1:] if not arg.startswith("-")), None)
    # On macOS, prefer a file received via QFileOpenEvent over sys.argv (more reliable).
    # If argv_emulation already populated sys.argv, initial_file is already set and we skip this.
    if not initial_file and app._pending_file_open:
        initial_file = app._pending_file_open
        app._pending_file_open = None
    # Snapshot the unmodified OS palette before any app.setPalette() calls.
    # Used by _is_os_dark_mode() as a fallback on Qt < 6.5 to ensure the
    # follow-OS detection is not confused by a palette we have already applied.
    if not hasattr(app, "_neight_os_palette"):
        app._neight_os_palette = QPalette(app.palette())

    window = Notepad(initial_file=initial_file, restore_last_session=not force_empty_window)
    if getattr(window, "_startup_cancelled", False):
        window.deleteLater()
        sys.exit(0)

    # Register the window so post-startup QFileOpenEvents are forwarded to it.
    app._main_window = window

    if sys.platform == "win32" and app_icon is not None:
        window.setWindowIcon(app_icon)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
