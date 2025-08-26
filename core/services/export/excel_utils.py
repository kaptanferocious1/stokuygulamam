from __future__ import annotations

from typing import List, Tuple, Optional, Sequence
from datetime import datetime
from .errors import MissingDependencyError, InvalidInputError
from .common_utils import now_str_tr, format_dates_in_rows


def _ensure_openpyxl():
    try:
        import openpyxl  # noqa: F401
    except Exception as exc:
        raise MissingDependencyError(
            "Excel çıktısı için 'openpyxl' gereklidir. Kurulum: pip install openpyxl"
        ) from exc


def _autofit(ws):
    # Basit otomatik genişlik: hücre içerik uzunluklarına göre
    from openpyxl.utils import get_column_letter
    for idx, col in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in col:
            try:
                val = str(cell.value) if cell.value is not None else ""
                max_len = max(max_len, len(val))
            except Exception:
                pass
        ws.column_dimensions[get_column_letter(idx)].width = min(max(10, max_len + 2), 60)


def export_to_excel(*,
                    headers: List[str],
                    rows: List[List[str]],
                    path: str,
                    title: Optional[str] = None,
                    footer_text: Optional[str] = None) -> str:
    """Verilen başlık ve satırları Excel'e (XLSX) yazar ve dosya yolunu döndürür."""
    if not headers:
        raise InvalidInputError("Excel'e aktarmak için başlıklar boş olamaz.")
    _ensure_openpyxl()
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = (title or "Veriler")[:31]  # Excel sayfa adı sınırı

    # Başlık (isteğe bağlı)
    row_idx = 1
    if title:
        ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=len(headers))
        c = ws.cell(row=row_idx, column=1, value=title)
        c.font = Font(bold=True, size=13)
        c.alignment = Alignment(horizontal="center")
        row_idx += 2

    # Tablo başlıkları
    for j, h in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=j, value=h)
        cell.font = Font(bold=True)
    row_idx += 1

    # Satırlar
    for r in rows:
        for j, v in enumerate(r, start=1):
            ws.cell(row=row_idx, column=j, value=v)
        row_idx += 1

    # Alt bilgi (isteğe bağlı)
    if footer_text:
        row_idx += 1
        ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=len(headers))
        c = ws.cell(row=row_idx, column=1, value=footer_text)
        c.alignment = Alignment(horizontal="left")  # Not: wrap özelliği kullanıcıya bırakıldı

    _autofit(ws)
    wb.save(path)
    return path
