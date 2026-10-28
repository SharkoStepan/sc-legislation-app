from io import BytesIO

from docx import Document


def build_docx(text: str) -> BytesIO:
    document = Document()
    for block in text.split("\n\n"):
        document.add_paragraph(block.strip())
    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer