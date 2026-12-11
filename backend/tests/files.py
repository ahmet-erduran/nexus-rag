"""Builds sample files in memory, so no binary fixtures are stored in the repository."""

import io

import docx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def make_pdf(pages: list[str], title: str = "Sample") -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle(title)
    for page in pages:
        text = pdf.beginText(50, 780)
        for line in page.split("\n"):
            text.textLine(line)
        pdf.drawText(text)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx() -> bytes:
    document = docx.Document()
    document.core_properties.title = "Travel Handbook"
    document.add_heading("Travel Handbook", level=0)
    document.add_heading("Flights", level=1)
    document.add_paragraph("Book economy class for flights under six hours.")
    table = document.add_table(rows=2, cols=2)
    for row, cells in enumerate([["City", "Limit"], ["Oslo", "180 EUR"]]):
        for column, value in enumerate(cells):
            table.cell(row, column).text = value
    document.add_heading("Hotels", level=1)
    document.add_paragraph("Hotels must be approved by a manager.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
