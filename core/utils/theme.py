# core/utils/theme.py
from __future__ import annotations
from pathlib import Path
from PyQt5.QtGui import QFontDatabase
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QSettings

# ------------------- QSS yükleme -------------------
_ORIGINAL_QSS: str | None = None

def project_root() -> Path:
    return Path(__file__).resolve().parents[2]

def load_fonts():
    root = project_root()
    for font_name in ["DejaVuSans.ttf", "DejaVuSans-Bold.ttf"]:
        fp = root / font_name
        if fp.exists():
            QFontDatabase.addApplicationFont(str(fp))

def resolve_qss_path() -> Path:
    return project_root() / "assets" / "qss" / "app.qss"

def _read_qss_text() -> str | None:
    p = resolve_qss_path()
    if not p.exists():
        return None
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return p.read_text(errors="ignore")

def _load_original_qss() -> str:
    global _ORIGINAL_QSS
    if _ORIGINAL_QSS is None:
        _ORIGINAL_QSS = _read_qss_text() or ""
    return _ORIGINAL_QSS

def init_theme(app: QApplication, logger=None):
    load_fonts()
    css = _load_original_qss()
    app.setStyleSheet(css)
    if logger:
        if css:
            logger.info(f"QSS uygulandı: {resolve_qss_path()}")
        else:
            logger.error(f"QSS bulunamadı: {resolve_qss_path()}")

# Eski isimle çağıran yerler bozulmasın
apply_app_theme = init_theme

# ------------------- Renk yardımcıları -------------------
def _sanitize_hex(h: str) -> str:
    h = (h or "").strip()
    if not h.startswith("#"):
        h = "#" + h
    h = h[:7]
    if len(h) == 7:
        return h
    core = h[1:]
    core = (core + (core[-1] if core else "0") * 6)[:6]
    return "#" + core

def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = _sanitize_hex(h)[1:]
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = [max(0, min(255, int(v))) for v in rgb]
    return f"#{r:02X}{g:02X}{b:02X}"

def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (int(a[0]*(1-t) + b[0]*t), int(a[1]*(1-t) + b[1]*t), int(a[2]*(1-t) + b[2]*t))

