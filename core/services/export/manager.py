from __future__ import annotations

from typing import List, Optional, Sequence, Tuple
from PyQt5.QtWidgets import (
    QWidget, QPushButton, QDialog, QVBoxLayout, QHBoxLayout,
    QCheckBox, QLabel, QLineEdit, QFileDialog,
    QMessageBox, QTableWidget, QTableWidgetItem, QScrollArea, QWidget as QW
)
from PyQt5.QtCore import Qt
from .config import _ExportConfig
from .widgets import WhiteBoxCheckBox
from .common_utils import qtable_visible_rows_copy, qtable_to_lists, format_dates_in_rows, now_str_tr
from .excel_utils import export_to_excel
from .pdf_utils import export_to_pdf
from .errors import ExportError


class ExportManager:
    """Tek noktadan dışa aktarım yöneticisi.

    - configure(...) ile firma / logo / alt bilgi ayarla (main.py içinde yapılır).
    - create_export_button(table, title, parent) ile buton oluştur.
      Buton tıklandığında kolon seçme + PDF/Excel seçim diyalogu açılır.
    """

    def __init__(self) -> None:
        self._conf = _ExportConfig()

    # ---- KURULUM ----
    def configure(self,
                  company: Optional[dict] = None,
                  logo_path: Optional[str] = None,
                  footer_text: Optional[str] = None,
                  default_filename: Optional[str] = None) -> None:
        self._conf.company = company or None
        self._conf.logo_path = logo_path
        self._conf.footer_text = footer_text
        if default_filename:
            self._conf.default_filename = default_filename

    # ---- ARAÇLAR ----
    def _collect_headers(self, table: QTableWidget) -> List[str]:
        out: List[str] = []
        for c in range(table.columnCount()):
            it = table.horizontalHeaderItem(c)
            out.append(it.text() if it else f"Sütun {c+1}")
        return out

    def _export_dialog(self, parent: QWidget, headers: List[str]) -> Tuple[Optional[str], List[int], str]:
        """Kullanıcıya:
        - Hangi sütunlar?
        - PDF mi Excel mi?
        - Çıkış dosyası yolu?
        sorularını sorar.
        """
        dlg = QDialog(parent)
        dlg.setWindowTitle("Dışa Aktar")
        layout = QVBoxLayout(dlg)

        layout.addWidget(QLabel("Dahil edilecek sütunları seçin:"))

        # Kaydırılabilir sütun listesi
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        cont = QW()
        v = QVBoxLayout(cont)

        checks: List[QCheckBox] = []
        for i, h in enumerate(headers):
            cb = WhiteBoxCheckBox(h)
            cb.setChecked(True)
            cb.setProperty("col_index", i)
            checks.append(cb)
            v.addWidget(cb)

        cont.setLayout(v)
        scroll.setWidget(cont)
        layout.addWidget(scroll)

        # Dosya adı ve tip
        name_line = QLineEdit(self._conf.default_filename)
        layout.addWidget(QLabel("Dosya adı (uzantısız):"))
        layout.addWidget(name_line)

        # Tip
        type_row = QHBoxLayout()
        pdf_cb = WhiteBoxCheckBox("PDF"); pdf_cb.setChecked(True)
        xlsx_cb = WhiteBoxCheckBox("Excel (XLSX)")
        def on_pdf_checked(state):
            if state:
                xlsx_cb.setChecked(False)
            elif not xlsx_cb.isChecked():
                xlsx_cb.setChecked(True)
        def on_xlsx_checked(state):
            if state:
                pdf_cb.setChecked(False)
            elif not pdf_cb.isChecked():
                pdf_cb.setChecked(True)
        pdf_cb.stateChanged.connect(on_pdf_checked)
        xlsx_cb.stateChanged.connect(on_xlsx_checked)
        type_row.addWidget(pdf_cb); type_row.addWidget(xlsx_cb)
        layout.addLayout(type_row)

        # Butonlar
        btn_row = QHBoxLayout()
        ok_btn = QPushButton("Dışa Aktar")
        cancel_btn = QPushButton("İptal")
        btn_row.addWidget(ok_btn); btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

        chosen_path: Optional[str] = None
        chosen_kind: str = "pdf"

        def choose_and_accept():
            nonlocal chosen_path, chosen_kind
            chosen_kind = "xlsx" if xlsx_cb.isChecked() else "pdf"
            base = name_line.text().strip() or self._conf.default_filename
            suffix = ".xlsx" if chosen_kind == "xlsx" else ".pdf"
            filters = "Excel Dosyası (*.xlsx)" if chosen_kind == "xlsx" else "PDF Dosyası (*.pdf)"
            path, _ = QFileDialog.getSaveFileName(dlg, "Kaydet", base + suffix, filters)
            if path:
                chosen_path = path
                dlg.accept()

        ok_btn.clicked.connect(choose_and_accept)
        cancel_btn.clicked.connect(dlg.reject)

        accepted = dlg.exec_() == QDialog.Accepted
        if not accepted or not chosen_path:
            return None, [], ""

        selected_cols = [cb.property("col_index") for cb in checks if cb.isChecked()]
        if not selected_cols:
            QMessageBox.warning(parent, "Uyarı", "En az bir sütun seçmelisiniz.")
            return None, [], ""

        return chosen_path, selected_cols, ("xlsx" if xlsx_cb.isChecked() else "pdf")

    # ---- KAMU API ----
    def create_export_button(self, table: QTableWidget, title: str, parent: QWidget) -> QPushButton:
        btn = QPushButton("Dışa Aktar")
        def on_clicked():
            try:
                headers = self._collect_headers(table)
                path, selected_cols, kind = self._export_dialog(parent, headers)
                if not path:
                    return  # iptal edildi
                # Görünür satılar + seçilen sütunlar
                tmp = qtable_visible_rows_copy(table, selected_cols)
                h, rows = qtable_to_lists(tmp)
                rows = format_dates_in_rows(h, rows)

                if kind == "xlsx":
                    export_to_excel(headers=h, rows=rows, path=path, title=title, footer_text=self._conf.footer_text)
                else:
                    export_to_pdf(headers=h, rows=rows, path=path, title=title,
                                  company_lines=self._conf.company_lines(),
                                  logo_path=self._conf.logo_path,
                                  footer_text=self._conf.footer_text)
                QMessageBox.information(parent, "Bilgi", f"Dışa aktarım tamamlandı:\n{path}")
            except ExportError as ee:
                QMessageBox.critical(parent, "Hata", str(ee))
            except Exception as e:
                QMessageBox.critical(parent, "Hata", f"Beklenmedik hata: {e}")
        btn.clicked.connect(on_clicked)
        return btn
