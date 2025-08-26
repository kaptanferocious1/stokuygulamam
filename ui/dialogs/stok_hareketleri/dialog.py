from __future__ import annotations
import json
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox,
    QAbstractItemView, QWidget, QComboBox, QDateTimeEdit, QTableWidget, QTableWidgetItem
)
from PyQt5.QtCore import Qt, QDateTime, QTimer
from PyQt5.QtWidgets import QHeaderView

from core.utils.logger import log_exception, log_info

# Export modları (eski davranışı aynen koru)
try:
    from export_manager import export_excel_dialog, export_pdf_dialog  # type: ignore
    _EXPORT_MODE = "func"
    ExportManager = None  # type: ignore
except Exception:
    try:
        from core.services.export_manager import ExportManager  # type: ignore
        _EXPORT_MODE = "class"
        export_excel_dialog = None  # type: ignore
        export_pdf_dialog = None  # type: ignore
    except Exception:
        _EXPORT_MODE = "missing"
        ExportManager = None  # type: ignore
        export_excel_dialog = None  # type: ignore
        export_pdf_dialog = None  # type: ignore

try:
    from stok_hareket_geri_al import geri_al_grup
except Exception:
    geri_al_grup = None  # opsiyonel

from .types import FILTER_OPTIONS
from .helpers import (
    badge, centered, humanize_islem_tipi, fmt_tarih_readable, is_update_record,
    compute_effect, fmt_degisim_badge, is_yeni_stok_acilisi, extract_kv_note,
    extract_update_lines, min_max_dt_from_rows, extract_purchase
)
from .data import MovementRepository

