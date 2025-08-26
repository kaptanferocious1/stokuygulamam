# Sabitler ve tipik seçenekler

# Kullanıcı dostu filtre seçenekleri (etiket → dahili kod)
FILTER_OPTIONS = [
    ("Hepsi",               None),
    ("Giriş (Manuel)",      "in"),
    ("Çıkış (Manuel)",      "out"),
    ("Üretim Girişi",       "prod_in"),
    ("Üretimde Tüketim",    "prod_out"),
    ("Düzeltme (+)",        "adj+"),
    ("Düzeltme (–)",        "adj-"),
    ("Ürün Güncellemesi",   "update"),
]

# Ürün güncellemesi kaydı olarak yorumlanacak kodlar
UPDATE_CODES = {"update", "urun_guncelle", "product_update"}
