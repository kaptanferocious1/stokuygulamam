from contextlib import closing
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit, QTableWidget,
    QHeaderView, QPushButton, QMessageBox, QDoubleSpinBox, QSpinBox
)

# recete_core içerisinde eski receteler.py’den ayrılmış yardımcılar varsayılıyor
from .recete_core import (
    list_products_with_recipe_only_bitmis, list_materials_hammadde_only,
    get_conn, fetch_recipe_items, get_recipe_id_by_product_id, _safe_set_cell_widget,
    DigitsOnlyLineEdit, TrimSpinBox, PREC_MAX, PREC_DECIMALS, PREC_STEP,
    is_adet_unit, material_unit_from_cache
)


class ReceteDuzenleTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)

        # Üst form
        top = QHBoxLayout()
        self.cmb_urun = QComboBox()
        self.txt_ad = QLineEdit()
        self.txt_not = QLineEdit()
        top.addWidget(QLabel("Ürün:")); top.addWidget(self.cmb_urun)
        top.addWidget(QLabel("Ad:"));   top.addWidget(self.txt_ad)
        top.addWidget(QLabel("Not:"));  top.addWidget(self.txt_not)
        lay.addLayout(top)

        # Tablo
        self.tbl = QTableWidget(0, 2)
        self.tbl.setColumnCount(2)
        self.tbl.setHorizontalHeaderLabels(["Malzeme", "Miktar"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        lay.addWidget(self.tbl)

        # Butonlar
        btns = QHBoxLayout()
        self.btn_add = QPushButton("Satır Ekle")
        self.btn_del = QPushButton("Seçili Satırı Sil")
        self.btn_del_recipe = QPushButton("Reçeteyi Sil")
        self.btn_del_recipe.setStyleSheet("QPushButton{color:#b00020;font-weight:600}")
        self.btn_save = QPushButton("Kaydet")
        btns.addWidget(self.btn_add); btns.addWidget(self.btn_del)
        btns.addWidget(self.btn_del_recipe); btns.addStretch(1); btns.addWidget(self.btn_save)
        lay.addLayout(btns)

        # Cache (id, urun_adi, miktar_turu)
        self._materials_cache = []

        # Sinyaller
        self.btn_add.clicked.connect(self._add_row)
        self.btn_del.clicked.connect(self._remove_current)
        self.btn_save.clicked.connect(self._save)
        self.btn_del_recipe.clicked.connect(self._delete_recipe)
        self.cmb_urun.currentIndexChanged.connect(self._load_recipe)

        # İlk yük
        self.refresh()

        # İlk render sonrası bir kez daha toparla
        QTimer.singleShot(0, self._reconfigure_all_rows)

    # ------------ Yardımcılar ------------
    def _selected_material_ids(self):
        ids = set()
        for r in range(self.tbl.rowCount()):
            cmb = self.tbl.cellWidget(r, 0)
            if isinstance(cmb, QComboBox) and cmb.currentIndex() >= 0:
                try:
                    ids.add(int(cmb.currentData()))
                except Exception:
                    pass
        return ids

    def _ensure_editor_for_row(self, row: int):
        """Satırın miktar editörünü malzemenin birimine göre (adet/ondalık) ayarla."""
        cmb = self.tbl.cellWidget(row, 0)
        editor = self.tbl.cellWidget(row, 1)

        cur_val = 0.0
        if isinstance(editor, (QDoubleSpinBox, QSpinBox)):
            try:
                cur_val = float(editor.value())
            except Exception:
                cur_val = 0.0

        mid = None
        if isinstance(cmb, QComboBox) and cmb.currentIndex() >= 0:
            try:
                mid = int(cmb.currentData())
            except Exception:
                mid = None

        unit = material_unit_from_cache(mid, self._materials_cache)
        if is_adet_unit(unit):
            # Adet → tam sayı spin + sadece rakam girişi
            if not isinstance(editor, QSpinBox):
                spn = QSpinBox(self.tbl)
                spn.setMinimum(0)
                spn.setMaximum(2_000_000_000)  # güvenli tavan
                spn.setSingleStep(1)
                spn.setSpecialValueText("0")
                spn.setValue(int(round(cur_val)))
                spn.setLineEdit(DigitsOnlyLineEdit())
                _safe_set_cell_widget(self.tbl, row, 1, spn)
            else:
                editor.setMaximum(2_000_000_000)
                if editor.lineEdit() and not isinstance(editor.lineEdit(), DigitsOnlyLineEdit):
                    editor.setLineEdit(DigitsOnlyLineEdit())
        else:
            # Ondalık → TrimSpinBox
            if not isinstance(editor, TrimSpinBox):
                spn = TrimSpinBox(self.tbl)
                spn.setMinimum(0.0)
                spn.setMaximum(PREC_MAX)
                spn.setDecimals(PREC_DECIMALS)
                spn.setSingleStep(PREC_STEP)
                spn.setSpecialValueText("0")
                spn.setValue(float(cur_val))
                _safe_set_cell_widget(self.tbl, row, 1, spn)

    def _ensure_combo_cell(self, row: int):
        """
        0. sütunda daima taze bir QComboBox bulunsun.
        Seçili malzemeyi korumaya çalışır, tekrarları ve ürünün kendisini gizler.
        """
        prev = self.tbl.cellWidget(row, 0)
        current_mid = None
        if isinstance(prev, QComboBox) and prev.currentIndex() >= 0:
            try:
                current_mid = int(prev.currentData())
            except Exception:
                current_mid = None

        cmb = QComboBox(self.tbl)
        already = self._selected_material_ids()
        for rec in self._materials_cache:
            mid = int(rec["id"])
            # Aynı malzemeyi iki ayrı satırda göstermeyelim (mevcut seçim hariç)
            if mid in already and mid != current_mid:
                continue
            cmb.addItem(rec["urun_adi"], rec["id"])

        if current_mid is not None:
            idx = cmb.findData(current_mid)
            if idx >= 0:
                cmb.setCurrentIndex(idx)

        _safe_set_cell_widget(self.tbl, row, 0, cmb)
        # Çift bağlanmayı engelle
        try:
            cmb.currentIndexChanged.disconnect()
        except Exception:
            pass
        cmb.currentIndexChanged.connect(lambda _=None, rr=row: self._on_material_changed(rr))
        return cmb

    def _reconfigure_all_rows(self):
        """Tüm satırları: 0.sütun combobox + 1.sütun doğru editör olacak şekilde toparla."""
        # Sütun sayısını sabitle (sızmaları önler)
        try:
            self.tbl.setColumnCount(2)
        except Exception:
            pass

        # 0. sütunu garanti et + editörü düzelt
        for r in range(self.tbl.rowCount()):
            cmb = self._ensure_combo_cell(r)
            # Combobox içeriklerini (seçimi koruyarak) tazele
            if isinstance(cmb, QComboBox):
                current_mid = int(cmb.currentData()) if cmb.currentIndex() >= 0 else None
                cmb.blockSignals(True)
                cmb.clear()
                already = self._selected_material_ids()
                for rec in self._materials_cache:
                    mid = int(rec["id"])
                    if mid in already and mid != current_mid:
                        continue
                    cmb.addItem(rec["urun_adi"], rec["id"])
                if current_mid is not None:
                    idx = cmb.findData(current_mid)
                    if idx >= 0:
                        cmb.setCurrentIndex(idx)
                cmb.blockSignals(False)

            # Miktar editörü
            self._ensure_editor_for_row(r)

    def _on_material_changed(self, row: int):
        self._ensure_editor_for_row(row)

    # ------------ Tablo işlemleri ------------
    def _add_row(self):
        if not self._materials_cache:
            try:
                self._materials_cache = list_materials_hammadde_only()
            except Exception:
                self._materials_cache = []
        if not self._materials_cache:
            QMessageBox.warning(self, "Uyarı", "Listeye eklemek için tanımlı malzeme bulunamadı.")
            return

        r = self.tbl.rowCount()
        self.tbl.insertRow(r)

        # 0: combobox
        cmb = QComboBox(self.tbl)
        for rec in self._materials_cache:
            cmb.addItem(rec["urun_adi"], rec["id"])
        _safe_set_cell_widget(self.tbl, r, 0, cmb)
        try:
            cmb.currentIndexChanged.disconnect()
        except Exception:
            pass
        cmb.currentIndexChanged.connect(lambda _=None, rr=r: self._on_material_changed(rr))

        # 1: varsayılan ondalık (seçime göre adet’e döner)
        spn = TrimSpinBox(self.tbl)
        spn.setMinimum(0.0)
        spn.setMaximum(PREC_MAX)
        spn.setDecimals(PREC_DECIMALS)
        spn.setSingleStep(PREC_STEP)
        spn.setSpecialValueText("0")
        _safe_set_cell_widget(self.tbl, r, 1, spn)

        # Genel toparlama
        self._reconfigure_all_rows()

    def _remove_current(self):
        r = self.tbl.currentRow()
        if r >= 0:
            # Hücre widget'larını orphan bırakma
            try:
                for c in range(self.tbl.columnCount()):
                    w = self.tbl.takeCellWidget(r, c)
                    if w is not None:
                        w.deleteLater()
            except Exception:
                pass
            self.tbl.removeRow(r)
            self._reconfigure_all_rows()

    def _clear_table(self):
        try:
            rows = self.tbl.rowCount()
            cols = self.tbl.columnCount()
            for r in range(rows):
                for c in range(cols):
                    w = self.tbl.takeCellWidget(r, c)
                    if w is not None:
                        w.deleteLater()
        except Exception:
            pass
        self.tbl.setRowCount(0)

    # ------------ Kaydet / Yükle / Sil ------------
    def _collect_items(self):
        items = []; seen = set()
        for r in range(self.tbl.rowCount()):
            cmb = self.tbl.cellWidget(r, 0); ed = self.tbl.cellWidget(r, 1)
            if not cmb or not ed or cmb.currentIndex() < 0:
                QMessageBox.warning(self, "Uyarı", f"Satır {r+1} için malzeme seçin.")
                return None
            mid = int(cmb.currentData())
            qty = float(ed.value())

            # Adet küsürat kontrolü
            if is_adet_unit(material_unit_from_cache(mid, self._materials_cache)) and qty != int(qty):
                QMessageBox.warning(self, "Uyarı", "Bu malzeme 'adet' türünde; küsüratlı miktar giremezsin.")
                return None

            if qty <= 0:
                QMessageBox.warning(self, "Uyarı", "Bir miktar belirtmedin.")
                return None

            if mid in seen:
                QMessageBox.warning(self, "Uyarı", f"Aynı malzeme birden fazla eklenemez. (Satır {r+1})")
                return None

            seen.add(mid)
            items.append((mid, int(qty) if int(qty) == qty else qty))
        return items

    def _load_recipe(self):
        # Temizle
        self._clear_table()
        self.txt_ad.clear(); self.txt_not.clear()

        if self.cmb_urun.currentIndex() < 0:
            return

        product_id = int(self.cmb_urun.currentData())
        recipe_id = get_recipe_id_by_product_id(product_id)
        if not recipe_id:
            # Ürün seçildi ama reçete yok → tablo boş, yine de yapılandır
            self._reconfigure_all_rows()
            return

        # Kalemleri doldur
        rows = fetch_recipe_items(recipe_id)
        for r in rows:
            self._add_row()  # varsayılan satır oluştur
            last = self.tbl.rowCount() - 1

            # 0.sütun combobox seçim
            cmb = self.tbl.cellWidget(last, 0)
            idx = cmb.findData(r["material_id"])
            if idx >= 0:
                cmb.setCurrentIndex(idx)

            # 1.sütun miktar
            ed = self.tbl.cellWidget(last, 1)
            try:
                ed.setValue(float(r["qty"]))
            except Exception:
                pass

            # Seçime göre editörü doğru tipe çevir
            self._ensure_editor_for_row(last)

        # Ad/Not
        with closing(get_conn()) as conn:
            rw = conn.execute("SELECT name, notes FROM recipes WHERE id=?", (recipe_id,)).fetchone()
            if rw:
                self.txt_ad.setText(rw["name"] or "")
                self.txt_not.setText(rw["notes"] or "")

        # Genel toparlama
        self._reconfigure_all_rows()

    def _save(self):
        if self.cmb_urun.currentIndex() < 0:
            QMessageBox.warning(self, "Uyarı", "Ürün seçin."); return

        product_id = int(self.cmb_urun.currentData())
        name  = self.txt_ad.text().strip() or None
        notes = self.txt_not.text().strip() or None
        items = self._collect_items()
        if not items:
            return

        conn = None
        try:
            conn = get_conn()
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.cursor()

            cur.execute("SELECT id FROM recipes WHERE product_id=?", (product_id,))
            r = cur.fetchone()
            recipe_id = r[0] if r else None

            if recipe_id is None:
                cur.execute("INSERT INTO recipes(product_id, name, notes) VALUES (?, ?, ?)",
                            (product_id, name, notes))
                recipe_id = cur.execute("SELECT last_insert_rowid()").fetchone()[0]
            else:
                cur.execute("UPDATE recipes SET name=?, notes=? WHERE id=?",
                            (name, notes, recipe_id))
                cur.execute("DELETE FROM recipe_items WHERE recipe_id=?", (recipe_id,))

            for mid, qty in items:
                cur.execute(
                    "INSERT INTO recipe_items(recipe_id, material_id, qty) VALUES (?, ?, ?)",
                    (recipe_id, mid, qty)
                )

            conn.commit()
            QMessageBox.information(self, "Başarılı", "Reçete güncellendi.")
            self.refresh()
        except Exception as e:
            try:
                if conn:
                    conn.rollback()
            except Exception:
                pass
            QMessageBox.critical(self, "Hata", str(e))
        finally:
            try:
                if conn:
                    conn.close()
            except Exception:
                pass

    def _delete_recipe(self):
        if self.cmb_urun.currentIndex() < 0:
            QMessageBox.warning(self, "Uyarı", "Önce bir ürün seçin."); return

        product_id = int(self.cmb_urun.currentData())
        product_name = self.cmb_urun.currentText()
        recipe_id = get_recipe_id_by_product_id(product_id)
        if not recipe_id:
            QMessageBox.information(self, "Bilgi", "Seçili ürün için kayıtlı bir reçete yok."); return

        if QMessageBox.question(
            self,
            "Reçeteyi Sil",
            f"'{product_name}' ürünü için reçeteyi tamamen silmek istediğine emin misin?\n\nBu işlem geri alınamaz.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return

        conn = None
        try:
            conn = get_conn()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM recipes WHERE id=?", (recipe_id,))
            conn.commit()
            QMessageBox.information(self, "Silindi", "Reçete başarıyla silindi.")
            self.refresh()
        except Exception as e:
            try:
                if conn:
                    conn.rollback()
            except Exception:
                pass
            QMessageBox.critical(self, "Hata", str(e))
        finally:
            try:
                if conn:
                    conn.close()
            except Exception:
                pass

    # ------------ Genel ------------
    def refresh(self):
        # Ürün listesi
        self.cmb_urun.blockSignals(True)
        self.cmb_urun.clear()
        for row in list_products_with_recipe_only_bitmis():
            self.cmb_urun.addItem(row["urun_adi"], row["id"])
        self.cmb_urun.blockSignals(False)

        # Malzeme cache
        try:
            self._materials_cache = list_materials_hammadde_only()
        except Exception:
            self._materials_cache = []

        # Mevcut reçeteyi yükle ve toparla
        self._load_recipe()
        self._reconfigure_all_rows()
