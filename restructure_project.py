# restructure_project.py (fixed)
# Kullanım:
#   python restructure_project.py            # PLAN (dry-run)
#   python restructure_project.py --apply    # Taşı + temizle
#   python restructure_project.py --apply --keep-shims

import os
import sys
import shutil
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent

# --- Hedef klasör yapısı ---
DIRS = [
    "assets/qss",
    "assets/icons",
    "assets/images",
    "ui/pages",
    "ui/dialogs",
    "ui/widgets",
    "core/db/repositories",
    "core/services",
    "core/models",
    "core/utils",
    "tests",
    "docs",  # ✅ rapor/özetler için
]

# --- Taşıma planı ---
MOVE_MAP = {
    # Assets
    "app.qss":                 "assets/qss/app.qss",
    "logo.png":                "assets/images/logo.png",

    # Başlatıcı / ana pencere
    "main.py":                 "app.py",
    "main_window.py":          "ui/pages/main_window.py",

    # UI
    "yeniurunekle.py":         "ui/dialogs/urun_ekle_dialog.py",
    "urunguncelle.py":         "ui/dialogs/urun_guncelle_dialog.py",
    "urunsil.py":              "ui/dialogs/urun_sil_dialog.py",
    "stok_giris_cikis_dialog.py": "ui/dialogs/stok_giris_cikis_dialog.py",
    "stok_hareketleri_goruntule.py": "ui/dialogs/stok_hareketleri_goruntule.py",
    "kullanici_girisi.py":     "ui/dialogs/kullanici_girisi.py",
    "uretimbaslat.py":         "ui/dialogs/uretim_baslat_dialog.py",
    "disari_aktar.py":         "ui/dialogs/disari_aktar.py",
    "gelismis_filtre.py":      "ui/widgets/gelismis_filtre.py",
    "header_filters.py":       "ui/widgets/header_filters.py",
    "ui_helpers.py":           "ui/widgets/ui_helpers.py",

    # Reçeteler paketi komple UI altına
    "receteler":               "ui/dialogs/receteler",

    # Core / DB / servisler
    "database.py":             "core/db/connection.py",
    "veritabani.py":           "core/db/legacy_veritabani.py",
    "initialize_db.py":        "core/db/migrations.py",
    "verify_db.py":            "core/db/verify_db.py",
    "stokhareket.py":          "core/db/repositories/stokhareket_repo.py",
    "hareket_kayit.py":        "core/services/hareket_service.py",
    "stok_hareket_geri_al.py": "core/services/hareket_undo_service.py",

    # Export
    "export_manager.py":       "core/services/export_manager.py",
    "export_utils.py":         "core/services/export_utils.py",

    # Yedekleme
    "yedekleme.py":            "core/services/backup_service.py",

    # Utils
    "theme.py":                "core/utils/theme.py",
    "logger.py":               "core/utils/logger.py",
    "main_config.py":          "core/utils/config.py",

    # Çeşitli
    "schema.sql":              "core/db/schema.sql",
    "stok_logla.py":           "core/services/stok_logla.py",

    # ✅ Artık docs klasörüne taşı
    "PROJECT_TREE.txt":        "docs/PROJECT_TREE.txt",
    "PROJECT_SUMMARY.json":    "docs/PROJECT_SUMMARY.json",
}

# Opsiyonel shim’ler
SHIM_MODULES = {
    "logger.py":               "core/utils/logger.py",
    "theme.py":                "core/utils/theme.py",
    "main_config.py":          "core/utils/config.py",
    "export_manager.py":       "core/services/export_manager.py",
    "ui_helpers.py":           "ui/widgets/ui_helpers.py",
    "header_filters.py":       "ui/widgets/header_filters.py",
    "database.py":             "core/db/connection.py",
    "hareket_kayit.py":        "core/services/hareket_service.py",
    "stok_hareket_geri_al.py": "core/services/hareket_undo_service.py",
    "yeniurunekle.py":         "ui/dialogs/urun_ekle_dialog.py",
    "urunguncelle.py":         "ui/dialogs/urun_guncelle_dialog.py",
    "urunsil.py":              "ui/dialogs/urun_sil_dialog.py",
    "stok_giris_cikis_dialog.py": "ui/dialogs/stok_giris_cikis_dialog.py",
    "stok_hareketleri_goruntule.py": "ui/dialogs/stok_hareketleri_goruntule.py",
    "gelismis_filtre.py":      "ui/widgets/gelismis_filtre.py",
}

