# yedekleme.py
import os
import shutil
from datetime import datetime
from PyQt5.QtWidgets import QMessageBox
from core.utils.config import DB_PATH
from core.utils.logger import log_info, log_error

def yedek_al():
    try:
        os.makedirs("yedekler", exist_ok=True)
        tarih_saat = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        dosya_adi = f"stok_backup_{tarih_saat}.db"
        hedef_yol = os.path.join("yedekler", dosya_adi)

        shutil.copy(DB_PATH, hedef_yol)

        log_info(f"Veritabanı yedeği alındı: {hedef_yol}")
        QMessageBox.information(None, "Yedekleme Başarılı", f"Yedek oluşturuldu:\n{hedef_yol}")

    except Exception as e:
        log_error(f"Yedekleme hatası: {e}")
        QMessageBox.critical(None, "Yedekleme Hatası", f"Yedekleme sırasında bir hata oluştu:\n{e}")
