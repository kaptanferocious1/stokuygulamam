# test_imports.py
import importlib, sys

MODULES = [
    "ui.pages.main_window",
    "core.utils.theme",
    "core.utils.logger",
    "core.utils.config",
    "core.db.migrations",
    "core.db.connection",
    "core.db.verify_db",
    "core.services.export_manager",
    "core.services.backup_service",
    "core.services.hareket_service",
    "core.services.hareket_undo_service",
    "ui.widgets.ui_helpers",
    "ui.widgets.header_filters",
    "ui.dialogs.stok_giris_cikis_dialog",
    "ui.dialogs.stok_hareketleri_goruntule",
    "ui.dialogs.urun_ekle_dialog",
    "ui.dialogs.urun_guncelle_dialog",
    "ui.dialogs.urun_sil_dialog",
    "ui.dialogs.uretim_baslat_dialog",
    "ui.dialogs.disari_aktar",
    "ui.dialogs.receteler.dialog",
    "ui.dialogs.receteler.recete_core",
]

fail = False
for m in MODULES:
    try:
        importlib.import_module(m)
        print(f"[OK] {m}")
    except Exception as e:
        print(f"[FAIL] {m} -> {e}")
        fail = True

sys.exit(1 if fail else 0)