SHIM_BANNER = """# AUTO-GENERATED SHIM (compat)
# Bu dosya eski import yollarını geçici olarak yönlendirir.
"""

def ensure_dirs(applied: bool):
    if not applied:
        print("Oluşturulacak dizinler:")
        for d in DIRS:
            print("  -", d)
        print()
        return
    for d in DIRS:
        (ROOT / d).mkdir(parents=True, exist_ok=True)

def move_entry(src_rel: str, dst_rel: str, applied: bool):
    src = ROOT / src_rel
    dst = ROOT / dst_rel
    if not src.exists():
        return f"[skip] {src_rel} (yok)"
    # ✅ Kaynak ve hedef aynı tam yola çözülüyorsa skip
    try:
        if src.resolve() == dst.resolve():
            return f"[skip] {src_rel} (hedef aynı)"
    except Exception:
        # resolve başarısız olabilir; güvenli fallback
        if str(src).replace("\\", "/") == str(dst).replace("\\", "/"):
            return f"[skip] {src_rel} (hedef aynı)"
    if not applied:
        return f"[plan]  {src_rel} → {dst_rel}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        if dst.exists() and dst.is_dir():
            for item in src.iterdir():
                shutil.move(str(item), str(dst / item.name))
            shutil.rmtree(src, ignore_errors=True)
        else:
            shutil.move(str(src), str(dst))
    else:
        if dst.exists():
            backup = dst.with_suffix(dst.suffix + f".bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
            shutil.move(str(dst), str(backup))
        shutil.move(str(src), str(dst))
    return f"[moved] {src_rel} → {dst_rel}"

def write_shim(old_path: Path, new_rel: str):
    old_path.write_text(
        SHIM_BANNER + f"from {new_rel.replace('/', '.').rstrip('.py')} import *  # noqa\n",
        encoding="utf-8"
    )

def clean_pycache_and_empty_dirs(root: Path):
    for p in root.rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)
    removed_any = True
    while removed_any:
        removed_any = False
        for d in sorted(root.rglob("*"), key=lambda x: len(str(x)), reverse=True):
            if d.is_dir():
                try:
                    next(d.iterdir())
                except StopIteration:
                    try:
                        d.rmdir()
                        removed_any = True
                    except Exception:
                        pass

def main():
    applied = ("--apply" in sys.argv)
    keep_shims = ("--keep-shims" in sys.argv)

    print(f"Project root : {ROOT.name}/")
    print(f"Mode         : {'APPLY (taşı + sil)' if applied else 'PLAN (dry-run)'}")
    print(f"Keep shims   : {'YES' if keep_shims else 'NO'}\n")

    ensure_dirs(applied)

    results = []
    for src, dst in MOVE_MAP.items():
        results.append(move_entry(src, dst, applied))
    print("Sonuç:")
    for line in results:
        print(" ", line)

    if not applied:
        print("\nShim üretimi (uygulama modunda, istenirse --keep-shims ile):")
        for old, new in SHIM_MODULES.items():
            print(f"  - {old} → import {new}")
        print("\nTemizlik (uygulama modunda): __pycache__ + boş klasörler silinecek.")
        print("\nBitti ✅")
        return

    if keep_shims:
        print("\nShim (compat) yazılıyor:")
        for old, new in SHIM_MODULES.items():
            old_path = ROOT / old
            try:
                write_shim(old_path, new)
                print(f"  [shim] {old} → {new}")
            except Exception as e:
                print(f"  [shim-ERR] {old}: {e}")
        if not (ROOT / "main.py").exists() and (ROOT / "app.py").exists():
            (ROOT / "main.py").write_text(
                SHIM_BANNER + "from app import *  # noqa\n", encoding="utf-8"
            )
            print("  [shim] main.py → app.py")

    print("\nTemizlik yapılıyor (__pycache__ + boş klasörler)...")
    clean_pycache_and_empty_dirs(ROOT)

    print("\nBitti ✅  Artık yeni klasör yapısı aktif.")
    print("Not: import hatası görürsen çıktıyı paylaş, hızlıca düzeltelim.")

if __name__ == "__main__":
    main()
