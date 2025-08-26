from __future__ import annotations
import json, re
from PyQt5.QtWidgets import QLabel, QWidget
from PyQt5.QtCore import Qt, QDateTime

from .types import UPDATE_CODES

# ---------------- UI yardımcıları ----------------

def badge(text: str, bg: str, fg: str = "#fff") -> QLabel:
    lbl = QLabel(text or "")
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setFixedHeight(22)
    lbl.setStyleSheet(f"""
        QLabel {{
            background: {bg};
            color: {fg};
            border-radius: 10px;
            padding: 1px 6px;
            font-weight: 600;
            font-size: 12px;
        }}
    """)
    return lbl

def centered(widget: QWidget) -> QWidget:
    from PyQt5.QtWidgets import QWidget, QHBoxLayout
    wrapper = QWidget()
    lay = QHBoxLayout(wrapper)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    lay.addStretch(1)
    lay.addWidget(widget, alignment=Qt.AlignCenter)
    lay.addStretch(1)
    return wrapper

# ---------------- Dönüşüm & metinler ----------------

def humanize_islem_tipi(code: str):
    c = (code or "").strip().lower()
    mapping = {
        "in":             ("Manuel Stok Giriş",   "#16a34a", False),
        "out":            ("Manuel Stok Çıkış",   "#dc2626", True),
        "prod_in":        ("Üretim Girişi",       "#2563eb", False),
        "prod_out":       ("Üretimde Tüketim",    "#7c3aed", True),
        "adj":            ("Stok Düzeltme",       "#f59e0b", None),
        "adj+":           ("Stok Düzeltme (+)",   "#f59e0b", False),
        "adj-":           ("Stok Düzeltme (–)",   "#f59e0b", True),
        "return":         ("İade Giriş",          "#0ea5e9", False),
        "waste":          ("Zayiat",              "#ea580c", True),
        "transfer_in":    ("Transfer Giriş",      "#0891b2", False),
        "transfer_out":   ("Transfer Çıkış",      "#b91c1c", True),
        "yeni kayıt":     ("Yeni Stok Açılışı",   "#2563eb", False),
        "undo":           ("Geri Alma Kaydı",     "#6b7280", None),
        "geri al":        ("Geri Alma Kaydı",     "#6b7280", None),
        "geri_al":        ("Geri Alma Kaydı",     "#6b7280", None),
        "update":         ("Ürün Güncellemesi",   "#f59e0b", None),
        "urun_guncelle":  ("Ürün Güncellemesi",   "#f59e0b", None),
        "product_update": ("Ürün Güncellemesi",   "#f59e0b", None),
    }
    if c in mapping:
        return mapping[c]
    return (code.upper() if code else ""), "#6b7280", None

def fmt_tarih_readable(s: str) -> str:
    if not s:
        return ""
    dt = QDateTime.fromString(s, "yyyy-MM-dd HH:mm:ss")
    if not dt.isValid():
        dt = QDateTime.fromString(s, "yyyy-MM-dd HH:mm")
    return dt.toString("dd.MM.yyyy HH:mm") if dt.isValid() else s

def parse_json(s: str | None):
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return None

def meta_of(aciklama_raw: str | None) -> str:
    obj = parse_json(aciklama_raw)
    if isinstance(obj, dict):
        return str(obj.get("meta", "")).lower()
    return ""

def is_update_record(islem_tipi: str, aciklama_raw: str | None) -> bool:
    code = (islem_tipi or "").strip().lower()
    if code in UPDATE_CODES:
        return True
    meta = meta_of(aciklama_raw)
    return meta.startswith("update")  # 'update' veya 'update_shadow'

def compute_effect(islem_tipi: str, miktar, aciklama_raw: str | None):
    if is_update_record(islem_tipi, aciklama_raw):
        return None
    if miktar is None:
        return None
    try:
        val = float(miktar)
    except Exception:
        return None
    _, _, is_out = humanize_islem_tipi(islem_tipi)
    if is_out is True:
        return -abs(val)
    if is_out is False:
        return +abs(val)
    return val

