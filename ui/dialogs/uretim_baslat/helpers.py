from __future__ import annotations
from core.utils.logger import log_info, log_exception as log_error  # log_error alias'ı

from .types import PREC_DECIMALS

def fmt_qty(q: float) -> str:
    """
    Daha okunur miktar yazımı: gereksiz sıfırları kırpar.
    """
    try:
        s = f"{float(q):.{PREC_DECIMALS}f}".rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return str(q)

# Dışarı vermek isteyebileceğin logger referansları (opsiyonel)
__all__ = ["fmt_qty", "log_info", "log_error"]