class StokHareketleriDialog(QDialog):
    """
    Orijinal dosyadaki diyalog ile birebir davranış — sadece parçalanmış mimari.
    """
    def __init__(self, urun_id, urun_adi):
        super().__init__()
        self.setWindowTitle(f"📊 {urun_adi} - Stok Hareketleri")
        self.setMinimumWidth(1100)
        self.setMinimumHeight(600)
        self.resize(1250, 780)
        self.urun_id = urun_id
        self.urun_adi = urun_adi

        self.repo = MovementRepository()
        self._row_group_ids = {}
        self._all_rows = []
        self._current_qty = 0.0

        self.layout = QVBoxLayout(self)

        # --- Filtre Çubuğu ---
        filt = QHBoxLayout()
        filt.addWidget(QLabel("Başlangıç:"))
        self.dt_start = QDateTimeEdit(self)
        self.dt_start.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.dt_start.setCalendarPopup(True)
        self.dt_start.setDateTime(QDateTime.currentDateTime().addDays(-7))
        filt.addWidget(self.dt_start)

        filt.addWidget(QLabel("Bitiş:"))
        self.dt_end = QDateTimeEdit(self)
        self.dt_end.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.dt_end.setCalendarPopup(True)
        self.dt_end.setDateTime(QDateTime.currentDateTime().addSecs(60))
        filt.addWidget(self.dt_end)

        filt.addWidget(QLabel("İşlem Türü:"))
        self.cmb_type = QComboBox(self)
        self.cmb_type.addItems([label for (label, _code) in FILTER_OPTIONS])
        filt.addWidget(self.cmb_type)

        self.btn_apply = QPushButton("Filtrele")
        self.btn_apply.clicked.connect(self._apply_filters)
        filt.addWidget(self.btn_apply)

        self.btn_clear = QPushButton("Temizle")
        self.btn_clear.clicked.connect(self._clear_filters)
        filt.addWidget(self.btn_clear)

        filt.addStretch(1)
        self.layout.addLayout(filt)

        # --- Üst Bilgi (Toplamlar) ---
        top = QHBoxLayout()
        self.baslik = QLabel(f"“{self.urun_adi}” hareket geçmişi")
        self.baslik.setAlignment(Qt.AlignLeft)
        top.addWidget(self.baslik)
        top.addStretch(1)

        self.lbl_totals = QLabel("")   # Toplam Giriş / Çıkış / Net
        self.lbl_totals.setStyleSheet("font-weight:600; color:#333;")
        top.addWidget(self.lbl_totals)

        # Export düğmeleri (moda göre)
        if _EXPORT_MODE == "class" and ExportManager is not None:
            self._exporter = ExportManager(self)
            def _do_excel():
                self._exporter.export_excel_dialog(self.table, f"{self.urun_adi} - Hareketler")
            def _do_pdf():
                self._exporter.export_pdf_dialog(self.table, f"{self.urun_adi} - Hareketler")
        elif _EXPORT_MODE == "func" and export_excel_dialog and export_pdf_dialog:
            def _do_excel():
                export_excel_dialog(self, self.table, f"{self.urun_adi} - Hareketler")
            def _do_pdf():
                export_pdf_dialog(self, self.table, f"{self.urun_adi} - Hareketler")
        else:
            def _do_excel():
                QMessageBox.warning(self, "Export", "Export özelliği yüklenemedi (export_manager bulunamadı).")
            def _do_pdf():
                QMessageBox.warning(self, "Export", "Export özelliği yüklenemedi (export_manager bulunamadı).")

        self.btn_export_xlsx = QPushButton("Excel’e Aktar")
        self.btn_export_xlsx.clicked.connect(_do_excel)
        top.addWidget(self.btn_export_xlsx)

        self.btn_export_pdf = QPushButton("PDF’e Aktar")
        self.btn_export_pdf.clicked.connect(_do_pdf)
        top.addWidget(self.btn_export_pdf)

        self.btn_yenile = QPushButton("Yenile")
        self.btn_yenile.clicked.connect(self.hareketleri_yukle)
        top.addWidget(self.btn_yenile)

        self.btn_grup_geri_al = QPushButton("Seçili Grubu Geri Al")
        self.btn_grup_geri_al.clicked.connect(self._secili_grubu_geri_al)
        self.btn_grup_geri_al.setVisible(False)
        top.addWidget(self.btn_grup_geri_al)

        self.layout.addLayout(top)

        # --- Tablo ---
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Tarih", "İşlem Türü", "Değişim", "Açıklama", "Bakiye", "Geri Al"
        ])
        self.table.setSortingEnabled(True)
        self.table.setWordWrap(True)
        try:
            self.table.setTextElideMode(Qt.ElideNone)
        except Exception:
            pass
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setMouseTracking(True)
        self.table.itemEntered.connect(lambda *_: QTimer.singleShot(0, self.table.resizeRowsToContents))

        h = self.table.horizontalHeader()
        for i in range(6):
            h.setSectionResizeMode(i, QHeaderView.Stretch)

        v = self.table.verticalHeader()
        v.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.sectionResized.connect(lambda *_: QTimer.singleShot(0, self.table.resizeRowsToContents))

        # Kolon genişlik önerileri
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 160)
        self.table.setColumnWidth(2, 110)
        self.table.setColumnWidth(3, 600)
        self.table.setColumnWidth(4, 120)
        self.table.setColumnWidth(5, 110)

        self.layout.addWidget(self.table)

        self.info_label = QLabel("")
        self.info_label.setStyleSheet("color: #666;")
        self.layout.addWidget(self.info_label)

        self.hareketleri_yukle()
        QTimer.singleShot(0, lambda: self.table.sortItems(0, Qt.DescendingOrder))

    # ---------- Yardımcılar ----------
    def _selected_filter_code(self):
        sel = (self.cmb_type.currentText() or "").strip()
        for label, code in FILTER_OPTIONS:
            if label == sel:
                return code
        return None

    def _add_table_row(self, row_index, hareket, onceki=None, sonraki=None, is_first: bool = False):
        (hareket_id, tarih, islem_tipi, degisim, aciklama, reverted, revert_of_id, grup_id, ref_no) = hareket

        # 1) Tarih
        tarih_txt = fmt_tarih_readable(tarih)
        it_tarih = QTableWidgetItem(tarih_txt)
        it_tarih.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(row_index, 0, it_tarih)

        # 2) İşlem türü (rozet)
        is_update = is_update_record(islem_tipi, aciklama)
        etiket, renk, _ = humanize_islem_tipi("update" if is_update else islem_tipi)

        # “Yeni Stok Açılışı” algısı (update değilse)
        code = (islem_tipi or "").strip().lower()
        if not is_update and code in {"in", "stok giriş", "giriş"}:
            eff_tmp = compute_effect(islem_tipi, degisim, aciklama)
            is_opening = False
            if is_yeni_stok_acilisi(aciklama):
                is_opening = True
            elif is_first and eff_tmp is not None:
                try:
                    is_opening = (abs(float(onceki or 0)) < 1e-12) and (eff_tmp > 0)
                except Exception:
                    is_opening = False
            if is_opening:
                etiket, renk = "Yeni Stok Açılışı", "#2563eb"

        # Geri al etiketi
        if bool(reverted):
            etiket, renk = "Geri Alındı", "#6b7280"

        badge_islem = badge(etiket, renk)
        self.table.setCellWidget(row_index, 1, centered(badge_islem))

        # 3) Değişim (rozet)
        badge_degisim = fmt_degisim_badge(islem_tipi, degisim, aciklama)
        self.table.setCellWidget(row_index, 2, centered(badge_degisim))

        # 4) Açıklama
        full_desc = ""
        if is_update:
            update_lines = extract_update_lines(aciklama)
            full_desc = "\n".join(update_lines) if update_lines else "Ürün bilgileri güncellendi."
        else:
            aciklama_str = (aciklama or "").strip()
            looks_like_json = aciklama_str.startswith("{") or aciklama_str.startswith("[")
            if aciklama_str and not looks_like_json:
                note_only = extract_kv_note(aciklama_str)
                full_desc = (note_only or aciklama_str).replace("\r\n", "\n").replace("\r", "\n")
            else:
                lines = []
                eff = compute_effect(islem_tipi, degisim, aciklama)
                if eff is None:
                    lines.append("Stok hareketi kaydı.")
                else:
                    adet = int(abs(eff)) if float(abs(eff)).is_integer() else abs(eff)
                    lines.append(f"{'Stoğa' if eff > 0 else 'Stoktan'} {adet} birim "
                                 f"{'eklendi' if eff > 0 else 'düşüldü'}.")
                if onceki is not None and sonraki is not None:
                    lines.append(
                        f"Öncesi: {int(onceki) if float(onceki).is_integer() else onceki} - "
                        f"Sonrası: {int(sonraki) if float(sonraki).is_integer() else sonraki}"
                    )
                if eff is not None and eff > 0:
                    supplier, price, vat = extract_purchase(aciklama)
                    if supplier:
                        if price is not None:
                            lines.append(f"{supplier} firmasından {price} TL + KDV olarak tedarik edildi."
                                         if isinstance(price, str) else f"{supplier} firmasından tedarik edildi.")
                        else:
                            lines.append(f"{supplier} firmasından tedarik edildi.")
                full_desc = "\n".join(lines).strip()

        # Metni hem item hem QLabel olarak koy (sıralama + görünüm)
        desc_item = QTableWidgetItem(full_desc)
        desc_item.setTextAlignment(Qt.AlignCenter)
        desc_item.setFlags(desc_item.flags() & ~Qt.ItemIsEditable)
        desc_item.setToolTip(full_desc)
        self.table.setItem(row_index, 3, desc_item)

        lbl_desc = QLabel(full_desc)
        lbl_desc.setWordWrap(True)
        lbl_desc.setAlignment(Qt.AlignCenter)
        lbl_desc.setToolTip(full_desc)
        self.table.setCellWidget(row_index, 3, lbl_desc)

        # 5) Bakiye (Running Balance)
        if onceki is None or sonraki is None:
            bakiye_txt = ""
        else:
            bakiye_val = sonraki
            bakiye_txt = f"{int(bakiye_val) if float(bakiye_val).is_integer() else bakiye_val}"
        it_bakiye = QTableWidgetItem(bakiye_txt)
        it_bakiye.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(row_index, 4, it_bakiye)

        # 6) Geri Al butonu
        btn_geri_al = QPushButton("↩ Geri Al")
        btn_geri_al.setFixedHeight(22)
        btn_geri_al.setStyleSheet("""
            QPushButton {
                padding: 1px 6px;
                border-radius: 10px;
                font-weight: 600;
                font-size: 12px;
            }
        """)
        disabled = bool(reverted) or (revert_of_id is not None) or is_update
        btn_geri_al.setEnabled(not disabled)
        if disabled:
            btn_geri_al.setText("—")
        else:
            btn_geri_al.clicked.connect(lambda _, h_id=hareket_id: self.geri_al(hareket_id))
        self.table.setCellWidget(row_index, 5, centered(btn_geri_al))

        self._row_group_ids[row_index] = grup_id

    # ---------- Veri yükleme & filtreleme ----------
    def _reload_all_rows(self):
        self._all_rows, self._current_qty = self.repo.reload_all_rows(self.urun_id)

    def hareketleri_yukle(self):
        try:
            self._reload_all_rows()
            self._apply_filters()
        except Exception:
            log_exception(f"Stok hareketleri yüklenemedi | Ürün ID: {self.urun_id}")
            QMessageBox.critical(self, "Hata", "Hareketler yüklenemedi.")

    def _set_date_range_to_all(self):
        mins, maxs = min_max_dt_from_rows(self._all_rows)
        if mins is None or maxs is None:
            self.dt_start.setDateTime(QDateTime.fromString("2000-01-01 00:00", "yyyy-MM-dd HH:mm"))
            self.dt_end.setDateTime(QDateTime.currentDateTime().addYears(50))
        else:
            self.dt_start.setDateTime(mins)
            self.dt_end.setDateTime(maxs.addSecs(1))  # üst sınırı kapsayıcı olsun

    def _clear_filters(self):
        try:
            self.cmb_type.setCurrentIndex(0)
            self._reload_all_rows()
            self._set_date_range_to_all()
            self._apply_filters()
            QTimer.singleShot(0, lambda: self.table.sortItems(0, Qt.DescendingOrder))
        except Exception:
            log_exception("Temizle işleminde hata")
            QMessageBox.critical(self, "Hata", "Filtreler sıfırlanamadı.")

    def _apply_filters(self):
        start_dt = self.dt_start.dateTime()
        end_dt   = self.dt_end.dateTime()
        type_code = self._selected_filter_code()

        filtered = self.repo.apply_filters(self._all_rows, start_dt, end_dt, type_code)
        self._populate_table(filtered)

    def _populate_table(self, rows):
        was_sorted = self.table.isSortingEnabled()
        if was_sorted:
            self.table.setSortingEnabled(False)

        self.table.setRowCount(0)
        self._row_group_ids.clear()

        if not rows:
            self.info_label.setText("Filtreye uygun kayıt bulunamadı.")
            self.btn_grup_geri_al.setVisible(False)
            self.lbl_totals.setText("")
            if was_sorted:
                self.table.setSortingEnabled(True)
            return
        else:
            self.info_label.setText("")

        any_group = False
        anlik = self._current_qty
        n = len(rows)

        toplam_giris = 0.0
        toplam_cikis = 0.0

        for idx, hareket in enumerate(rows):
            eff = compute_effect(hareket[2], hareket[3], hareket[4])
            if eff is None:
                onceki = None
                sonraki = None
            else:
                # Running balance: liste yeni→eski
                sonraki = anlik
                onceki = anlik - eff
                anlik = onceki

                if eff > 0:
                    toplam_giris += eff
                elif eff < 0:
                    toplam_cikis += abs(eff)

            is_first = (idx == n - 1)
            r = self.table.rowCount()
            self.table.insertRow(r)
            self._add_table_row(r, hareket, onceki, sonraki, is_first=is_first)

            if hareket[7]:
                any_group = True

        self.btn_grup_geri_al.setVisible(bool(geri_al_grup) and any_group)

        toplam = self.table.rowCount()
        net = toplam_giris - toplam_cikis
        def _fmt(x):  # üç ondalığa kadar
            return int(x) if float(x).is_integer() else round(x, 3)

        self.lbl_totals.setText(
            f"Toplam Giriş: {_fmt(toplam_giris)} | "
            f"Toplam Çıkış: {_fmt(toplam_cikis)} | "
            f"Net: {_fmt(net)}"
        )

        QTimer.singleShot(0, self.table.resizeRowsToContents)

        if was_sorted:
            self.table.setSortingEnabled(True)
            self.table.sortItems(0, Qt.DescendingOrder)

        log_info(f"Ürün ID {self.urun_id} için {toplam} hareket (filtreli) listelendi.")

    # ---------- Geri alma ----------
    def _secili_grubu_geri_al(self):
        if not bool(geri_al_grup):
            QMessageBox.information(self, "Bilgi", "Grup geri alma özelliği etkin değil.")
            return
        r = self.table.currentRow()
        if r < 0:
            QMessageBox.information(self, "Bilgi", "Lütfen tablodan bir satır seçin.")
            return
        gid = self._row_group_ids.get(r)
        if not gid:
            QMessageBox.information(self, "Bilgi", "Seçilen kayıtta Grup ID yok.")
            return

        cevap = QMessageBox.question(
            self, "Grup Geri Alma",
            f"Bu gruptaki tüm işlemleri geri almak istiyor musunuz?\nGrup ID: {gid}",
            QMessageBox.Yes | QMessageBox.No
        )
        if cevap != QMessageBox.Yes:
            return

        try:
            geri_al_grup(self, gid)
            self.hareketleri_yukle()
        except Exception:
            log_exception("Grup geri alma hatası")
            QMessageBox.critical(self, "Hata", "Grup geri alma başarısız.")

    def geri_al(self, hareket_id):
        try:
            from core.services.hareket_undo_service import geri_al_hareket
        except Exception:
            log_exception("Geri alma fonksiyonu import edilemedi")
            QMessageBox.critical(self, "Hata", "Geri alma işlemi başlatılamadı.")
            return

        cevap = QMessageBox.question(
            self, "İşlemi Geri Al",
            "Bu işlemi geri almak istiyor musunuz?",
            QMessageBox.Yes | QMessageBox.No
        )
        if cevap == QMessageBox.Yes:
            try:
                basarili, mesaj = geri_al_hareket(hareket_id)
                if basarili:
                    QMessageBox.information(self, "Geri Alındı", mesaj)
                    self.hareketleri_yukle()
                else:
                    QMessageBox.warning(self, "İşlem Başarısız", mesaj)
            except Exception:
                log_exception("Geri alma sırasında hata oluştu")
                QMessageBox.critical(self, "Hata", "İşlem geri alınamadı.")