def fmt_degisim_badge(islem_tipi: str, miktar, aciklama_raw: str | None) -> QLabel:
    if is_update_record(islem_tipi, aciklama_raw):
        return badge("—", "#9ca3af")
    eff = compute_effect(islem_tipi, miktar, aciklama_raw)
    if eff is None:
        return badge("", "#9ca3af")
    if eff > 0:
        txt = f"+{int(eff) if float(eff).is_integer() else eff}"
        return badge(f"↑ {txt}", "#16a34a")
    if eff < 0:
        val = abs(eff)
        txt = f"-{int(val) if float(val).is_integer() else val}"
        return badge(f"↓ {txt}", "#dc2626")
    return badge("0", "#6b7280")

# ---------------- Satın alma & regex (legacy desteği) ----------------

_SUPPLIER_KEYS = {"kimden_geldi", "kimden", "firma", "tedarikci", "tedarikçi", "supplier"}
_PRICE_KEYS    = {"fiyat", "birim_fiyat", "price", "tutar"}
_VAT_KEYS      = {"kdv", "kdv_orani", "kdv_oranı", "vat", "vat_rate"}

_SUPPLIER_JSON_RE = re.compile(r'"kimden_geldi"\s*:\s*"([^"]+)"', re.I)
_SUPPLIER_TXT_RE = re.compile(r'\b(kimden geldi|kimden|tedarikçi|tedarikci|firma|supplier)\b\s*:?\s*([^\n;,"]+)', re.I)
_PRICE_RE = re.compile(r'\b(fiyat|birim[_\s]?fiyat|price|tutar)\b\s*:?\s*([0-9]+(?:[.,][0-9]+)?)', re.I)
_VAT_RE   = re.compile(r'\b(kdv|vat|kdv[_\s]?oran[ıi])\b\s*:?\s*%?\s*([0-9]+)', re.I)

def format_tl(val) -> str:
    try:
        f = float(val)
        return f"{f:.2f}".replace(".", ",") + " TL"
    except Exception:
        return str(val)

def parse_json_dict(aciklama_raw: str | None) -> dict:
    if not aciklama_raw:
        return {}
    try:
        obj = json.loads(aciklama_raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}

def is_yeni_stok_acilisi(aciklama_raw: str | None) -> bool:
    d = parse_json_dict(aciklama_raw)
    kaynak = str(d.get("kaynak", "")).strip().lower()
    if kaynak == "yeni_urun":
        return True
    s = (aciklama_raw or "").lower()
    return ('"kaynak"' in s and 'yeni_urun' in s) or ("'kaynak'" in s and 'yeni_urun' in s)

def extract_purchase(aciklama_raw: str | None):
    if not aciklama_raw:
        return None, None, None
    # JSON dict
    try:
        obj = json.loads(aciklama_raw)
        if isinstance(obj, dict):
            norm = {str(k).lower(): v for k, v in obj.items()}
            supplier = next((norm[k] for k in _SUPPLIER_KEYS if k in norm), None)
            price    = next((norm[k] for k in _PRICE_KEYS    if k in norm), None)
            vat      = next((norm[k] for k in _VAT_KEYS      if k in norm), None)
            try:
                vat = int(vat) if vat is not None else None
            except Exception:
                pass
            return supplier, price, vat
    except Exception:
        pass
    # JSON string içinden
    m = _SUPPLIER_JSON_RE.search(aciklama_raw)
    if m:
        supplier = m.group(1).strip()
        m2 = _PRICE_RE.search(aciklama_raw)
        price = m2.group(2).replace(",", ".") if m2 else None
        m3 = _VAT_RE.search(aciklama_raw)
        vat = int(m3.group(2)) if m3 else None
        return supplier, price, vat
    # Serbest metin fallback
    supplier = None
    m = _SUPPLIER_TXT_RE.search(aciklama_raw)
    if m:
        supplier = m.group(2).strip()
    price = None
    m = _PRICE_RE.search(aciklama_raw)
    if m:
        price = m.group(2).replace(",", ".").strip()
    vat = None
    m = _VAT_RE.search(aciklama_raw)
    if m:
        try:
            vat = int(m.group(2))
        except Exception:
            vat = None
    return supplier, price, vat

