import sqlite3
from PyQt5.QtWidgets import QMessageBox
from core.utils.config import DB_PATH
from core.utils.logger import log_exception
from .single import geri_al_hareket
from .helpers import HAREKET_TABLO

def geri_al_grup(parent, baglantili_islem_id: str):
    if not baglantili_islem_id:
        QMessageBox.warning(parent, "Uyarı", "Geçersiz işlem grubu.")
        return

    ret = QMessageBox.question(
        parent, "Geri Al",
        f"Bu işlem grubunu geri almak istediğinize emin misiniz?\n"
        f"(İlgili tüm giriş/çıkışlar tersine çevrilecek)\nGrup ID: {baglantili_islem_id}",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No
    )
    if ret != QMessageBox.Yes:
        return

    try:
        with sqlite3.connect(DB_PATH, timeout=8) as conn:
            cur = conn.cursor()
            cur.execute(f"""
                SELECT id FROM {HAREKET_TABLO}
                WHERE baglantili_islem_id = ?
                ORDER BY id ASC
            """, (baglantili_islem_id,))
            ids = [r[0] for r in cur.fetchall()]

        ok_count, fail_count = 0, 0
        for hid in ids:
            ok, _msg = geri_al_hareket(hid)
            if ok: ok_count += 1
            else:  fail_count += 1

        QMessageBox.information(
            parent, "Tamam",
            f"Grup geri alma tamamlandı.\nBaşarılı: {ok_count} • Başarısız: {fail_count}"
        )
    except Exception:
        log_exception(f"Geri Al (grup) hatası | grup={baglantili_islem_id}")
        QMessageBox.critical(parent, "Hata", "Grup geri alma işlemi başarısız.")
