from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple, Optional
from datetime import datetime
from PyQt5.QtWidgets import QTableWidget, QTableWidgetItem


def now_str_tr() -> str:
    """Şu anın TR formatında kısa temsilini döndür (GG.AA.YYYY SS:DD)."""
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def _parse_any_datetime(val: str) -> Optional[datetime]:
    s = str(val).strip()
    # ISO/benzeri format denemeleri
    s = s.replace("T", " ").replace("Z", "")
    fmts = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d",
        "%d.%m.%Y %H:%M",
        "%d.%m.%Y",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
    ]
    for fmt in fmts:
        try:
            return datetime.strptime(s, fmt)
        except Exception:
            pass
    return None


def fmt_date(val: str) -> str:
    """Tarih stringlerini TR formatına çevir (GG.AA.YYYY SS:DD)."""
    if val is None:
        return ""
    dt = _parse_any_datetime(str(val))
    if not dt:
        return str(val)
    return dt.strftime("%d.%m.%Y %H:%M")


def qtable_visible_rows_copy(table: QTableWidget, selected_cols: Sequence[int]) -> QTableWidget:
    """Görünür satırlardan ve verilen sütunlardan yeni bir QTableWidget oluşturur.

    Not: Sadece kullanıcıya görünen (gizli olmayan) satırlar kopyalanır.
    Başlık metinleri korunur.
    """
    tmp = QTableWidget()
    visible_rows = [r for r in range(table.rowCount()) if not table.isRowHidden(r)]

    tmp.setColumnCount(len(selected_cols))
    tmp.setRowCount(len(visible_rows))

    # Başlıklar
    for new_c, old_c in enumerate(selected_cols):
        hitem = table.horizontalHeaderItem(old_c)
        h_text = hitem.text() if hitem else f"Sütun {old_c+1}"
        tmp.setHorizontalHeaderItem(new_c, QTableWidgetItem(h_text))

    # Hücreler
    for new_r, old_r in enumerate(visible_rows):
        for new_c, old_c in enumerate(selected_cols):
            item = table.item(old_r, old_c)
            tmp.setItem(new_r, new_c, QTableWidgetItem(item.text() if item else ""))

    return tmp


def qtable_to_lists(table: QTableWidget) -> Tuple[List[str], List[List[str]]]:
    """QTableWidget -> (headers, rows) listeleri."""
    headers: List[str] = []
    for c in range(table.columnCount()):
        hitem = table.horizontalHeaderItem(c)
        headers.append(hitem.text() if hitem else f"Sütun {c+1}")

    rows: List[List[str]] = []
    for r in range(table.rowCount()):
        row = []
        for c in range(table.columnCount()):
            it = table.item(r, c)
            row.append(it.text() if it else "")
        rows.append(row)

    return headers, rows


def format_dates_in_rows(headers: List[str], rows: List[List[str]]) -> List[List[str]]:
    """Başlığı 'tarih'/'date' içeren sütunları TR tarih formatına dönüştür."""
    if not headers or not rows:
        return rows
    date_cols = {i for i, h in enumerate(headers) if "tarih" in h.lower() or "date" in h.lower()}
    if not date_cols:
        return rows
    out: List[List[str]] = []
    for r in rows:
        rr = []
        for i, val in enumerate(r):
            rr.append(fmt_date(val) if i in date_cols else val)
        out.append(rr)
    return out