def _lighten(rgb: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return _mix(rgb, (255, 255, 255), t)

def _darken(rgb: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return _mix(rgb, (0, 0, 0), t)

def _rel_luma(rgb: tuple[int, int, int]) -> float:
    def lin(c):
        c = c/255.0
        return (c/12.92) if c <= 0.03928 else (((c+0.055)/1.055) ** 2.4)
    r, g, b = [lin(v) for v in rgb]
    return 0.2126*r + 0.7152*g + 0.0722*b

def _is_light(rgb: tuple[int, int, int]) -> bool:
    return _rel_luma(rgb) > 0.6

def _rgba_from(rgb: tuple[int, int, int], a: float) -> str:
    r, g, b = rgb
    return f"rgba({r},{g},{b},{a:.2f})"

# ------------------- QSS anahtarları -------------------
BASE_KEYS = {
    "ROOT_BG": "#0E141B",
    "CARD_BG": "#0B1117",
    "INPUT_BG": "#0E1726",
    "BORDER":  "#1F2A3A",
    "DIVIDER": "#111927",
    "TOPBAR_RGBA": "rgba(17,25,39,0.7)",
}
TEXT_KEYS_LIGHT = {"TEXT":"#E6EDF3","TEXT_2":"#D1D7E0","TEXT_3":"#B8C2D1"}
TEXT_KEYS_DARK  = {"TEXT":"#111827","TEXT_2":"#334155","TEXT_3":"#475569"}
ACCENT_KEYS = {
    "PRIM0":"#3B82F6","PRIM1":"#22D3EE","HOV0":"#60A5FA","HOV1":"#38E3F9",
    "BORD":"#A5F3FC","TITLE":"#8AB4FF",
}
SELECT_KEY    = "#1f3b76"
PRIM_TEXT_KEY = "#FCFDFF"  # yer tutucu

def _replace_many(css: str, mapping: dict[str, str]) -> str:
    for old, new in mapping.items():
        css = css.replace(old, new)
    return css

def _apply_css(app: QApplication, css: str) -> None:
    css += "\n#Topbar QLabel, #Topbar #AppTitle { background: transparent; }\n"
    app.setStyleSheet(css)

# ------------------- Tema üretici -------------------
def _build_theme(base_hex: str, accent_hex: str) -> dict[str, dict[str, str]]:
    base_rgb = _hex_to_rgb(base_hex)
    accent_rgb = _hex_to_rgb(accent_hex)
    light_bg = _is_light(base_rgb)

    if light_bg:
        root_bg   = base_rgb
        card_bg   = _lighten(base_rgb, 0.06)
        input_bg  = _darken(base_rgb, 0.06)
        border    = _darken(base_rgb, 0.18)
        divider   = _darken(base_rgb, 0.12)
        text_map  = TEXT_KEYS_DARK
        topbar_rgba = _rgba_from(_lighten(base_rgb, 0.02), 0.96)
    else:
        root_bg   = base_rgb
        card_bg   = _darken(base_rgb, 0.06)
        input_bg  = _lighten(base_rgb, 0.06)
        border    = _lighten(base_rgb, 0.22)
        divider   = _lighten(base_rgb, 0.14)
        text_map  = TEXT_KEYS_LIGHT
        topbar_rgba = _rgba_from(_darken(base_rgb, 0.02), 0.78)

    prim0 = accent_rgb
    prim1 = _lighten(accent_rgb, 0.18)
    hov0  = _lighten(accent_rgb, 0.10)
    hov1  = _lighten(accent_rgb, 0.28)
    bord  = _lighten(accent_rgb, 0.20)
    title = _lighten(accent_rgb, 0.32)

    prim_text_rgb = (0,0,0) if _is_light(prim0) else (255,255,255)
    sel   = _mix(base_rgb, accent_rgb, 0.35)

    return {
        "base": {
            BASE_KEYS["ROOT_BG"]:  _rgb_to_hex(root_bg),
            BASE_KEYS["CARD_BG"]:  _rgb_to_hex(card_bg),
            BASE_KEYS["INPUT_BG"]: _rgb_to_hex(input_bg),
            BASE_KEYS["BORDER"]:   _rgb_to_hex(border),
            BASE_KEYS["DIVIDER"]:  _rgb_to_hex(divider),
            BASE_KEYS["TOPBAR_RGBA"]: topbar_rgba,
        },
        "accent": {
            ACCENT_KEYS["PRIM0"]: _rgb_to_hex(prim0),
            ACCENT_KEYS["PRIM1"]: _rgb_to_hex(prim1),
            ACCENT_KEYS["HOV0"]:  _rgb_to_hex(hov0),
            ACCENT_KEYS["HOV1"]:  _rgb_to_hex(hov1),
            ACCENT_KEYS["BORD"]:  _rgb_to_hex(bord),
            ACCENT_KEYS["TITLE"]: _rgb_to_hex(title),
            SELECT_KEY:           _rgb_to_hex(sel),
            PRIM_TEXT_KEY:        _rgb_to_hex(prim_text_rgb),
        },
        "text": {
            TEXT_KEYS_LIGHT["TEXT"]:   text_map["TEXT"],
            TEXT_KEYS_LIGHT["TEXT_2"]: text_map["TEXT_2"],
            TEXT_KEYS_LIGHT["TEXT_3"]: text_map["TEXT_3"],
        } if light_bg else {}
    }

# ------------------- Presetler -------------------
# 4 palet (senin verdiğinlerden)
_THEME_SPECS = [
    ("sand_beige",  "#262223", "#DDC6B6"),  # koyu fümeye bej
    ("ocean_gold",  "#234E70", "#FBF8BE"),  # koyu mavi-yeşil + açık altın
    ("almond_plum", "#CFCAA8", "#635E87"),  # badem + erik
    ("sage_olive",  "#EBEDDF", "#333A2F"),  # açık krem/adaçayı + zeytin
]

def _normalize_specs():
    fixed = []
    for name, base_h, acc_h in _THEME_SPECS:
        fixed.append((name, _sanitize_hex(base_h), _sanitize_hex(acc_h)))
    return fixed

def _gen_presets():
    return {name: _build_theme(b, a) for name, b, a in _normalize_specs()}

PRESETS = _gen_presets()

# Basit mod → preset eşlemesi
SIMPLE_TO_PRESET = {
    "dark":   "sand_beige",
    "normal": "almond_plum",
    "light":  "sage_olive",
}

# ------------------- Uygulama -------------------
def _replace_dict(css: str, d: dict[str, str]) -> str:
    for k, v in d.items():
        css = css.replace(k, v)
    return css

def apply_preset_theme(app: QApplication, mode: str = "sand_beige") -> None:
    m = (mode or "sand_beige").lower()
    if m in SIMPLE_TO_PRESET:      # basit mod geldiyse preset’e çevir
        m = SIMPLE_TO_PRESET[m]
    if m not in PRESETS:
        m = "sand_beige"
    css = _load_original_qss()
    theme = PRESETS[m]
    css = _replace_dict(css, theme["base"])
    css = _replace_dict(css, theme["accent"])
    if theme.get("text"):
        css = _replace_dict(css, theme["text"])
    _apply_css(app, css)

def apply_mode_or_preset(app: QApplication, key: str) -> None:
    """'dark'/'normal'/'light' ya da direkt preset adı kabul eder."""
    apply_preset_theme(app, key)

# ------------------- geri uyumluluk -------------------
def _get_saved_mode() -> str:
    s = QSettings()
    val = (s.value("theme/mode") or s.value("theme/simple") or "sand_beige")
    val = str(val).lower()
    # set_accent gibi çağrılar için preset döndür
    return SIMPLE_TO_PRESET.get(val, val)

def set_accent(app: QApplication, name: str = "blue") -> bool:
    apply_preset_theme(app, _get_saved_mode()); return True

def set_accent_from_color(app: QApplication, color_hex: str) -> bool:
    apply_preset_theme(app, _get_saved_mode()); return True

def apply_theme(app: QApplication, base: str = "sand_beige", accent: str | None = None, accent_hex: str | None = None) -> None:
    apply_preset_theme(app, base or "sand_beige")
