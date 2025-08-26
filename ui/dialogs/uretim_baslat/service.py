from __future__ import annotations
import sqlite3
from contextlib import closing
from typing import Callable, Iterable

from core.utils.config import DB_PATH
from core.utils.logger import log_exception
from core.services.hareket_service import stok_hareketi_ekle_tx

from .types import URUN_TABLO, URUN_AD_KOLON, URUN_STOK_KOLON
from .helpers import fmt_qty

class ProductionService:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path

    # ---- DB yardımcıları ----
    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")
        cur.execute("PRAGMA journal_mode = WAL;")
        cur.execute("PRAGMA synchronous = NORMAL;")
        cur.execute("PRAGMA busy_timeout = 5000;")
        cur.close()
        return conn

    def get_product_name(self, cur: sqlite3.Cursor, product_id: int) -> str:
        cur.execute(f"SELECT {URUN_AD_KOLON} FROM {URUN_TABLO} WHERE id=?", (product_id,))
        r = cur.fetchone()
        if not r:
            raise ValueError(f"Ürün bulunamadı (id={product_id}).")
        return str(r[0])

    def get_stock(self, cur: sqlite3.Cursor, product_id: int) -> float:
        cur.execute(f"SELECT {URUN_STOK_KOLON} FROM {URUN_TABLO} WHERE id=?", (product_id,))
        r = cur.fetchone()
        if not r:
            raise ValueError(f"Ürün bulunamadı (id={product_id}).")
        return float(r[0] or 0.0)

    def update_stock_delta(self, cur: sqlite3.Cursor, product_id: int, delta: float) -> None:
        cur.execute(
            f"UPDATE {URUN_TABLO} "
            f"SET {URUN_STOK_KOLON} = COALESCE({URUN_STOK_KOLON},0) + ? "
            f"WHERE id=?",
            (float(delta), int(product_id))
        )
        if cur.rowcount != 1:
            raise RuntimeError(f"Stok güncellenemedi (id={product_id}).")

    def get_required_materials(self, cur: sqlite3.Cursor, product_id: int):
        sql = """
            SELECT m.id AS material_id, m.urun_adi, ri.qty
            FROM recipes r
            JOIN recipe_items ri ON ri.recipe_id = r.id
            JOIN urunler m       ON m.id = ri.material_id
            WHERE r.product_id = ?
            ORDER BY m.urun_adi COLLATE NOCASE
        """
        cur.execute(sql, (product_id,))
        rows = cur.fetchall()
        if not rows:
            raise ValueError("Seçilen ürün için reçete bulunamadı.")
        return rows

    def list_products_with_recipe(self):
        with closing(self._conn()) as conn, closing(conn.cursor()) as cur:
            cur.execute("PRAGMA busy_timeout = 5000;")
            cur.execute("""
                SELECT u.id, u.urun_adi
                FROM urunler u
                WHERE EXISTS (SELECT 1 FROM recipes r WHERE r.product_id = u.id)
                ORDER BY u.urun_adi COLLATE NOCASE
            """)
            return cur.fetchall()

    # ---- Üretim akışı (progress callback + abort flag destekli) ----
    def perform_production(
        self,
        product_id: int,
        amount: float,
        *,
        dry_run: bool = False,
        progress_cb: Callable[[int, str], None] | None = None,
        abort_flag: Callable[[], bool] | None = None,
    ) -> dict:
        """
        İşin çekirdeği. Gerekli sinyalleri/işlemleri dışarıdan verilen callback/flag ile yönetir.
        UI thread'te veya worker thread'te güvenle çağrılabilir.
        """
        def emit(pct: int, msg: str):
            if progress_cb:
                progress_cb(pct, msg)

        conn = None
        try:
            if amount <= 0:
                raise ValueError("Üretim miktarı 0'dan büyük olmalı.")

            with closing(self._conn()) as conn, closing(conn.cursor()) as cur:
                emit(5, "Ürün ve reçete bilgileri okunuyor…")
                bitmis_urun_adi = self.get_product_name(cur, product_id)
                mats = self.get_required_materials(cur, product_id)

                emit(30, "Gerekli miktarlar hesaplanıyor…")
                required = [(int(r["material_id"]), r["urun_adi"], float(r["qty"]) * amount) for r in mats]

                emit(45, "Stok yeterliliği kontrol ediliyor…")
                shortages = []
                for mid, mname, need in required:
                    have = self.get_stock(cur, mid)
                    if have < need:
                        shortages.append((mname, need, have))
                if shortages:
                    lines = [f"- {mname}: gerekli={fmt_qty(need)}, mevcut={fmt_qty(have)}"
                             for (mname, need, have) in shortages]
                    raise ValueError("Yetersiz stok bulunan kalemler:\n" + "\n".join(lines))

                if abort_flag and abort_flag():
                    return {"error": "İşlem iptal edildi."}

                if dry_run:
                    emit(96, "Kuru koşu tamamlandı (veri değişmedi).")
                    return {
                        "produced_id": product_id,
                        "produced_name": bitmis_urun_adi,
                        "amount": amount,
                        "consumed": [(mid, need) for (mid, _n, need) in required],
                        "dry_run": True
                    }

                emit(55, "Üretim işlemi başlatılıyor…")
                conn.execute("BEGIN IMMEDIATE")

                group_id = None
                step = 55
                step_inc = 35 / max(1, len(required))
                consumed_list: list[tuple[int, float]] = []

                # 1) Hammaddeleri düş
                for mid, mname, need in required:
                    if abort_flag and abort_flag():
                        raise RuntimeError("İşlem iptal edildi (geri alınacak).")
                    before = self.get_stock(cur, mid)
                    after  = before - need
                    if after < -1e-9:
                        raise RuntimeError(f"Yetersiz stok: {mname} (mevcut {fmt_qty(before)}, gerek {fmt_qty(need)})")
                    self.update_stock_delta(cur, mid, -need)
                    group_id = stok_hareketi_ekle_tx(
                        cur=cur, urun_id=mid, urun_adi=mname, islem_tipi="Üretim (Tüketim)",
                        degisim_miktari=-need, onceki_miktar=before, sonraki_miktar=after,
                        aciklama=f"Bitmiş ürün: {bitmis_urun_adi}", baglantili_islem_id=group_id
                    )
                    consumed_list.append((mid, need))
                    step += step_inc
                    emit(int(step), f"Hammadde düşüldü: {mname} (-{fmt_qty(need)})")

                # 2) Bitmiş ürünü artır
                before_p = self.get_stock(cur, product_id)
                after_p  = before_p + amount
                self.update_stock_delta(cur, product_id, +amount)
                stok_hareketi_ekle_tx(
                    cur=cur, urun_id=product_id, urun_adi=bitmis_urun_adi, islem_tipi="Üretim (Artış)",
                    degisim_miktari=+amount, onceki_miktar=before_p, sonraki_miktar=after_p,
                    aciklama="Üretim tamamlandı", baglantili_islem_id=group_id
                )
                emit(92, f"Bitmiş ürün artırıldı: {bitmis_urun_adi} (+{fmt_qty(amount)})")

                conn.commit()
                emit(98, "Transaction tamamlandı.")

                return {
                    "produced_id": product_id,
                    "produced_name": bitmis_urun_adi,
                    "amount": amount,
                    "consumed": consumed_list,
                    "dry_run": False,
                    "group_id": group_id,
                }

        except Exception as e:
            try:
                if conn:
                    conn.rollback()
            except Exception:
                pass
            log_exception("Üretim başlatma hatası")
            return {"error": str(e)}
