# rename_dialog_symbol.py
import os, re, sys
from pathlib import Path

ROOT = Path(__file__).parent

# Aranacak-değişecek semboller
OLD = r"\bStokGirisCikisDialog\b"
NEW = "StokHareketDialog"

# Dahil edilecek uzantılar / Hariç tutulan klasörler
INCLUDE_EXT = {".py"}
EXCLUDE_DIRS = {
    "__pycache__", ".venv", "venv", ".git", "logs", "yedekler",
    ".idea", ".vscode", "exports", "build", "dist"
}

def should_skip_dir(p: Path) -> bool:
    parts = set(p.parts)
    return any(name in parts for name in EXCLUDE_DIRS)

def replace_in_file(path: Path, dry_run: bool = True):
    text = path.read_text(encoding="utf-8", errors="ignore")
    matches = list(re.finditer(OLD, text))
    if not matches:
        return 0

    if dry_run:
        print(f"[DRY] {path}  ->  {len(matches)} değişim")
        return len(matches)

    # Yedek al
    bak = path.with_suffix(path.suffix + ".bak")
    try:
        bak.write_text(text, encoding="utf-8")
    except Exception as e:
        print(f"[UYARI] Yedek yazılamadı: {bak} ({e})")

    new_text = re.sub(OLD, NEW, text)
    path.write_text(new_text, encoding="utf-8")
    print(f"[OK]  {path}  ->  {len(matches)} değişim")
    return len(matches)

def main():
    dry_run = True
    if len(sys.argv) > 1 and sys.argv[1] in ("--apply", "-a"):
        dry_run = False

    total_files = 0
    total_changes = 0

    for base, dirs, files in os.walk(ROOT):
        base_path = Path(base)
        if should_skip_dir(base_path):
            # alt klasör taramasını da kesmek için dirs'i temizle
            dirs[:] = []
            continue

        for fname in files:
            p = base_path / fname
            if p.suffix.lower() in INCLUDE_EXT:
                total_files += 1
                total_changes += replace_in_file(p, dry_run=dry_run)

    mode = "DRY-RUN" if dry_run else "APPLY"
    print("\n--- ÖZET ---")
    print(f"Mod   : {mode}")
    print(f"Dosya : {total_files}")
    print(f"Değişim sayısı : {total_changes}")
    if dry_run:
        print("Uygulamak için:  python rename_dialog_symbol.py --apply")

if __name__ == "__main__":
    main()
