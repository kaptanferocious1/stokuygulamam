# core/db/verify_db.py
import sqlite3
from core.utils.config import DB_PATH

EXPECTED_TABLES = {
    "urun_turleri",
    "urunler",
    "recipes",
    "recipe_items",
    "stok_hareketleri",
}
EXPECTED_VIEWS = {"vw_recipes_expand", "vw_low_stock"}
EXPECTED_TRIGGERS = {
    "trg_urunler_ts_upd",
    "trg_recipe_items_qty_check_ins",
    "trg_recipe_items_qty_check_upd",
    "trg_recipe_items_adet_int_ins",
    "trg_recipe_items_adet_int_upd",
    "trg_recipe_items_not_self",
    "trg_recipe_items_not_self_upd",
    "trg_stok_ins_sync",
    "trg_stok_del_sync",
    "trg_stok_upd_sync",
}
EXPECTED_INDEXES = {
    "idx_urunler_adi",
    "idx_urunler_tur",
    "idx_stok_har_urun",
    "idx_stok_har_time",
    "idx_stok_har_urun_time",
    "ix_hareketleri_refno",
    "ix_hareketleri_group",
    "ix_hareketleri_revert_of",
}

def main() -> int:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # PRAGMA özet
    jm = cur.execute("PRAGMA journal_mode").fetchone()[0]
    fk = cur.execute("PRAGMA foreign_keys").fetchone()[0]
    syn = cur.execute("PRAGMA synchronous").fetchone()[0]
    uv = cur.execute("PRAGMA user_version").fetchone()[0]
    print(f"PRAGMA: journal_mode={jm}, foreign_keys={fk}, synchronous={syn}, user_version={uv}")

    print("integrity_check:", cur.execute("PRAGMA integrity_check").fetchone()[0])
    fk_issues = cur.execute("PRAGMA foreign_key_check").fetchall()
    print("fk_issues:", fk_issues)

    # Nesneler
    objs = cur.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('table','view','trigger','index')"
    ).fetchall()
    names_by_type = {"table": set(), "view": set(), "trigger": set(), "index": set()}
    for r in objs:
        names_by_type[r["type"]].add(r["name"])

    def missing(want: set, have: set):
        return sorted(list(want - have))

    miss_tbl = missing(EXPECTED_TABLES, names_by_type["table"])
    miss_view = missing(EXPECTED_VIEWS, names_by_type["view"])
    miss_trg = missing(EXPECTED_TRIGGERS, names_by_type["trigger"])
    miss_idx = missing(EXPECTED_INDEXES, names_by_type["index"])

    print("missing_tables:", miss_tbl)
    print("missing_views:", miss_view)
    print("missing_triggers:", miss_trg)
    print("missing_indexes:", miss_idx)

    conn.close()

    bad = any([fk_issues, miss_tbl, miss_view, miss_trg, miss_idx])
    return 1 if bad else 0

if __name__ == "__main__":
    raise SystemExit(main())
