from contextlib import closing
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QHeaderView, QPushButton
from .recete_core import get_conn, fmt_qty

class ReceteListesiTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Ürün / Malzeme", "Miktar"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        lay.addWidget(self.tree)

        btn = QPushButton("Yenile")
        btn.clicked.connect(self.refresh)
        lay.addWidget(btn)

        self.refresh()

    def refresh(self):
        self.tree.clear()
        with closing(get_conn()) as conn, closing(conn.cursor()) as cur:
            # ürün adı kolonu için dinamik isim tespiti
            cur.execute("PRAGMA table_info(urunler)")
            cols = [r[1] for r in cur.fetchall()]
            name_col = "urun_adi" if "urun_adi" in cols else ( "ad" if "ad" in cols else cols[1] )
            sql = f"""
                SELECT p.{name_col} AS product_name, m.{name_col} AS material_name, ri.qty
                FROM recipes r
                JOIN urunler p ON p.id = r.product_id
                LEFT JOIN recipe_items ri ON ri.recipe_id = r.id
                LEFT JOIN urunler m ON m.id = ri.material_id
                ORDER BY p.{name_col} COLLATE NOCASE, m.{name_col} COLLATE NOCASE
            """
            cur.execute(sql); data = cur.fetchall()

        current_product = None; product_item = None
        for row in data:
            product = row["product_name"]; mat = row["material_name"]; qty = row["qty"]
            if product != current_product:
                product_item = QTreeWidgetItem([product, ""])
                self.tree.addTopLevelItem(product_item)
                current_product = product
            if mat:
                product_item.addChild(QTreeWidgetItem([mat, fmt_qty(qty)]))
        self.tree.expandAll()
