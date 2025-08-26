from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QComboBox, QLineEdit, QTableWidget,
    QHeaderView, QPushButton, QMessageBox
)
from .recete_core import (
    list_products_without_recipe_only_bitmis, list_materials_hammadde_only,
    get_conn, get_recipe_id_by_product_id, _safe_set_cell_widget,
    TrimSpinBox, DigitsOnlyLineEdit, PREC_MAX, PREC_DECIMALS, PREC_STEP,
    is_adet_unit, material_unit_from_cache
)

class YeniReceteTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)

        form = QFormLayout()
        self.cmb_urun = QComboBox()
        self.txt_ad = QLineEdit()
        self.txt_not = QLineEdit()
        form.addRow("Bitmiş Ürün:", self.cmb_urun)
        form.addRow("Reçete Adı (ops.):", self.txt_ad)
        form.addRow("Notlar (ops.):", self.txt_not)
        lay.addLayout(form)

        self.tbl = QTableWidget(0, 2)
        self.tbl.setHorizontalHeaderLabels(["Malzeme", "Miktar"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        lay.addWidget(self.tbl)

        btn_add = QPushButton("Satır Ekle")
        btn_del = QPushButton("Seçili Satırı Sil")
        btn_save = QPushButton("Kaydet")
        btn_add.clicked.connect(self._add_row)
        btn_del.clicked.connect(self._remove_row)
        btn_save.clicked.connect(self._save)
        lay.addWidget(btn_add)
        lay.addWidget(btn_del)
        lay.addWidget(btn_save)

        self._materials_cache = []
        self.refresh()

    # -------- helpers --------
    def _selected_material_ids(self):
        ids = set()
        for r in range(self.tbl.rowCount()):
            cmb = self.tbl.cellWidget(r, 0)
            if isinstance(cmb, QComboBox) and cmb.currentIndex() >= 0:
                ids.add(int(cmb.currentData()))
        return ids

    def _ensure_editor_for_row(self, row):
        cmb = self.tbl.cellWidget(row, 0)
        ed = self.tbl.cellWidget(row, 1)
        current_val = 0.0
        if hasattr(ed, "value"):
            try: current_val = float(ed.value())
            except Exception: current_val = 0.0
        mid = None
        if isinstance(cmb, QComboBox) and cmb.currentIndex() >= 0:
            try: mid = int(cmb.currentData())
            except Exception: mid = None
        unit = material_unit_from_cache(mid, self._materials_cache)
        if is_adet_unit(unit):
            # adet -> tam sayı zorlamıyoruz; TrimSpinBox kalsın, ama kaydet aşamasında kontrol var
            pass
        else:
            if not isinstance(ed, TrimSpinBox):
                spn = TrimSpinBox(self.tbl)
                spn.setMinimum(0.0); spn.setMaximum(PREC_MAX)
                spn.setDecimals(PREC_DECIMALS); spn.setSingleStep(PREC_STEP)
                spn.setSpecialValueText("0"); spn.setValue(float(current_val))
                _safe_set_cell_widget(self.tbl, row, 1, spn)

    def _ensure_combo_cell(self, row):
        prev = self.tbl.cellWidget(row, 0)
        current_mid = None
        if isinstance(prev, QComboBox) and prev.currentIndex() >= 0:
            current_mid = int(prev.currentData())
        cmb = QComboBox(self.tbl)

        selected_product_id = self.cmb_urun.currentData() if self.cmb_urun.currentIndex() >= 0 else None
        already = self._selected_material_ids()
        for rec in self._materials_cache:
            mid = int(rec["id"])
            if selected_product_id is not None and mid == selected_product_id:
                continue
            if mid in already and mid != current_mid:
                continue
            cmb.addItem(rec["urun_adi"], rec["id"])

        if current_mid is not None:
            idx = cmb.findData(current_mid)
            if idx >= 0:
                cmb.setCurrentIndex(idx)

        _safe_set_cell_widget(self.tbl, row, 0, cmb)
        try: cmb.currentIndexChanged.disconnect()
        except Exception: pass
        cmb.currentIndexChanged.connect(lambda _=None, rr=row: self._on_material_changed(rr))
        return cmb

    def _reconfigure_all_rows(self):
        for r in range(self.tbl.rowCount()):
            cmb = self._ensure_combo_cell(r)
            # filtreleri koruyarak combobox’ı güncelle
            current_mid = int(cmb.currentData()) if cmb.currentIndex() >= 0 else None
            cmb.blockSignals(True); cmb.clear()
            selected_product_id = self.cmb_urun.currentData() if self.cmb_urun.currentIndex() >= 0 else None
            already = self._selected_material_ids()
            for rec in self._materials_cache:
                mid = int(rec["id"])
                if selected_product_id is not None and mid == selected_product_id:
                    continue
                if mid in already and mid != current_mid:
                    continue
                cmb.addItem(rec["urun_adi"], rec["id"])
            if current_mid is not None:
                idx = cmb.findData(current_mid)
                if idx >= 0: cmb.setCurrentIndex(idx)
            cmb.blockSignals(False)

            self._ensure_editor_for_row(r)

    def _on_material_changed(self, row):  # sadece editör tipini gözden geçir
        self._ensure_editor_for_row(row)

    # -------- operations --------
    def _add_row(self):
        if not self._materials_cache:
            try: self._materials_cache = list_materials_hammadde_only()
            except Exception: self._materials_cache = []
        if not self._materials_cache:
            QMessageBox.warning(self, "Uyarı", "Listeye eklemek için tanımlı malzeme bulunamadı.")
            return
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)

        cmb = QComboBox(self.tbl)
        for rec in self._materials_cache:
            cmb.addItem(rec["urun_adi"], rec["id"])
        _safe_set_cell_widget(self.tbl, r, 0, cmb)
        try: cmb.currentIndexChanged.disconnect()
        except Exception: pass
        cmb.currentIndexChanged.connect(lambda _=None, rr=r: self._on_material_changed(rr))

        spn = TrimSpinBox(self.tbl)
        spn.setMinimum(0.0); spn.setMaximum(PREC_MAX)
        spn.setDecimals(PREC_DECIMALS); spn.setSingleStep(PREC_STEP)
        spn.setSpecialValueText("0")
        _safe_set_cell_widget(self.tbl, r, 1, spn)

        self._reconfigure_all_rows()

    def _remove_row(self):
        r = self.tbl.currentRow()
        if r >= 0:
            try:
                for c in range(self.tbl.columnCount()):
                    w = self.tbl.takeCellWidget(r, c)
                    if w: w.deleteLater()
            except Exception:
                pass
            self.tbl.removeRow(r)
            self._reconfigure_all_rows()

    def _collect_items(self):
        items, seen = [], set()
        for r in range(self.tbl.rowCount()):
            cmb = self.tbl.cellWidget(r, 0); ed = self.tbl.cellWidget(r, 1)
            if not cmb or not ed or cmb.currentIndex() < 0:
                QMessageBox.warning(self, "Uyarı", f"Satır {r+1} için malzeme seçin."); return None
            mid = int(cmb.currentData()); qty = float(ed.value())

            # adet olanlarda küsürat engeli
            if is_adet_unit(material_unit_from_cache(mid, self._materials_cache)) and qty != int(qty):
                QMessageBox.warning(self, "Uyarı", "Bu malzeme 'adet' türünde; küsüratlı miktar giremezsin."); return None

            if qty <= 0:
                QMessageBox.warning(self, "Uyarı", "Bir miktar belirtmedin."); return None
            if mid in seen:
                QMessageBox.warning(self, "Uyarı", f"Aynı malzeme birden fazla eklenemez. (Satır {r+1})"); return None
            seen.add(mid)
            items.append((mid, int(qty) if int(qty) == qty else qty))
        return items

    def _save(self):
        if self.cmb_urun.currentIndex() < 0:
            QMessageBox.warning(self, "Uyarı", "Bitmiş ürün seçin."); return
        product_id = int(self.cmb_urun.currentData())
        name = self.txt_ad.text().strip() or None
        notes = self.txt_not.text().strip() or None
        items = self._collect_items()
        if not items: return
        if get_recipe_id_by_product_id(product_id) is not None:
            QMessageBox.critical(self, "Hata", "Bu ürün için zaten bir reçete var."); return

        conn = None
        try:
            conn = get_conn()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO recipes(product_id, name, notes) VALUES (?, ?, ?)", (product_id, name, notes))
            recipe_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            for mid, qty in items:
                conn.execute("INSERT INTO recipe_items(recipe_id, material_id, qty) VALUES (?, ?, ?)", (recipe_id, mid, qty))
            conn.commit()
            QMessageBox.information(self, "Başarılı", "Reçete oluşturuldu.")
            self.refresh()
        except Exception as e:
            try:
                if conn: conn.rollback()
            except Exception:
                pass
            QMessageBox.critical(self, "Hata", str(e))
        finally:
            try:
                if conn: conn.close()
            except Exception:
                pass

    def refresh(self):
        self.cmb_urun.blockSignals(True); self.cmb_urun.clear()
        for row in list_products_without_recipe_only_bitmis():
            self.cmb_urun.addItem(row["urun_adi"], row["id"])
        self.cmb_urun.blockSignals(False)

        try: self._materials_cache = list_materials_hammadde_only()
        except Exception: self._materials_cache = []

        self._reconfigure_all_rows()
