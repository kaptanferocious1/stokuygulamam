from __future__ import annotations

from typing import List, Optional
from .errors import MissingDependencyError, InvalidInputError
from .common_utils import now_str_tr


def _ensure_reportlab():
    try:
        import reportlab  # noqa: F401
    except Exception as exc:
        raise MissingDependencyError(
            "PDF çıktısı için 'reportlab' gereklidir. Kurulum: pip install reportlab"
        ) from exc


def export_to_pdf(*,
                  headers: List[str],
                  rows: List[List[str]],
                  path: str,
                  title: Optional[str] = None,
                  company_lines: Optional[List[str]] = None,
                  logo_path: Optional[str] = None,
                  footer_text: Optional[str] = None) -> str:
    """Verilen başlık ve satırları PDF tablo olarak yazar ve dosya yolunu döndürür."""
    if not headers:
        raise InvalidInputError("PDF'e aktarmak için başlıklar boş olamaz.")
    _ensure_reportlab()

    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)

    styles = getSampleStyleSheet()
    story = []

    # Üst bilgi
    if logo_path:
        try:
            story.append(Image(logo_path, width=100, height=36))
        except Exception:
            # Logo okunamazsa sessiz düş
            pass

    if title:
        story.append(Paragraph(f"<b>{title}</b>", styles["Heading3"]))
    if company_lines:
        for line in company_lines:
            story.append(Paragraph(line, styles["Normal"]))
    if title or company_lines or logo_path:
        story.append(Spacer(1, 8))

    # Tablo
    data = [headers] + rows
    table = Table(data, repeatRows=1)
    table_style = TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ])
    table.setStyle(table_style)
    story.append(table)

    # Alt bilgi
    if footer_text:
        story.append(Spacer(1, 12))
        story.append(Paragraph(footer_text, styles["Normal"]))

    doc.build(story)
    return path
