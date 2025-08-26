import logging
import os
from datetime import datetime
from core.utils.config import LOG_DIR  # <-- buraya çekiyoruz

# LOG klasörü yoksa oluştur
os.makedirs(LOG_DIR, exist_ok=True)

# Günlük dosya adı (tarihli)
today = datetime.now().strftime("%Y-%m-%d")
LOG_FILE = os.path.join(LOG_DIR, f"app.{today}.log")

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

def log_info(msg: str):
    logging.info(msg)
    print(f"[INFO] {msg}")

def log_error(msg: str):
    logging.error(msg)
    print(f"[ERROR] {msg}")

def log_exception(msg: str):
    logging.exception(msg)
    print(f"[EXCEPTION] {msg}")
