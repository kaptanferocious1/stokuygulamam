-- schema.sql
-- SQLite final schema (idempotent, hardened)

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

-- (opsiyonel) versiyon işareti
PRAGMA user_version = 20250826;

------------------------------------------------------------
-- 1) Sözlük / Taksonomi
------------------------------------------------------------
CREATE TABLE IF NOT EXISTS urun_turleri (
    id          INTEGER PRIMARY KEY,
    ad          TEXT NOT NULL UNIQUE
);

------------------------------------------------------------
-- 2) Ürünler
------------------------------------------------------------
CREATE TABLE IF NOT EXISTS urunler (
    id                 INTEGER PRIMARY KEY,
    urun_adi           TEXT NOT NULL,
    urun_tipi          TEXT,                          -- serbest metin (UI görüyor)
    urun_turu_id       INTEGER,                       -- sözlük tablosu (opsiyonel)
    barkod             TEXT UNIQUE,
    miktar             REAL NOT NULL DEFAULT 0,       -- cache: stok miktarı (tetikleyiciler senkronlar)
    miktar_turu        TEXT NOT NULL,                 -- 'adet','kg','lt',... (CHECK ile)
    minimum_seviye     REAL NOT NULL DEFAULT 0,
    kime_ait           TEXT,
    eklenme_tarihi     TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    guncellenme_tarihi TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    FOREIGN KEY(urun_turu_id) REFERENCES urun_turleri(id) ON DELETE SET NULL,
    CHECK (miktar >= 0),
    CHECK (minimum_seviye >= 0),
    CHECK (
      LOWER(miktar_turu) IN (
        'adet','ad','ad.','sayim','sayım',
        'kg','g','mg','lt','ml','cm3','m3',
        'paket','kutu','şişe','metre'
      )
    )
);
CREATE INDEX IF NOT EXISTS idx_urunler_adi ON urunler(urun_adi COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_urunler_tur ON urunler(urun_turu_id);

-- Gerçek değişiklikte timestamp güncelle
DROP TRIGGER IF EXISTS trg_urunler_ts_upd;
CREATE TRIGGER trg_urunler_ts_upd
AFTER UPDATE ON urunler
FOR EACH ROW
WHEN NEW.urun_adi       IS NOT OLD.urun_adi
  OR NEW.urun_tipi      IS NOT OLD.urun_tipi
  OR NEW.urun_turu_id   IS NOT OLD.urun_turu_id
  OR NEW.barkod         IS NOT OLD.barkod
  OR NEW.miktar         IS NOT OLD.miktar
  OR NEW.miktar_turu    IS NOT OLD.miktar_turu
  OR NEW.minimum_seviye IS NOT OLD.minimum_seviye
  OR NEW.kime_ait       IS NOT OLD.kime_ait
BEGIN
    UPDATE urunler
    SET guncellenme_tarihi = datetime('now','localtime')
    WHERE id = NEW.id;
END;

------------------------------------------------------------
-- 3) Reçeteler
------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recipes (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL UNIQUE,  -- her bitmiş ürün için tek reçete
    name        TEXT,
    notes       TEXT,
    FOREIGN KEY(product_id) REFERENCES urunler(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recipe_items (
    id           INTEGER PRIMARY KEY,
    recipe_id    INTEGER NOT NULL,
    material_id  INTEGER NOT NULL,
    qty          REAL    NOT NULL,   -- >0 ve 'adet' ise tam sayı
    FOREIGN KEY(recipe_id)   REFERENCES recipes(id)   ON DELETE CASCADE,
    FOREIGN KEY(material_id) REFERENCES urunler(id)  ON DELETE RESTRICT
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_recipe_item        ON recipe_items(recipe_id, material_id);
CREATE INDEX        IF NOT EXISTS idx_recipe_items_rec  ON recipe_items(recipe_id);
CREATE INDEX        IF NOT EXISTS idx_recipe_items_mat  ON recipe_items(material_id);

-- qty > 0 şartı
DROP TRIGGER IF EXISTS trg_recipe_items_qty_check_ins;
CREATE TRIGGER trg_recipe_items_qty_check_ins
BEFORE INSERT ON recipe_items
FOR EACH ROW
BEGIN
    SELECT CASE WHEN NEW.qty <= 0 THEN RAISE(ABORT, 'qty must be > 0') END;
END;
DROP TRIGGER IF EXISTS trg_recipe_items_qty_check_upd;
CREATE TRIGGER trg_recipe_items_qty_check_upd
BEFORE UPDATE ON recipe_items
FOR EACH ROW
BEGIN
    SELECT CASE WHEN NEW.qty <= 0 THEN RAISE(ABORT, 'qty must be > 0') END;
END;

-- 'adet' birimli malzeme için qty tam sayı zorunluluğu
DROP TRIGGER IF EXISTS trg_recipe_items_adet_int_ins;
CREATE TRIGGER trg_recipe_items_adet_int_ins
BEFORE INSERT ON recipe_items
FOR EACH ROW
BEGIN
    SELECT CASE
      WHEN LOWER((SELECT miktar_turu FROM urunler WHERE id = NEW.material_id))
           IN ('adet','ad','ad.','sayim','sayım')
       AND NEW.qty != CAST(NEW.qty AS INTEGER)
      THEN RAISE(ABORT, 'qty must be integer for adet unit')
    END;
END;
DROP TRIGGER IF EXISTS trg_recipe_items_adet_int_upd;
CREATE TRIGGER trg_recipe_items_adet_int_upd
BEFORE UPDATE ON recipe_items
FOR EACH ROW
BEGIN
    SELECT CASE
      WHEN LOWER((SELECT miktar_turu FROM urunler WHERE id = NEW.material_id))
           IN ('adet','ad','ad.','sayim','sayım')
       AND NEW.qty != CAST(NEW.qty AS INTEGER)
      THEN RAISE(ABORT, 'qty must be integer for adet unit')
    END;
END;

-- ürün kendi malzemesi olamaz
DROP TRIGGER IF EXISTS trg_recipe_items_not_self;
CREATE TRIGGER trg_recipe_items_not_self
BEFORE INSERT ON recipe_items
FOR EACH ROW
BEGIN
    SELECT CASE
      WHEN NEW.material_id = (SELECT product_id FROM recipes WHERE id = NEW.recipe_id)
      THEN RAISE(ABORT, 'product cannot be its own material')
    END;
END;
DROP TRIGGER IF EXISTS trg_recipe_items_not_self_upd;
CREATE TRIGGER trg_recipe_items_not_self_upd
BEFORE UPDATE ON recipe_items
FOR EACH ROW
BEGIN
    SELECT CASE
      WHEN NEW.material_id = (SELECT product_id FROM recipes WHERE id = NEW.recipe_id)
      THEN RAISE(ABORT, 'product cannot be its own material')
    END;
END;

------------------------------------------------------------
-- 4) Stok hareketleri (tek doğruluk kaynağı + UNDO alanları)
------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stok_hareketleri (
    id                   INTEGER PRIMARY KEY,
    urun_id              INTEGER NOT NULL,
    hareket_turu         TEXT    NOT NULL,   -- 'in','out','prod_in','prod_out','adj+','adj-'
    miktar               REAL    NOT NULL,   -- >0
    ref_no               TEXT,               -- opsiyonel referans
    baglantili_islem_id  TEXT,               -- grup/işlem ilişkisi
    reverted             INTEGER NOT NULL DEFAULT 0,            -- 0/1
    revert_of_id         INTEGER,                                -- hangi kaydın geri alındığı
    aciklama             TEXT,
    olusturma_zamani     TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    FOREIGN KEY(urun_id)     REFERENCES urunler(id)         ON DELETE CASCADE,
    FOREIGN KEY(revert_of_id) REFERENCES stok_hareketleri(id) ON DELETE SET NULL,
    CHECK (miktar > 0),
    CHECK (reverted IN (0,1)),
    CHECK (LOWER(hareket_turu) IN ('in','out','prod_in','prod_out','adj+','adj-'))
);
CREATE INDEX IF NOT EXISTS idx_stok_har_urun        ON stok_hareketleri(urun_id);
CREATE INDEX IF NOT EXISTS idx_stok_har_time        ON stok_hareketleri(olusturma_zamani);
CREATE INDEX IF NOT EXISTS idx_stok_har_urun_time   ON stok_hareketleri(urun_id, olusturma_zamani);
CREATE INDEX IF NOT EXISTS ix_hareketleri_refno     ON stok_hareketleri(ref_no);
CREATE INDEX IF NOT EXISTS ix_hareketleri_group     ON stok_hareketleri(baglantili_islem_id);
CREATE INDEX IF NOT EXISTS ix_hareketleri_revert_of ON stok_hareketleri(revert_of_id);

-- INSERT → stok senkron + negatif stok engeli
DROP TRIGGER IF EXISTS trg_stok_ins_sync;
CREATE TRIGGER trg_stok_ins_sync
AFTER INSERT ON stok_hareketleri
FOR EACH ROW
BEGIN
    UPDATE urunler
    SET miktar = 
        CASE LOWER(NEW.hareket_turu)
            WHEN 'in'       THEN miktar + NEW.miktar
            WHEN 'prod_in'  THEN miktar + NEW.miktar
            WHEN 'adj+'     THEN miktar + NEW.miktar
            WHEN 'out'      THEN miktar - NEW.miktar
            WHEN 'prod_out' THEN miktar - NEW.miktar
            WHEN 'adj-'     THEN miktar - NEW.miktar
            ELSE miktar
        END
    WHERE id = NEW.urun_id;

    SELECT CASE
      WHEN (SELECT miktar FROM urunler WHERE id = NEW.urun_id) < 0
      THEN RAISE(ABORT, 'stock cannot be negative')
    END;
END;

-- DELETE → etkisini geri al
DROP TRIGGER IF EXISTS trg_stok_del_sync;
CREATE TRIGGER trg_stok_del_sync
AFTER DELETE ON stok_hareketleri
FOR EACH ROW
BEGIN
    UPDATE urunler
    SET miktar = 
        CASE LOWER(OLD.hareket_turu)
            WHEN 'in'       THEN miktar - OLD.miktar
            WHEN 'prod_in'  THEN miktar - OLD.miktar
            WHEN 'adj+'     THEN miktar - OLD.miktar
            WHEN 'out'      THEN miktar + OLD.miktar
            WHEN 'prod_out' THEN miktar + OLD.miktar
            WHEN 'adj-'     THEN miktar + OLD.miktar
            ELSE miktar
        END
    WHERE id = OLD.urun_id;

    SELECT CASE
      WHEN (SELECT miktar FROM urunler WHERE id = OLD.urun_id) < 0
      THEN RAISE(ABORT, 'stock cannot be negative')
    END;
END;

-- UPDATE → eskiyi sil, yeniyi uygula (iki tarafta negatif kontrol)
DROP TRIGGER IF EXISTS trg_stok_upd_sync;
CREATE TRIGGER trg_stok_upd_sync
AFTER UPDATE ON stok_hareketleri
FOR EACH ROW
BEGIN
    UPDATE urunler
    SET miktar = 
        CASE LOWER(OLD.hareket_turu)
            WHEN 'in'       THEN miktar - OLD.miktar
            WHEN 'prod_in'  THEN miktar - OLD.miktar
            WHEN 'adj+'     THEN miktar - OLD.miktar
            WHEN 'out'      THEN miktar + OLD.miktar
            WHEN 'prod_out' THEN miktar + OLD.miktar
            WHEN 'adj-'     THEN miktar + OLD.miktar
            ELSE miktar
        END
    WHERE id = OLD.urun_id;

    SELECT CASE
      WHEN (SELECT miktar FROM urunler WHERE id = OLD.urun_id) < 0
      THEN RAISE(ABORT, 'stock cannot be negative (old)')
    END;

    UPDATE urunler
    SET miktar = 
        CASE LOWER(NEW.hareket_turu)
            WHEN 'in'       THEN miktar + NEW.miktar
            WHEN 'prod_in'  THEN miktar + NEW.miktar
            WHEN 'adj+'     THEN miktar + NEW.miktar
            WHEN 'out'      THEN miktar - NEW.miktar
            WHEN 'prod_out' THEN miktar - NEW.miktar
            WHEN 'adj-'     THEN miktar - NEW.miktar
            ELSE miktar
        END
    WHERE id = NEW.urun_id;

    SELECT CASE
      WHEN (SELECT miktar FROM urunler WHERE id = NEW.urun_id) < 0
      THEN RAISE(ABORT, 'stock cannot be negative (new)')
    END;
END;

------------------------------------------------------------
-- 5) Görünümler
------------------------------------------------------------
CREATE VIEW IF NOT EXISTS vw_recipes_expand AS
SELECT
  r.id           AS recipe_id,
  p.id           AS product_id,
  p.urun_adi     AS product_name,
  ri.material_id AS material_id,
  m.urun_adi     AS material_name,
  ri.qty         AS qty
FROM recipes r
JOIN urunler p ON p.id = r.product_id
JOIN recipe_items ri ON ri.recipe_id = r.id
JOIN urunler m ON m.id = ri.material_id;

CREATE VIEW IF NOT EXISTS vw_low_stock AS
SELECT id, urun_adi, miktar, minimum_seviye, miktar_turu
FROM urunler
WHERE miktar < minimum_seviye;
