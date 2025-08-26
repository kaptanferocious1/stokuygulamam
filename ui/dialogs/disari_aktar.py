# disari_aktar.py
import os
import csv
import sqlite3
from datetime import datetime
from contextlib import closing
from typing import Iterable, List, Tuple, Optional, Any

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QComboBox, QLineEdit,
    QTextEdit, QHBoxLayout, QPushButton, QMessageBox
)
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QTextDocument, QDesktopServices
from PyQt5.QtPrintSupport import QPrinter

from core.utils.config import DB_PATH, BASE_DIR
from core.utils.logger import log_info, log_error

# Excel desteği (opsiyonel)
try:
    import xlsxwriter  # type: ignore
    HAS_XLSX = True
except Exception:
    HAS_XLSX = False

# === Çıktı klasörü ===
EXPORT_DIR = os.path.join(BASE_DIR, "exports")
os.makedirs(EXPORT_DIR, exist_ok=True)

# === Ortak yardımcılar ===
def _ts() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def _safe_name(s: str) -> str:
    return "".join(c for c in s if c.isalnum() or c in "-_ ").strip().replace(" ", "_") or "export"

def _path(prefix: str, ext: str) -> str:
    return os.path.join(EXPORT_DIR, f"{_safe_name(prefix)}_{_ts()}.{ext.lstrip('.')}")

def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    with closing(conn.cursor()) as cur:
        cur.execute("PRAGMA foreign_keys = ON;")
        cur.execute("PRAGMA journal_mode = WAL;")
        cur.execute("PRAGMA synchronous = NORMAL;")
        cur.execute("PRAGMA busy_timeout = 5000;")
    return conn

def _run_query(sql: str, params: Tuple = ()) -> Tuple[List[str], List[Tuple[Any, ...]]]:
    with closing(_conn()) as conn, closing(conn.cursor()) as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
        headers = [d[0] for d in cur.description] if cur.description else []
        data = [tuple(r[h] for h in headers) for r in rows]
    return headers, data

def _fmt(v: Any) -> Any:
    if isinstance(v, float):
        # Bilimsel gösterim olmadan 16 basamak
        return f"{float(v):.16f}"
    return v if v is not None else ""

