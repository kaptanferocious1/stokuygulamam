import os

ROOT = os.path.dirname(__file__)
targets = [
    "core/services/hareket_service.py",
    "core/services/hareket_undo_service.py",
    "ui/dialogs/stok_giris_cikis_dialog.py",
    "ui/dialogs/stok_hareketleri_goruntule.py",
    "ui/dialogs/urun_ekle_dialog.py",
    "ui/dialogs/urun_guncelle_dialog.py",
    "ui/dialogs/uretim_baslat_dialog.py",
]

for rel in targets:
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        print(f"skip (not found): {rel}")
        continue

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    new = content.replace("from logger import", "from core.utils.logger import")

    if new != content:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print(f"fixed: {rel}")
    else:
        print(f"no change: {rel}")
