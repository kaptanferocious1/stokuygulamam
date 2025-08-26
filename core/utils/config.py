# main_config.py
import os

# === Proje Kök Dizini ===
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# === Veritabanı Ayarları ===
DB_NAME = "stok.db"
DB_PATH = os.path.join(BASE_DIR, DB_NAME)

# === Log Ayarları ===
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

# TimedRotatingFileHandler kendi tarih suffix'ini ekleyecek
LOG_FILE = os.path.join(LOG_DIR, "app.log")

# === Yedekleme Ayarları ===
BACKUP_DIR = os.path.join(BASE_DIR, "yedekler")
os.makedirs(BACKUP_DIR, exist_ok=True)

# === Uygulama Ayarları ===
APP_NAME = "Stok Takip Uygulaması"
WINDOW_WIDTH = 1150
WINDOW_HEIGHT = 600

# === Kullanım Notu ===
# Diğer dosyalar bu sabitleri buradan import etmelidir.
# Örn: from core.utils.config import DB_PATH, LOG_DIR, BACKUP_DIR
