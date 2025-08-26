from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Dict


@dataclass
class _ExportConfig:
    """Dışa aktarımda kullanılan genel ayarlar.

    - company: Başlıkta gösterilecek şirket bilgileri (ad, adres, telefon vb.)
    - logo_path: PDF çıktısında üst bilgiye eklenecek logo dosyası (PNG/JPG)
    - footer_text: Alt bilgi metni
    - default_filename: Varsayılan dosya adı (uzantısız)
    """
    company: Optional[Dict[str, str]] = field(default=None)
    logo_path: Optional[str] = None
    footer_text: Optional[str] = None
    default_filename: str = "dis_aktarim"

    def company_lines(self) -> list[str]:
        if not self.company:
            return []
        # Anahtar sırası kullanıcıya bırakılır; değerleri birleştir.
        return [str(v) for _, v in self.company.items() if v]
