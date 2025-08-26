from __future__ import annotations
from typing import Optional, Tuple

def normalize_hareket_turu(islem_tipi: str, miktar: Optional[float]) -> Tuple[Optional[str], Optional[str]]:
    """
    UI metnini final şema kodlarına çevirir.
    Dönüş: (normalized_code or None, warning_message or None)
    None dönerse hareket yazma (skip).
    """
    t = (islem_tipi or "").strip().lower()

    # Sık karşılaşılan eşanlamlılar
    MAP = {
        # girişler
        "giriş": "in", "gir": "in", "stok giriş": "in", "stok gir": "in",
        "ekle": "in", "giris": "in", "in": "in",

        # çıkışlar
        "çıkış": "out", "cikis": "out", "çikis": "out", "stok çıkış": "out", "stok cikis": "out",
        "out": "out",

        # üretim
        "üretim girişi": "prod_in", "uretim girisi": "prod_in", "prod_in": "prod_in",
        "üretim çıkışı": "prod_out", "uretim cikisi": "prod_out", "prod_out": "prod_out",
        "hammadde tüketimi": "prod_out", "reçete tüketimi": "prod_out", "recete tuketimi": "prod_out",

        # düzeltme
        "düzeltme +": "adj+", "duzeltme +": "adj+", "adj+": "adj+",
        "düzeltme -": "adj-", "duzeltme -": "adj-", "adj-": "adj-",
    }

    # “Yeni Kayıt” gibi etiketler
    if t in {"yeni kayıt", "yeni kayit", "yeni ürün", "yeni urun", "yeni", "kayit"}:
        try:
            m = None if miktar is None else float(miktar)
        except (TypeError, ValueError):
            m = None
        if m is not None and m > 0:
            return "in", None
        else:
            return None, "Yeni kayıt; miktar olmadığından stok hareketi yazılmadı."

    # Direkt eşleşme
    if t in MAP:
        return MAP[t], None

    # Metin içinde anahtar kelimeler
    if "giriş" in t or "giris" in t:
        return "in", None
    if "çıkış" in t or "cikis" in t or "çikis" in t:
        return "out", None
    if "üretim" in t or "uretim" in t:
        return "prod_in", None
    if "düzeltme" in t or "duzeltme" in t:
        return "adj+", None

    return None, f"Bilinmeyen islem_tipi: '{islem_tipi}'"