# === Yazıcılar ===
def _write_csv(headers: List[str], rows: List[Tuple[Any, ...]], filename_prefix: str) -> str:
    out = _path(filename_prefix, "csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if headers: w.writerow(headers)
        for r in rows: w.writerow([_fmt(x) for x in r])
    log_info(f"CSV dışa aktarma tamam: {out}")
    return out

def _write_xlsx(headers: List[str], rows: List[Tuple[Any, ...]], filename_prefix: str) -> str:
    if not HAS_XLSX:
        return _write_csv(headers, rows, filename_prefix)  # fallback
    out = _path(filename_prefix, "xlsx")
    wb = xlsxwriter.Workbook(out)
    ws = wb.add_worksheet("Export")
    fmt_header = wb.add_format({"bold": True, "bg_color": "#eeeeee"})
    fmt_text = wb.add_format()
    fmt_num = wb.add_format({"num_format": "0.0000000000000000"})  # 16 basamak
    for c, h in enumerate(headers):
        ws.write(0, c, h, fmt_header)
    for r, row in enumerate(rows, start=1):
        for c, val in enumerate(row):
            if isinstance(val, float):
                try:
                    ws.write_number(r, c, float(val), fmt_num)
                except Exception:
                    ws.write(r, c, _fmt(val), fmt_text)
            else:
                ws.write(r, c, _fmt(val), fmt_text)
    for c in range(len(headers)):
        ws.set_column(c, c, 18)
    wb.close()
    log_info(f"XLSX dışa aktarma tamam: {out}")
    return out

def _write_pdf(title: str, headers: List[str], rows: List[Tuple[Any, ...]], filename_prefix: str) -> str:
    out = _path(filename_prefix or title or "export", "pdf")

    def esc(x: Any) -> str:
        s = str(_fmt(x))
        return s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

    thead = "".join(f"<th style='border:1px solid #999;padding:6px;background:#eee'>{esc(h)}</th>" for h in headers)
    tbody = "".join(
        "<tr>" + "".join(f"<td style='border:1px solid #999;padding:6px'>{esc(x)}</td>" for x in row) + "</tr>"
        for row in rows
    )
    html = f"""
    <html><head><meta charset="utf-8"></head><body>
    <h2 style="font-family:Arial;margin:0 0 8px 0">{esc(title)}</h2>
    <div style="font-family:Arial;color:#666;margin:0 0 12px 0">{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
    <table style="border-collapse:collapse;font-family:Arial;font-size:10pt">
        <thead><tr>{thead}</tr></thead>
        <tbody>{tbody}</tbody>
    </table>
    </body></html>
    """
    doc = QTextDocument()
    doc.setHtml(html)
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(out)
    printer.setPageMargins(12, 12, 12, 12, QPrinter.Millimeter)
    doc.print_(printer)
    log_info(f"PDF dışa aktarma tamam: {out}")
    return out

# === Genel export API ===
def export_data(title: str, headers: List[str], rows: List[Tuple[Any, ...]], fmt: str = "xlsx", filename_prefix: Optional[str] = None) -> str:
    fmt = (fmt or "xlsx").lower()
    prefix = filename_prefix or _safe_name(title or "export")
    if fmt == "csv":
        return _write_csv(headers, rows, prefix)
    if fmt in ("xlsx", "excel"):
        return _write_xlsx(headers, rows, prefix)
    if fmt == "pdf":
        return _write_pdf(title, headers, rows, prefix)
    raise ValueError("Desteklenmeyen format: csv | xlsx | pdf")

def export_from_query(title: str, sql: str, params: Tuple = (), fmt: str = "xlsx", filename_prefix: Optional[str] = None) -> str:
    headers, rows = _run_query(sql, params)
    return export_data(title, headers, rows, fmt, filename_prefix)

# === Hazır veri setleri ===
def export_stoklar(fmt: str = "xlsx", only_below_min: bool = False, search: Optional[str] = None, urun_id: Optional[int] = None) -> str:
    sql = """
        SELECT id AS ID, urun_adi AS 'Ürün Adı', urun_tipi AS 'Ürün Tipi',
               barkod AS Barkod, miktar AS Miktar, miktar_turu AS 'Miktar Türü',
               min_seviye AS 'Minimum', kime_ait AS 'Kime Ait', eklenme_tarihi AS 'Eklenme'
        FROM urunler
    """
    filters: List[str] = []
    params: List[Any] = []
    title = "Stok Listesi"
    prefix = "stoklar"

    if urun_id is not None:
        filters.append("id = ?"); params.append(int(urun_id))
        title = f"Stok Kartı #{urun_id}"; prefix = f"stok_{urun_id}"
    if only_below_min:
        filters.append("miktar < COALESCE(min_seviye, 0)")
        title = "Minimum Altı Stoklar"; prefix = "stoklar_min_altı"
    if search:
        filters.append("(lower(urun_adi) LIKE ? OR barkod LIKE ?)")
        s = f"%{search.strip().lower()}%"; params += [s, s]
        if urun_id is None and not only_below_min:
            title = "Stok Listesi (Filtreli)"; prefix = "stoklar_filtreli"

    if filters:
        sql += " WHERE " + " AND ".join(filters)
    sql += " ORDER BY urun_adi"

    return export_from_query(title, sql, tuple(params), fmt, prefix)

def export_receteler(fmt: str = "pdf", product_id: Optional[int] = None) -> str:
    if product_id is None:
        title = "Tüm Reçeteler"; prefix = "receteler"
        sql = """
            SELECT p.urun_adi AS 'Bitmiş Ürün', COALESCE(r.name,'') AS 'Reçete Adı',
                   m.urun_adi AS 'Malzeme', ri.qty AS 'Miktar'
            FROM recipes r
            JOIN urunler p ON p.id = r.product_id
            LEFT JOIN recipe_items ri ON ri.recipe_id = r.id
            LEFT JOIN urunler m ON m.id = ri.material_id
            ORDER BY p.urun_adi, m.urun_adi
        """
        return export_from_query(title, sql, (), fmt, prefix)
    else:
        title = f"Reçete (Ürün #{product_id})"; prefix = f"recete_{product_id}"
        sql = """
            SELECT p.urun_adi AS 'Bitmiş Ürün', COALESCE(r.name,'') AS 'Reçete Adı',
                   m.urun_adi AS 'Malzeme', ri.qty AS 'Miktar'
            FROM recipes r
            JOIN urunler p ON p.id = r.product_id
            LEFT JOIN recipe_items ri ON ri.recipe_id = r.id
            LEFT JOIN urunler m ON m.id = ri.material_id
            WHERE p.id = ?
            ORDER BY m.urun_adi
        """
        return export_from_query(title, sql, (int(product_id),), fmt, prefix)

def export_hareketler(fmt: str = "xlsx", urun_id: Optional[int] = None, date_from: Optional[str] = None, date_to: Optional[str] = None) -> str:
    title = "Stok Hareketleri"; prefix = "hareketler"
    sql = """
        SELECT tarih AS 'Tarih', urun_id AS 'Ürün ID', urun_adi AS 'Ürün',
               islem_tipi AS 'İşlem', degisim_miktari AS 'Değişim',
               onceki_miktar AS 'Önceki', sonraki_miktar AS 'Sonraki',
               aciklama AS 'Açıklama', baglantili_islem_id AS 'Grup ID'
        FROM stok_hareketleri
    """
    filters: List[str] = []
    params: List[Any] = []

    if urun_id is not None:
        filters.append("urun_id = ?"); params.append(int(urun_id))
        title = f"Stok Hareketleri (Ürün #{urun_id})"; prefix = f"hareketler_urun_{urun_id}"
    if date_from:
        filters.append("datetime(tarih) >= datetime(?)"); params.append(date_from)
    if date_to:
        filters.append("datetime(tarih) <= datetime(?)"); params.append(date_to)

    if filters:
        sql += " WHERE " + " AND ".join(filters)
    sql += " ORDER BY datetime(tarih) DESC, id DESC"

    return export_from_query(title, sql, tuple(params), fmt, prefix)

def export_custom(sql: str, params: Tuple = (), fmt: str = "xlsx", title: str = "Dışa Aktarım", filename_prefix: Optional[str] = None) -> str:
    return export_from_query(title, sql, params, fmt, filename_prefix or "custom_export")

# === UI: DisariAktarDialog ===
class DisariAktarDialog(QDialog):
    """
    Ana pencereden self.table (QTableWidget) ve self.arama_kutusu (QLineEdit) varsa,
    'Seçili Ürün' ve 'Arama filtresi' seçenekleri otomatik çalışır.
    """
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("📤 Dışa Aktar")
        self.setMinimumWidth(460)

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.cmb_kategori = QComboBox()
        self.cmb_kategori.addItems([
            "Stoklar (Tümü)",
            "Stoklar (Minimum Altı)",
            "Stoklar (Arama Filtresi)",
            "Stoklar (Seçili Ürün)",
            "Reçeteler (Tümü)",
            "Reçete (Seçili Ürün)",
            "Hareketler (Tümü)",
            "Hareketler (Seçili Ürün)",
            "Hareketler (Tarih Aralığı)",
            "Özel SQL"
        ])
        self.cmb_kategori.currentIndexChanged.connect(self._toggle_inputs)

        self.cmb_format = QComboBox()
        self.cmb_format.addItems(["xlsx", "csv", "pdf"])

        self.txt_ara = QLineEdit()
        self.txt_ara.setPlaceholderText("ürün adı/barkod… (opsiyonel)")

        self.txt_date_from = QLineEdit()
        self.txt_date_from.setPlaceholderText("YYYY-MM-DD veya YYYY-MM-DD HH:MM:SS")

        self.txt_date_to = QLineEdit()
        self.txt_date_to.setPlaceholderText("YYYY-MM-DD veya YYYY-MM-DD HH:MM:SS")

        self.txt_sql = QTextEdit()
        self.txt_sql.setPlaceholderText("SELECT ...\nÖrn: SELECT * FROM urunler WHERE miktar < COALESCE(min_seviye,0)")

        form.addRow("Veri:", self.cmb_kategori)
        form.addRow("Format:", self.cmb_format)
        form.addRow("Arama:", self.txt_ara)
        form.addRow("Başlangıç Tarihi:", self.txt_date_from)
        form.addRow("Bitiş Tarihi:", self.txt_date_to)
        form.addRow("Özel SQL:", self.txt_sql)
        lay.addLayout(form)

        row = QHBoxLayout()
        btn_ok = QPushButton("Dışa Aktar")
        btn_ok.clicked.connect(self._export)
        row.addStretch(1)
        row.addWidget(btn_ok)
        lay.addLayout(row)

        self._toggle_inputs()

        # Ana penceredeki arama kutusunu otomatik taşı
        try:
            if getattr(parent, "arama_kutusu", None):
                self.txt_ara.setText(parent.arama_kutusu.text())
        except Exception:
            pass

    def _toggle_inputs(self):
        mode = self.cmb_kategori.currentText()
        self.txt_ara.setVisible(mode == "Stoklar (Arama Filtresi)")
        self.txt_date_from.setVisible(mode == "Hareketler (Tarih Aralığı)")
        self.txt_date_to.setVisible(mode == "Hareketler (Tarih Aralığı)")
        self.txt_sql.setVisible(mode == "Özel SQL)")

    def _selected_product_id(self) -> Optional[int]:
        try:
            table = self.parent().table
            r = table.currentRow()
            if r < 0: return None
            item = table.item(r, 0)
            return int(item.text()) if item else None
        except Exception:
            return None

    def _open_file_question(self, path: str):
        if not path:
            return
        ret = QMessageBox.question(self, "Tamam", f"Dışa aktarıldı:\n{path}\n\nDosyayı açmak ister misiniz?",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ret == QMessageBox.Yes:
            try:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            except Exception as e:
                log_error(f"Dosya açılamadı: {e}")

    def _export(self):
        mode = self.cmb_kategori.currentText()
        fmt = self.cmb_format.currentText()
        path = None
        try:
            if mode == "Stoklar (Tümü)":
                path = export_stoklar(fmt=fmt)

            elif mode == "Stoklar (Minimum Altı)":
                path = export_stoklar(fmt=fmt, only_below_min=True)

            elif mode == "Stoklar (Arama Filtresi)":
                search = (self.txt_ara.text() or "").strip() or None
                path = export_stoklar(fmt=fmt, search=search)

            elif mode == "Stoklar (Seçili Ürün)":
                pid = self._selected_product_id()
                if pid is None:
                    QMessageBox.warning(self, "Uyarı", "Lütfen ana listeden bir ürün seçin.")
                    return
                path = export_stoklar(fmt=fmt, urun_id=pid)

            elif mode == "Reçeteler (Tümü)":
                path = export_receteler(fmt=fmt)

            elif mode == "Reçete (Seçili Ürün)":
                pid = self._selected_product_id()
                if pid is None:
                    QMessageBox.warning(self, "Uyarı", "Lütfen ana listeden bir ürün seçin.")
                    return
                path = export_receteler(fmt=fmt, product_id=pid)

            elif mode == "Hareketler (Tümü)":
                path = export_hareketler(fmt=fmt)

            elif mode == "Hareketler (Seçili Ürün)":
                pid = self._selected_product_id()
                if pid is None:
                    QMessageBox.warning(self, "Uyarı", "Lütfen ana listeden bir ürün seçin.")
                    return
                path = export_hareketler(fmt=fmt, urun_id=pid)

            elif mode == "Hareketler (Tarih Aralığı)":
                d1 = (self.txt_date_from.text() or "").strip() or None
                d2 = (self.txt_date_to.text() or "").strip() or None
                path = export_hareketler(fmt=fmt, date_from=d1, date_to=d2)

            elif mode == "Özel SQL":
                sql = self.txt_sql.toPlainText().strip()
                if not sql.lower().startswith("select"):
                    QMessageBox.warning(self, "Uyarı", "Sadece SELECT sorguları desteklenir.")
                    return
                path = export_custom(sql, fmt=fmt)

            if path:
                self._open_file_question(path)
            else:
                QMessageBox.warning(self, "Uyarı", "Dışa aktarma başarısız.")
        except Exception as e:
            log_error(f"Dışa aktarma hatası: {e}")
            QMessageBox.critical(self, "Hata", str(e))
