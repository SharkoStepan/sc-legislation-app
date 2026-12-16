from io import BytesIO

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor


def _set_font(style, size, *, bold=False):
    style.font.name = "Times New Roman"
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.italic = False
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style.element.rPr.rFonts
    for attribute in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{attribute}"), None)
    fonts.set(qn("w:eastAsia"), "Times New Roman")
    fonts.set(qn("w:cs"), "Times New Roman")
    for spacing in style.element.xpath("./w:rPr/w:spacing"):
        spacing.getparent().remove(spacing)


def _configure_page(document):
    section = document.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = Mm(25)
    section.right_margin = Mm(15)
    section.top_margin = section.bottom_margin = Mm(20)

    styles = document.styles
    normal = styles["Normal"]
    _set_font(normal, 14)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    normal.paragraph_format.first_line_indent = Mm(12.5)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.15

    for name in ("Title", "Subtitle"):
        style = styles[name]
        _set_font(style, 18 if name == "Title" else 14, bold=(name == "Title"))
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        style.paragraph_format.first_line_indent = Mm(0)
        style.paragraph_format.space_before = Pt(0)
        style.paragraph_format.space_after = Pt(10)
        style.paragraph_format.line_spacing = 1.10
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.keep_together = True
        for border in style.element.xpath("./w:pPr/w:pBdr"):
            border.getparent().remove(border)

    addressee = styles.add_style("Addressee", WD_STYLE_TYPE.PARAGRAPH)
    addressee.base_style = normal
    addressee.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    addressee.paragraph_format.left_indent = Mm(74)
    addressee.paragraph_format.first_line_indent = Mm(0)
    addressee.paragraph_format.space_after = Pt(18)
    addressee.paragraph_format.keep_together = True
    addressee.paragraph_format.keep_with_next = True

    signature = styles.add_style("Signature Block", WD_STYLE_TYPE.PARAGRAPH)
    signature.base_style = normal
    signature.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    signature.paragraph_format.first_line_indent = Mm(0)
    signature.paragraph_format.space_before = Mm(16)
    signature.paragraph_format.keep_together = True


def _claim_from_old_kb(blocks):
    seller, separator, consumer = blocks[0].removesuffix(". ПРЕТЕНЗИЯ").partition(". От потребителя: ")
    if not separator:
        return blocks
    # Older builds joined the letterhead and heading and did not output a signature block.
    consumer = consumer.removesuffix(".")
    consumer_name = consumer.partition(", ")[0]
    seller = seller.replace(", ", "\n", 1)
    consumer = consumer.replace(", ", "\n", 1)
    header = f"{seller}\nОт потребителя: {consumer}"
    signature = f"Дата: ____________________\nПодпись: ____________________ / {consumer_name} /"
    return [header, "ПРЕТЕНЗИЯ\nо недостатках товара", *blocks[1:], signature]


def build_docx(
    text: str, *, has_addressee: bool = True, section_headings: tuple[str, ...] = ()
) -> BytesIO:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = [block.strip() for block in text.split("\n\n") if block.strip()]
    if has_addressee and blocks and blocks[0].endswith(". ПРЕТЕНЗИЯ"):
        blocks = _claim_from_old_kb(blocks)

    document = Document()
    _configure_page(document)
    if section_headings:
        style = document.styles["Heading 2"]
        _set_font(style, 14, bold=True)
        style.paragraph_format.first_line_indent = Mm(0)
        style.paragraph_format.space_before = Pt(11)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.keep_with_next = True
    if has_addressee:
        document.add_paragraph(blocks.pop(0), style="Addressee")

    heading, _, subtitle = blocks.pop(0).partition("\n")
    document.core_properties.title = heading
    title = document.add_paragraph(heading, style="Title")
    if subtitle:
        title.paragraph_format.space_after = Pt(3)
        document.add_paragraph(subtitle, style="Subtitle")

    for index, block in enumerate(blocks):
        style = "Normal"
        if block in section_headings:
            style = "Heading 2"
        elif (index == len(blocks) - 1 and block.startswith(("Дата:", "Подпись"))) or (
            section_headings and block.startswith("Подпись наймодателя:")
        ):
            style = "Signature Block"
        paragraph = document.add_paragraph(block, style=style)
        if not has_addressee and index == 0:
            paragraph.paragraph_format.first_line_indent = Mm(0)
        if section_headings and index == len(blocks) - 1:
            paragraph.paragraph_format.first_line_indent = Mm(0)
            paragraph.paragraph_format.keep_together = True

    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer
