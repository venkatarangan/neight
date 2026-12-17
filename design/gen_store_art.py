#!/usr/bin/env python3
"""
gen_store_art.py - Microsoft Store listing art for Neight.

Renders, for each theme asked for:
    poster  9:16   720x1080 and 1440x2160   (Store "Poster art")
    box     1:1    1080x1080 and 2160x2160  (Store "Box art")

Usage:
    python design/gen_store_art.py                       # light, into packaging/store-art/
    python design/gen_store_art.py --theme dark
    python design/gen_store_art.py --theme both --out dist/store-art-preview

Needs only Chrome/Chromium on PATH (same as gen_neight_icon.py); no Pillow.
The icon is drawn from vector here, so the 2160 px art is not an upscaled PNG.

Deliberately no price or "free" wording, ratings or platform badges: the Store
shows those itself and its image policy discourages repeating them in art.
"""

import argparse
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "packaging" / "store-art"

THEMES = {
    "light": dict(
        bg="#F5F8F3", rule="rgba(30,122,78,.11)", title="#122A1A", accent="#1E7A4E",
        body="#284832", chip_bg="#E8F2EA", chip_bd="rgba(30,122,78,.55)",
        chip_tx="#122A1A", glow="rgba(12,53,32,.28)", ring="transparent",
        vignette="radial-gradient(ellipse at 50% 38%, #FFFFFF 0%, rgba(255,255,255,0) 62%)",
    ),
    "dark": dict(
        bg="#0A2A19", rule="rgba(255,255,255,.055)", title="#FFFFFF", accent="#7FD0A0",
        body="#CFE6D6", chip_bg="rgba(255,255,255,.08)", chip_bd="rgba(127,208,160,.6)",
        chip_tx="#FFFFFF", glow="rgba(0,0,0,.5)", ring="rgba(255,255,255,.22)",
        vignette="radial-gradient(ellipse at 50% 36%, #17482E 0%, rgba(10,42,25,0) 66%)",
    ),
}

SANS = "'Gill Sans','Gill Sans MT','Helvetica Neue','Liberation Sans',Arial,sans-serif"
TAMIL = "'Noto Serif Tamil','Noto Sans Tamil','Latha',sans-serif"
ICON_SANS = "'Helvetica Neue','Liberation Sans',Arial,sans-serif"   # as in gen_neight_icon.py


def icon_svg(px: int) -> str:
    """The V6 split-halves icon (same geometry as gen_neight_icon.py)."""
    return f"""<svg width="{px}" height="{px}" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <clipPath id="rnd"><rect width="100" height="100" rx="22"/></clipPath>
    <clipPath id="lft"><rect x="0" y="0" width="49" height="100"/></clipPath>
    <clipPath id="rgt"><rect x="51" y="0" width="49" height="100"/></clipPath>
  </defs>
  <g clip-path="url(#rnd)">
    <rect x="0" y="0" width="49" height="100" fill="#1E7A4E"/>
    <rect x="51" y="0" width="49" height="100" fill="#0C3520"/>
    <rect x="49" y="0" width="2" height="100" fill="white" opacity="0.12"/>
    <text x="25" y="70" font-family="{ICON_SANS}" font-size="68" font-weight="900"
          fill="white" text-anchor="middle" clip-path="url(#lft)">N</text>
    <text x="75" y="70" font-family="{ICON_SANS}" font-size="68" font-weight="900"
          fill="white" text-anchor="middle" clip-path="url(#rgt)">8</text>
  </g>
</svg>"""


# Sizes are CSS px at the 1x canvas; the 2x file is the same layout rendered at 2x.
LAYOUT = {
    "poster": dict(w=720, h=1080, icon=300, name=112, tamil=60, tag=54, sub=31, chip=26,
                   gap_icon=46, gap_rule=34, pad_bottom=0),
    "box":    dict(w=1080, h=1080, icon=380, name=124, tamil=68, tag=52, sub=33, chip=27,
                   gap_icon=38, gap_rule=30, pad_bottom=0),
}


def page(kind: str, theme: str) -> str:
    L, T = LAYOUT[kind], THEMES[theme]
    rule_step = 54 if kind == "poster" else 60
    ring = f"box-shadow:0 0 0 {max(2, L['icon'] // 100)}px {T['ring']};" if T["ring"] != "transparent" else ""
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{L['w']}px;height:{L['h']}px;overflow:hidden;background:{T['bg']}}}
.art{{position:relative;width:{L['w']}px;height:{L['h']}px;overflow:hidden;
  background:{T['vignette']},
  repeating-linear-gradient(to bottom, transparent 0, transparent {rule_step - 2}px,
                            {T['rule']} {rule_step - 2}px, {T['rule']} {rule_step}px),
  {T['bg']};
  display:flex;flex-direction:column;align-items:center;justify-content:center;
  text-align:center;font-family:{SANS}}}
.icon{{width:{L['icon']}px;height:{L['icon']}px;border-radius:22%;{ring}
  filter:drop-shadow(0 {L['icon'] // 22}px {L['icon'] // 14}px {T['glow']});
  margin-bottom:{L['gap_icon']}px}}
.icon svg{{display:block}}
.name{{font-size:{L['name']}px;font-weight:700;line-height:1.02;color:{T['title']};letter-spacing:-.5px}}
.tamil{{font-family:{TAMIL};font-size:{L['tamil']}px;line-height:1.5;color:{T['accent']};margin-top:4px}}
.rule{{width:{L['w'] // 6}px;height:3px;border-radius:2px;background:{T['accent']};opacity:.7;
  margin:{L['gap_rule']}px 0}}
.tag{{font-size:{L['tag']}px;font-weight:700;line-height:1.12;color:{T['title']}}}
.sub{{font-size:{L['sub']}px;color:{T['accent']};margin-top:10px}}
.chip{{margin-top:{int(L['gap_rule'] * 1.5)}px;padding:{int(L['chip'] * .5)}px {int(L['chip'] * 1.2)}px;
  border-radius:{L['chip']}px;background:{T['chip_bg']};border:2px solid {T['chip_bd']};
  font-size:{L['chip']}px;font-weight:700;color:{T['chip_tx']};letter-spacing:.3px}}
</style></head><body><div class="art">
  <div class="icon">{icon_svg(L['icon'])}</div>
  <div class="name">Neight</div>
  <div class="tamil">சொல்வெளி</div>
  <div class="rule"></div>
  <div class="tag">Write into the night.</div>
  <div class="sub">Notepad, reimagined.</div>
  <div class="chip">Tamil &amp; English</div>
</div></body></html>"""


def find_chrome() -> str:
    for c in (shutil.which("google-chrome"), shutil.which("chromium"),
              shutil.which("chromium-browser"),
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("Chrome/Chromium/Edge not found. Install one or put it on PATH.")


def png_size(path: Path) -> tuple[int, int]:
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    return struct.unpack(">II", head[16:24])


def render(chrome: str, work: Path, kind: str, theme: str, scale: int, out: Path) -> None:
    L = LAYOUT[kind]
    html = work / f"{kind}-{theme}.html"
    html.write_text(page(kind, theme), encoding="utf-8")
    shot = work / f"{kind}-{theme}-{scale}x.png"
    subprocess.run(
        [chrome, "--headless=new", f"--screenshot={shot}",
         f"--window-size={L['w']},{L['h']}", f"--force-device-scale-factor={scale}",
         "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--hide-scrollbars",
         "--virtual-time-budget=2000", html.as_uri()],
        capture_output=True, timeout=60, check=False)
    want = (L["w"] * scale, L["h"] * scale)
    if not shot.exists() or png_size(shot) != want:
        got = png_size(shot) if shot.exists() else None
        raise SystemExit(f"render failed for {kind}/{theme}/{scale}x: wanted {want}, got {got}")
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(shot, out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--theme", choices=["light", "dark", "both"], default="light")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--work", type=Path, default=None,
                    help="scratch folder (snap-packaged Chromium can only read under ~/snap)")
    args = ap.parse_args()

    chrome = find_chrome()
    themes = ["light", "dark"] if args.theme == "both" else [args.theme]
    work = args.work or Path(tempfile.mkdtemp(prefix="neight_store_art_"))
    work.mkdir(parents=True, exist_ok=True)
    for theme in themes:
        for kind, label in (("poster", "poster-art"), ("box", "box-art")):
            for scale in (1, 2):
                L = LAYOUT[kind]
                suffix = f"-{theme}" if args.theme == "both" else ""
                name = f"neight-{label}{suffix}-{L['w'] * scale}x{L['h'] * scale}.png"
                render(chrome, work, kind, theme, scale, args.out / name)
                print("wrote", args.out / name)


if __name__ == "__main__":
    main()