# ---------------- KV-şerit açıklama / not değeri ----------------

_KV_NOTE_KEYS = ("not", "açıklama", "aciklama", "note", "desc", "description")

def extract_kv_note(text: str) -> str | None:
    if not text or "=" not in text:
        return None
    parts = re.split(r"\s*\|\s*", text.strip())
    got_any_kv = False
    kv = {}
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            k = (k or "").strip().lower()
            v = (v or "").strip()
            kv[k] = v
            got_any_kv = True
    if not got_any_kv:
        return None
    for key in _KV_NOTE_KEYS:
        if key in kv and kv[key]:
            return kv[key]
    return None

# ---------------- Ürün güncellemesi açıklama çıkarımı ----------------

_FIELD_LABELS = {
    "id": "ID",
    "urun_adi": "Ürün Adı",
    "urun_tipi": "Ürün Tipi",
    "barkod": "Barkod",
    "miktar": "Miktar",
    "miktar_turu": "Miktar Türü",
    "minimum_seviye": "Minimum Seviye",
    "kime_ait": "Kime Ait",
    "eklenme_tarihi": "Eklenme Tarihi",
}

def labelize_field(key: str) -> str:
    k = (key or "").strip()
    return _FIELD_LABELS.get(k, k.replace("_", " ").title())

def extract_update_lines(aciklama_raw: str | None) -> list:
    lines = []
    if not aciklama_raw:
        return lines
    try:
        obj = json.loads(aciklama_raw)
    except Exception:
        obj = None

    try:
        if isinstance(obj, dict):
            source = obj.get("updated")
            if isinstance(source, dict):
                for k, v in source.items():
                    if isinstance(v, dict):
                        old = v.get("old") or v.get("eski")
                        new = v.get("new") or v.get("yeni")
                        lines.append(f"{labelize_field(k)}: {old} → {new}")
                if lines:
                    return lines

            handled = False
            for k, v in obj.items():
                if isinstance(v, dict) and (("old" in v) or ("eski" in v)) and (("new" in v) or ("yeni" in v)):
                    old = v.get("old") or v.get("eski")
                    new = v.get("new") or v.get("yeni")
                    lines.append(f"{labelize_field(k)}: {old} → {new}")
                    handled = True
            if handled:
                return lines

            ch = obj.get("changes")
            if isinstance(ch, list):
                for item in ch:
                    if not isinstance(item, dict):
                        continue
                    k = item.get("field") or item.get("alan") or ""
                    old = item.get("old") or item.get("eski")
                    new = item.get("new") or item.get("yeni")
                    if k:
                        lines.append(f"{labelize_field(k)}: {old} → {new}")
                if lines:
                    return lines

            if not lines:
                lines.append(json.dumps(obj, ensure_ascii=False))
                return lines

        if isinstance(aciklama_raw, str) and aciklama_raw.strip():
            lines.append(aciklama_raw.strip())
            return lines
    except Exception:
        pass

    if not lines:
        lines.append("Ürün bilgileri güncellendi.")
    return lines

# ---------------- Tarih yardımcıları ----------------

def parse_dt_any(s: str) -> QDateTime:
    dt = QDateTime.fromString(s, "yyyy-MM-dd HH:mm:ss")
    if not dt.isValid():
        dt = QDateTime.fromString(s, "yyyy-MM-dd HH:mm")
    if not dt.isValid():
        dt = QDateTime.fromString(s, "yyyy-MM-dd'T'HH:mm:ss")
    return dt

def min_max_dt_from_rows(rows):
    mins = None
    maxs = None
    for r in rows:
        t = r[1]
        if not t:
            continue
        dt = parse_dt_any(t)
        if not dt.isValid():
            continue
        if mins is None or dt < mins:
            mins = dt
        if maxs is None or dt > maxs:
            maxs = dt
    return mins, maxs
