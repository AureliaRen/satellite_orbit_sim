#!/usr/bin/env python3
"""Merge source report content into template format."""

import copy
import io
import os
import shutil
import sys
import zipfile
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
from lxml import etree


# ── Paths ──────────────────────────────────────────────────────────
BASE = Path("D:/claude/satellite_orbit_sim")
TEMPLATE_PATH = BASE / "模板.docx"
SOURCE_PATH = BASE / "AI+X项目报告_卫星轨道模拟与碰撞预警系统.docx"
OUTPUT_PATH = BASE / "卫星轨道模拟与碰撞预警系统_实验报告.docx"
SCRIPT_DIR = Path(__file__).parent

# ── Formatting constants ────────────────────────────────────────────
HEADING_FONT = "黑体"
HEADING_SIZE = Pt(14)  # 28 half-pts
BODY_FONT = "宋体"
BODY_SIZE = Pt(12)  # 24 half-pts
BODY_COLOR = RGBColor(0x33, 0x33, 0x33)
SECTION_HEADINGS = [
    "一、创意背景",
    "二、选用的大模型",
    "三、总体设计方案",
    "四、实验步骤",
    "五、程序运行效果",
    "六、实验总结",
    "七、课程学习总结",
    "八、主要参考资料",
    "九、核心代码说明",
]

# ── W namespace ────────────────────────────────────────────────────
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"


def make_run_element(text, font_name=BODY_FONT, font_size=Pt(12),
                     bold=False, color=None, east_asian=None):
    """Create a w:r element with formatting."""
    r = etree.SubElement(etree.Element("dummy"), qn("w:r"))
    rPr = etree.SubElement(r, qn("w:rPr"))

    rFonts = etree.SubElement(rPr, qn("w:rFonts"))
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:cs"), font_name)
    ea = east_asian or font_name
    rFonts.set(qn("w:eastAsia"), ea)

    if bold:
        etree.SubElement(rPr, qn("w:b"))
        etree.SubElement(rPr, qn("w:bCs"))

    sz = etree.SubElement(rPr, qn("w:sz"))
    sz.set(qn("w:val"), str(int(font_size.pt * 2)))
    szCs = etree.SubElement(rPr, qn("w:szCs"))
    szCs.set(qn("w:val"), str(int(font_size.pt * 2)))

    if color:
        c = etree.SubElement(rPr, qn("w:color"))
        c.set(qn("w:val"), str(color))

    t = etree.SubElement(r, qn("w:t"))
    t.set(qn("xml:space"), "preserve")
    t.text = text

    r.remove(rPr)  # lxml.SubElement adds to parent, we need rPr before w:t
    r.insert(0, rPr)
    return r


def make_paragraph_xml(text="", font_name=BODY_FONT, font_size=Pt(12),
                       bold=False, color=None, alignment=None,
                       first_line_indent=True, space_after=Pt(6),
                       line_spacing=1.5, east_asian=None):
    """Create a w:p element with proper formatting."""
    p = etree.Element(qn("w:p"))

    pPr = etree.SubElement(p, qn("w:pPr"))

    # Line spacing
    spacing = etree.SubElement(pPr, qn("w:spacing"))
    spacing.set(qn("w:line"), str(int(line_spacing * 240)))
    spacing.set(qn("w:lineRule"), "auto")
    if space_after:
        spacing.set(qn("w:after"), str(int(space_after.pt * 20)))

    # First line indent (~2 Chinese chars)
    if first_line_indent:
        ind = etree.SubElement(pPr, qn("w:ind"))
        ind.set(qn("w:firstLine"), "480")

    # Alignment
    if alignment is not None:
        jc = etree.SubElement(pPr, qn("w:jc"))
        jc.set(qn("w:val"), alignment)

    if text:
        r = make_run_element(text, font_name=font_name, font_size=font_size,
                            bold=bold, color=color, east_asian=east_asian)
        # Set hint for east-asian fonts
        rPr = r.find(qn("w:rPr"))
        rFonts = rPr.find(qn("w:rFonts"))
        rFonts.set(qn("w:hint"), "eastAsia")
        p.append(r)

    return p


def make_heading_xml(text):
    """Create a section heading paragraph matching template style (黑体 14pt bold)."""
    return make_paragraph_xml(
        text=text,
        font_name=HEADING_FONT,
        font_size=HEADING_SIZE,
        bold=True,
        color=None,
        alignment=None,
        first_line_indent=False,
        space_after=Pt(12),
        line_spacing=1.5,
        east_asian=HEADING_FONT,
    )


def make_subheading_xml(text):
    """Create a sub-heading (bold 宋体 12pt)."""
    return make_paragraph_xml(
        text=text,
        font_name=BODY_FONT,
        font_size=BODY_SIZE,
        bold=True,
        color=BODY_COLOR,
        first_line_indent=False,
        space_after=Pt(6),
        line_spacing=1.5,
    )


def make_body_xml(text, indent=True):
    """Create a body paragraph (宋体 12pt, dark gray, first-line indent)."""
    return make_paragraph_xml(
        text=text,
        font_name=BODY_FONT,
        font_size=BODY_SIZE,
        bold=False,
        color=BODY_COLOR,
        first_line_indent=indent,
        space_after=Pt(6),
        line_spacing=1.5,
    )


def make_empty_xml():
    """Create an empty paragraph for spacing."""
    p = etree.Element(qn("w:p"))
    pPr = etree.SubElement(p, qn("w:pPr"))
    spacing = etree.SubElement(pPr, qn("w:spacing"))
    spacing.set(qn("w:line"), "360")
    spacing.set(qn("w:lineRule"), "auto")
    return p


def extract_images_from_source(docx_path):
    """Extract all images from source docx, return dict of rId -> (bytes, filename)."""
    images = {}
    with zipfile.ZipFile(docx_path, 'r') as z:
        # Read relationships to find image rIds
        rels_path = "word/_rels/document.xml.rels"
        if rels_path in z.namelist():
            rels_xml = etree.fromstring(z.read(rels_path))
            # Use default namespace - rels file uses xmlns="http://schemas.openxmlformats.org/package/2006/relationships"
            ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"
            for rel in rels_xml.findall(f"{{{ns_rel}}}Relationship"):
                target = rel.get("Target")
                rtype = rel.get("Type", "")
                if target and "media/" in target and "image" in rtype.lower():
                    rId = rel.get("Id")
                    filename = target.split("/")[-1]
                    # Find matching file in zip
                    for name in z.namelist():
                        if name.endswith(filename):
                            images[rId] = (z.read(name), filename)
                            break
    return images


def insert_paragraph_after(ref_element, new_element):
    """Insert a new paragraph element after the reference paragraph element."""
    parent = ref_element.getparent()
    index = list(parent).index(ref_element)
    parent.insert(index + 1, new_element)
    return new_element


def remove_paragraphs_between(body, start_after, end_before_texts):
    """Remove paragraphs between start_after element and before elements
    whose text contains any of end_before_texts."""
    parent = body
    children = list(parent)
    start_idx = children.index(start_after) if start_after in children else -1
    if start_idx < 0:
        return

    to_remove = []
    for i in range(start_idx + 1, len(children)):
        child = children[i]
        if child.tag != qn("w:p"):
            continue
        text = "".join(t.text or "" for t in child.findall(".//" + qn("w:t")))
        if any(ebt in text for ebt in end_before_texts):
            break
        to_remove.append(child)

    for elem in to_remove:
        parent.remove(elem)


def find_paragraph_by_text(body, text_fragment):
    """Find a paragraph element containing the given text fragment."""
    for p in body.findall(qn("w:p")):
        full_text = "".join(t.text or "" for t in p.findall(".//" + qn("w:t")))
        if text_fragment in full_text:
            return p
    return None


def find_section_heading(body, section_text):
    """Find a section heading paragraph (一、... through 九、...)."""
    for p in body.findall(qn("w:p")):
        full_text = "".join(t.text or "" for t in p.findall(".//" + qn("w:t")))
        # Match section headings like "一、创意背景", "二、选用的大模型", etc.
        # The template may have the text split across runs
        if section_text in full_text:
            return p
    return None


def delete_instruction_page(doc):
    """Delete the assignment instruction page (first page of template)."""
    body = doc.element.body

    # Find and remove paragraphs from start up to the page break before cover page
    # The instruction page ends with "（本页面在提交最终报告时可以删除）" and a page break
    paragraphs = list(body.findall(qn("w:p")))

    # Find the "可以删除" paragraph
    delete_marker = None
    page_break_idx = -1
    for i, p in enumerate(paragraphs):
        text = "".join(t.text or "" for t in p.findall(".//" + qn("w:t")))
        if "可以删除" in text:
            delete_marker = i
        if delete_marker is not None:
            # Look for page break after the delete marker
            br = p.find(".//" + qn("w:br"))
            if br is not None and br.get(qn("w:type")) == "page":
                page_break_idx = i
                break

    if page_break_idx >= 0:
        # Remove everything up to and including the page break paragraph
        for i in range(page_break_idx, -1, -1):
            body.remove(paragraphs[i])
        print(f"  Deleted {page_break_idx + 1} paragraphs (instruction page)")
    else:
        print("  Warning: Could not find instruction page boundary")


def get_next_heading_text(body, current_heading_text):
    """Find the text of the next section heading after current one."""
    found_current = False
    for p in body.findall(qn("w:p")):
        full_text = "".join(t.text or "" for t in p.findall(".//" + qn("w:t")))
        if current_heading_text in full_text:
            found_current = True
            continue
        if found_current:
            for sh in SECTION_HEADINGS:
                if sh in full_text:
                    return sh
    return None


def clear_placeholders_after_heading(body, heading_text):
    """Remove placeholder paragraphs between a heading and the next heading."""
    heading_p = find_section_heading(body, heading_text)
    if heading_p is None:
        print(f"  Warning: heading '{heading_text}' not found")
        return

    next_heading_text = get_next_heading_text(body, heading_text)

    parent = body
    children = list(parent)
    start_idx = children.index(heading_p)

    to_remove = []
    for i in range(start_idx + 1, len(children)):
        child = children[i]
        if child.tag != qn("w:p"):
            continue
        text = "".join(t.text or "" for t in child.findall(".//" + qn("w:t")))
        if next_heading_text and next_heading_text in text:
            break
        # Only remove paragraphs that look like placeholders or are empty
        stripped = text.strip()
        if (not stripped or
            "介绍本AI创意" in stripped or
            "（以知识图谱为例" in stripped or
            "基本概念" in stripped or
            "介绍AI创意" in stripped or
            "给出构建" in stripped or
            "给出本AI" in stripped or
            "对本AI创意" in stripped or
            "概述本创意" in stripped or
            "如有参考资料" in stripped or
            "如果涉及" in stripped or
            "介绍通过什么网站" in stripped):
            to_remove.append(child)

    for elem in to_remove:
        parent.remove(elem)


def insert_content_after_heading(body, heading_text, paragraph_elements):
    """Insert a list of paragraph elements after the specified heading."""
    heading_p = find_section_heading(body, heading_text)
    if heading_p is None:
        print(f"  Warning: cannot insert after '{heading_text}' - heading not found")
        return

    # Insert in reverse order so they end up in the right sequence
    ref_elem = heading_p
    for pe in paragraph_elements:
        parent = body
        idx = list(parent).index(ref_elem)
        parent.insert(idx + 1, pe)
        ref_elem = pe


def add_image_to_doc(doc, image_bytes, width_inches=5.5):
    """Add an image to the document. Returns the rId for the image."""
    # We'll use python-docx's add_picture on an in-memory paragraph
    # But since we need to insert at specific positions, we'll use the
    # low-level approach with relationships
    pass


def make_image_paragraph(doc, image_bytes, image_num, caption_text,
                         width_inches=5.5):
    """Create a paragraph with an image and centered caption.
    Returns list of [image_paragraph, caption_paragraph]."""

    # Create image part and get rId
    image_stream = io.BytesIO(image_bytes)
    rId, image_part = doc.part.get_or_add_image(image_stream)

    # Calculate EMU dimensions
    width_emu = int(width_inches * 914400)

    # Get image dimensions to calculate proportional height
    from PIL import Image as PILImage
    img = PILImage.open(io.BytesIO(image_bytes))
    img_w, img_h = img.size
    height_emu = int(width_emu * img_h / img_w)

    # Create drawing element
    drawing_xml = f'''<w:drawing xmlns:w="{W}" xmlns:wp="{WP}" xmlns:r="{R}" xmlns:a="{A}" xmlns:pic="{PIC}">
      <wp:inline distT="0" distB="0" distL="0" distR="0">
        <wp:extent cx="{width_emu}" cy="{height_emu}"/>
        <wp:docPr id="{image_num}" name="Picture {image_num}" descr="{caption_text}"/>
        <a:graphic>
          <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
            <pic:pic>
              <pic:nvPicPr>
                <pic:cNvPr id="0" name="Picture {image_num}"/>
                <pic:cNvPicPr/>
              </pic:nvPicPr>
              <pic:blipFill>
                <a:blip r:embed="{rId}"/>
                <a:stretch><a:fillRect/></a:stretch>
              </pic:blipFill>
              <pic:spPr>
                <a:xfrm><a:off x="0" y="0"/><a:ext cx="{width_emu}" cy="{height_emu}"/></a:xfrm>
                <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
              </pic:spPr>
            </pic:pic>
          </a:graphicData>
        </a:graphic>
      </wp:inline>
    </w:drawing>'''

    drawing_elem = etree.fromstring(drawing_xml)

    # Image paragraph - centered
    img_p = etree.Element(qn("w:p"))
    img_pPr = etree.SubElement(img_p, qn("w:pPr"))
    jc = etree.SubElement(img_pPr, qn("w:jc"))
    jc.set(qn("w:val"), "center")
    r = etree.SubElement(img_p, qn("w:r"))
    r.append(drawing_elem)

    # Caption paragraph - centered, smaller font
    cap_p = make_paragraph_xml(
        text=caption_text,
        font_name=BODY_FONT,
        font_size=Pt(10),
        bold=False,
        color=RGBColor(0x66, 0x66, 0x66),
        alignment="center",
        first_line_indent=False,
        space_after=Pt(18),
        line_spacing=1.2,
    )

    return img_p, cap_p


def make_table_xml(headers, rows, col_widths=None):
    """Create a w:tbl element with header row and data rows."""
    tbl = etree.Element(qn("w:tbl"))

    # Table properties
    tblPr = etree.SubElement(tbl, qn("w:tblPr"))
    tblW = etree.SubElement(tblPr, qn("w:tblW"))
    tblW.set(qn("w:type"), "dxa")
    tblW.set(qn("w:w"), "9026")  # Full width for A4 with margins

    # Borders
    borders = etree.SubElement(tblPr, qn("w:tblBorders"))
    for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        b = etree.SubElement(borders, qn(f"w:{edge}"))
        b.set(qn("w:val"), "single")
        b.set(qn("w:color"), "BBBBBB")
        b.set(qn("w:sz"), "4")

    # Column widths - always create tblGrid (required for valid docx)
    num_cols = len(headers)
    if col_widths is None:
        col_widths = [9026 // num_cols] * num_cols
    tblGrid = etree.SubElement(tbl, qn("w:tblGrid"))
    for w in col_widths:
        gc = etree.SubElement(tblGrid, qn("w:gridCol"))
        gc.set(qn("w:w"), str(w))

    # Header row
    tr = etree.SubElement(tbl, qn("w:tr"))
    trPr = etree.SubElement(tr, qn("w:trPr"))
    etree.SubElement(trPr, qn("w:tblHeader"))

    for header_text in headers:
        tc = etree.SubElement(tr, qn("w:tc"))
        tcPr = etree.SubElement(tc, qn("w:tcPr"))
        tcW = etree.SubElement(tcPr, qn("w:tcW"))
        tcW.set(qn("w:type"), "dxa")
        tcW.set(qn("w:w"), "2260")

        # Header background
        shd = etree.SubElement(tcPr, qn("w:shd"))
        shd.set(qn("w:fill"), "1A3C6D")
        shd.set(qn("w:val"), "clear")

        # Cell margins
        tcMar = etree.SubElement(tcPr, qn("w:tcMar"))
        for edge in ["top", "left", "bottom", "right"]:
            m = etree.SubElement(tcMar, qn(f"w:{edge}"))
            m.set(qn("w:type"), "dxa")
            m.set(qn("w:w"), "80" if edge in ["top", "bottom"] else "120")

        # Header text
        p = etree.SubElement(tc, qn("w:p"))
        pPr = etree.SubElement(p, qn("w:pPr"))
        jc = etree.SubElement(pPr, qn("w:jc"))
        jc.set(qn("w:val"), "center")

        r = make_run_element(header_text, font_name="Microsoft YaHei",
                            font_size=Pt(10), bold=True,
                            color=RGBColor(0xFF, 0xFF, 0xFF))
        p.append(r)

    # Data rows
    for row_data in rows:
        tr = etree.SubElement(tbl, qn("w:tr"))
        for cell_text in row_data:
            tc = etree.SubElement(tr, qn("w:tc"))
            tcPr = etree.SubElement(tc, qn("w:tcPr"))
            tcW = etree.SubElement(tcPr, qn("w:tcW"))
            tcW.set(qn("w:type"), "dxa")
            tcW.set(qn("w:w"), "2260")

            tcMar = etree.SubElement(tcPr, qn("w:tcMar"))
            for edge in ["top", "left", "bottom", "right"]:
                m = etree.SubElement(tcMar, qn(f"w:{edge}"))
                m.set(qn("w:type"), "dxa")
                m.set(qn("w:w"), "80" if edge in ["top", "bottom"] else "120")

            p = etree.SubElement(tc, qn("w:p"))
            pPr = etree.SubElement(p, qn("w:pPr"))
            jc = etree.SubElement(pPr, qn("w:jc"))
            jc.set(qn("w:val"), "center")

            r = make_run_element(cell_text, font_name=BODY_FONT,
                                font_size=Pt(10), bold=False,
                                color=BODY_COLOR)
            p.append(r)

    return tbl


def insert_table_after_heading(body, heading_text, headers, rows, col_widths=None):
    """Insert a table after the specified heading."""
    heading_p = find_section_heading(body, heading_text)
    if heading_p is None:
        print(f"  Warning: heading '{heading_text}' not found for table insertion")
        return

    tbl = make_table_xml(headers, rows, col_widths)
    # Insert empty paragraph after table for spacing
    empty_p = make_empty_xml()

    parent = body
    idx = list(parent).index(heading_p)
    parent.insert(idx + 1, tbl)
    parent.insert(idx + 2, empty_p)


# ────────────────────────────────────────────────────────────────────
# Content extraction from source report (using python-docx)
# ────────────────────────────────────────────────────────────────────

def read_source_content():
    """Read and organize the source document content."""
    doc = Document(str(SOURCE_PATH))

    sections = {}
    current_section = None
    current_heading = None

    for para in doc.paragraphs:
        text = para.text.strip()
        style = para.style.name if para.style else ""

        if not text:
            continue

        # Detect section headings
        if style.startswith("Heading 1") or (text.startswith(("一、", "二、", "三、", "四、", "五、", "六、"))):
            current_section = text
            sections[current_section] = {"subsections": [], "paragraphs": []}
            current_heading = text
        elif style.startswith("Heading 2") or (text[:3].replace(".", "").isdigit() and "." in text[:4]):
            if current_section:
                sections[current_section]["subsections"].append({
                    "title": text,
                    "paragraphs": []
                })
                current_heading = text
        else:
            if current_section:
                target = sections[current_section]
                if target["subsections"]:
                    target["subsections"][-1]["paragraphs"].append(text)
                else:
                    target["paragraphs"].append(text)

    # Extract tables
    tables = []
    for table in doc.tables:
        table_data = []
        for row in table.rows:
            row_data = [cell.text.strip() for cell in row.cells]
            table_data.append(row_data)
        tables.append(table_data)

    return sections, tables, doc


# ────────────────────────────────────────────────────────────────────
# Main merge logic
# ────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("Merging source report into template...")
    print("=" * 60)

    # 1. Copy template to output
    print("\n[1/5] Copying template...")
    shutil.copy2(TEMPLATE_PATH, OUTPUT_PATH)
    print(f"  Output: {OUTPUT_PATH}")

    # 2. Load documents
    print("\n[2/5] Loading documents...")
    doc = Document(str(OUTPUT_PATH))
    body = doc.element.body

    # Extract images from source
    print("  Extracting images from source...")
    images = extract_images_from_source(SOURCE_PATH)
    # Sort by rId to maintain order
    image_list = sorted(images.items(), key=lambda x: int(x[0].replace("rId", "")))
    print(f"  Found {len(image_list)} images")

    # Read source content
    print("  Reading source content...")
    source_sections, source_tables, source_doc = read_source_content()
    print(f"  Source has {len(source_sections)} sections, {len(source_tables)} tables")

    # 3. Delete instruction page
    print("\n[3/5] Removing instruction page...")
    delete_instruction_page(doc)

    # 4. Fill in content section by section
    print("\n[4/5] Filling in content...")

    # ── Section 一: 创意背景 ──
    print("  Section 一: 创意背景")
    clear_placeholders_after_heading(body, "一、创意背景")

    bg_items = [
        make_subheading_xml("1.1 航天器轨道力学的重要性"),
        make_body_xml("航天器怎么飞、往哪飞、飞多快——这些问题的答案都在轨道力学里。从1957年\"斯普特尼克1号\"上天到现在，每一次发射任务都离不开轨道计算。空间站怎么维持在400公里高度，导航卫星怎么排成星座，探测器怎么借力飞向火星，靠的都是同一套轨道动力学原理。"),
        make_body_xml("联合国外空司的数据显示，到2024年底，天上跑着的卫星已经超过一万颗，光SpaceX的星链就占了五千多颗。这么多东西挤在近地轨道上，撞上的风险不是开玩笑的。2009年俄罗斯的Cosmos-2251撞上美国的Iridium-33，碎渣到现在还在威胁其他航天器。所以轨道模拟和碰撞预警这件事，不只是一个练习题——它确实有用。"),
        make_body_xml("航天动力学是专业课里的硬骨头。开普勒方程、坐标变换、轨道摄动，这些东西推公式的时候还好，真要在脑子里想出卫星在三维空间里怎么转，就不那么容易了。课本上的公式推了一大堆，但缺一个能让人直观看到的东西。于是就有了这个想法：能不能自己写一个工具，把参数调进去就能看到轨道长什么样？"),
        make_empty_xml(),
        make_subheading_xml("1.2 用AI写工程代码靠谱吗"),
        make_body_xml("这半年各种AI工具冒出来之后，一个很自然的问题是：它们能帮我们写工程代码吗？不是说写个网页、写个爬虫那种，而是涉及到公式推导、数值积分、坐标变换这种工程计算的代码。试过之后发现确实可以。你把轨道力学的公式扔给它，它能给出对应的Python实现，甚至能指出你可能弄错的符号。效率提升是实实在在的——以前自己翻书、查论文、写代码、调bug，现在大半时间省下来了。"),
        make_body_xml("这个项目说白了就是一次实验：用AI工具（Claude写主力代码，DeepSeek核对公式，Kimi查资料，通义千问给设计建议），配合航空航天专业课上学到的东西，能不能搞出一个真正能跑、能看、能用的轨道模拟程序。它不是在追什么\"AI赋能\"的口号，就是想看看这个东西在实践中到底能走多远。"),
        make_empty_xml(),
        make_subheading_xml("1.3 为什么要做这个"),
        make_body_xml("具体来说，三个原因："),
        make_body_xml("（1）上课的时候老师画轨道图只能手绘，讲了半天轨道倾角、升交点进动，同学们还是不太能想象三维空间里的样子。有个能交互的工具会好很多。"),
        make_body_xml("（2）近地轨道越来越挤了。就算是做作业，如果能顺便搞清楚两颗卫星什么时候会靠得太近，也不算白做。"),
        make_body_xml("（3）平时用AI工具都是问问题、查资料，从来没有用它完整地开发过一个工程项目。借这个机会看看AI辅助写代码的上限在哪，踩过什么坑。"),
    ]
    insert_content_after_heading(body, "一、创意背景", bg_items)

    # ── Section 二: 选用的大模型 ──
    print("  Section 二: 选用的大模型")
    clear_placeholders_after_heading(body, "二、选用的大模型")

    ai_items = [
        make_body_xml("这个项目写了将近两千行代码，大概九成是靠AI生成的。但不是说把需求丢给它就完事了——每种工具用法不同，踩过不少坑。下面按工具分开记录。"),
        make_empty_xml(),
        make_subheading_xml("2.1 Claude —— 主力写代码"),
        make_body_xml("Claude包了绝大多数的代码。从搭框架到最后调bug，基本都靠它。"),
        make_body_xml("具体使用方式：一开始只给了Claude一句话：\"帮我写一个卫星轨道模拟器，带GUI，用Python\"。它直接建议拆成六个模块，选tkinter+matplotlib+scipy，这个架构判断是对的，后面就没怎么改过结构。"),
        make_body_xml("算法部分是把轨道力学课本上的公式逐段喂给它——开普勒方程、旋转矩阵、J2摄动加速度——要求它翻译成Python。它会写完代码顺带解释一步，这比自己翻书写要快得多。"),
        make_body_xml("GUI部分来回改了三四轮。先让它出第一版，跑起来看看哪里不对，截图发回去让它改。深色主题、标签页切换、卫星列表这些都是一轮一轮调出来的。"),
        make_body_xml("Claude对numpy、scipy这些科学计算库非常熟。轨道力学这种比较窄的领域它也懂，开普勒方程、J2公式随手就来。最好的用法是把框架定好，让它填充具体实现。"),
        make_empty_xml(),
        make_subheading_xml("2.2 DeepSeek —— 负责核对公式"),
        make_body_xml("DeepSeek拿来当\"第二审稿人\"。Claude写了算法，丢给DeepSeek看一下有没有公式错误。"),
        make_body_xml("最开始自己写了个RK4积分器，DeepSeek看了之后建议直接用scipy的solve_ivp。它详细解释了rtol和atol怎么影响轨道长期传播精度，说服我换掉了自己的实现。ECI转ECEF的矩阵、GMST计算公式、迭代法解大地纬度——这些比较绕的部分代码写完都发给了DeepSeek确认。它真的找出了一个符号错误。"),
        make_body_xml("DeepSeek在数学推导上比Claude严谨。Claude擅长\"帮你写出来\"，DeepSeek擅长\"帮你验证对不对\"。两个配合着用的效果比单独用任何一个都强。"),
        make_empty_xml(),
        make_subheading_xml("2.3 Kimi —— 查资料"),
        make_body_xml("Kimi干了最多的是文献和参数查询，它支持长文本，适合查专业资料。问了开普勒方程的牛顿迭代法为什么不收敛的情况，Kimi给了详细的收敛性分析和初值选择建议。确认了一堆物理常数的精确值：μ=3.986004418×10¹⁴ m³/s²，J2=1.08262668×10⁻³。查了ISS、天宫、北斗三号、星链的实际轨道高度和倾角，用来验证系统预设参数。"),
        make_body_xml("Kimi搜中文资料的能力明显好于英文工具。轨道动力学这种中文学术术语比较多的领域，用Kimi比用英文搜索效率高。"),
        make_empty_xml(),
        make_subheading_xml("2.4 通义千问 —— UI设计建议"),
        make_body_xml("可视化方案和UI布局上参考了通义千问的一些建议。它的中文审美理解还不错。问了怎么在tkinter里合理地放多个matplotlib图表，它给了分标签页（Notebook）的方案。配色上它建议用深蓝背景搭高对比度的彩色轨道线，说是\"航天风格\"，跑起来确实好看就沿用了。"),
        make_body_xml("通义千问在设计建议上比技术实现上靠谱。有些回答比较虚，AI味重，得自己筛选哪些建议能用。"),
    ]
    insert_content_after_heading(body, "二、选用的大模型", ai_items)

    # ── Section 三: 总体设计方案 ──
    print("  Section 三: 总体设计方案")
    clear_placeholders_after_heading(body, "三、总体设计方案")

    # Build module table first
    module_headers = ["模块名称", "文件名", "行数", "功能描述"]
    module_rows = [
        ["轨道计算引擎", "orbit_core.py", "304", "开普勒方程求解、轨道要素转换、RK4/RK45数值积分、J2摄动与大气阻力模型"],
        ["可视化模块", "visualization.py", "239", "2D/3D轨道图绘制、地面轨迹投影、实时轨道动画"],
        ["GUI界面", "gui.py", "989", "tkinter图形界面、参数输入面板、matplotlib图表嵌入、菜单与文件操作"],
        ["碰撞预警", "collision.py", "137", "双星最小距离计算、碰撞风险评估、接近事件检测"],
        ["工具函数", "utils.py", "170", "物理常数定义、TLE数据解析、坐标转换、预设轨道参数"],
        ["主程序入口", "main.py", "10", "模块整合与程序启动"],
    ]
    module_table = make_table_xml(module_headers, module_rows)

    # Build all content in correct order as single list
    all_design = [
        make_subheading_xml("3.1 系统总体架构"),
        make_body_xml("整个程序拆成六个模块，每个只管自己那一摊事（整体界面见第五章的运行截图）。"),
        module_table,  # insert table directly
        make_empty_xml(),
        make_subheading_xml("3.2 功能设计"),
        make_body_xml("一共五个功能模块，覆盖了从添加卫星到碰撞检测的完整流程："),
        make_body_xml("（1）轨道参数输入与管理：加卫星有两种方式。一种是选预设——系统内置了7种常见轨道：ISS、天宫、北斗MEO、GEO、闪电轨道、太阳同步轨道和星链。点一下就行，不用手动填参数。另一种是自己输入六根数。也支持导入NORAD发布的TLE格式文件。"),
        make_body_xml("（2）轨道传播与计算：内置两种算法。开普勒传播用解析法求解，牛顿迭代解开普勒方程，纯二体问题，跑得快，适合教学演示和短时间预测。数值传播用scipy的solve_ivp求解器，可以加上J2项和大气阻力，看轨道长期怎么漂移。"),
        make_body_xml("（3）多维度可视化展示：四类视图。2D投影三个平面（XY/XZ/YZ），3D轨道带地球模型可以拖拽旋转，地面轨迹看经纬度覆盖，还有两颗卫星之间的距离随时间变化曲线。"),
        make_body_xml("（4）碰撞预警与风险评估：两星之间逐时刻算距离，找到最接近点和最小距离。设了三级阈值：不到1公里标红色\"危险\"，1到10公里标橙色\"警告\"，10到50公里标黄色\"注意\"。"),
        make_body_xml("（5）数据管理与导出：模拟配置可以存成JSON文件，下次直接加载回来。结果可以导出CSV，包含每个时刻每颗卫星的ECI位置和地理经纬度。"),
        make_empty_xml(),
        make_subheading_xml("3.3 技术选型"),
        make_body_xml("Python 3.12 + 标准科学计算库：GUI用tkinter，数值计算用NumPy+SciPy的solve_ivp，绑图用Matplotlib+mplot3d，数据用json存配置/csv导结果。全是标准或常用库，Windows/Mac/Linux都能跑。"),
        make_empty_xml(),
        make_subheading_xml("3.4 轨道力学模型"),
        make_body_xml("几个关键的物理模型："),
        make_body_xml("开普勒方程（M = E - e·sinE）：牛顿迭代法求解，精度到1e-14，一般三五步就收敛了。"),
        make_body_xml("COE转RV：六根数通过3-1-3欧拉角旋转矩阵转成ECI坐标系下的位置和速度矢量。"),
        make_body_xml("J2摄动：地球不是完美球体，赤道鼓包对轨道有影响。公式是a_J2 = -1.5·J2·(μ/r²)·(Rₑ/r)²乘上方向因子，算出来升交点会慢慢漂。"),
        make_body_xml("大气阻力：用指数模型分7层高度区间拟合大气密度，再乘以阻力系数和面质比。低轨卫星受这个影响比较大。"),
        make_body_xml("坐标变换：ECI到ECEF到经纬度，中间要用格林尼治恒星时和地球自转矩阵，纬度用迭代法解。"),
    ]
    insert_content_after_heading(body, "三、总体设计方案", all_design)

    # ── Section 四: 实验步骤 ──
    print("  Section 四: 实验步骤")
    clear_placeholders_after_heading(body, "四、实验步骤")

    steps_items = [
        make_body_xml("本项目的实验流程围绕\"需求分析→AI协作开发→迭代调试→集成测试\"这条主线展开。以下记录使用四种AI工具协作开发的全过程。"),
        make_empty_xml(),
        make_subheading_xml("4.1 需求分析与架构设计（Claude）"),
        make_body_xml("将项目需求描述给Claude：\"帮我写一个卫星轨道模拟器，带GUI，用Python\"。Claude建议将系统拆分为六个独立模块——轨道计算引擎、可视化模块、GUI界面、碰撞预警、工具函数和主程序入口。选定tkinter作为GUI框架、matplotlib做图表、scipy做数值求解。这个架构在整个开发过程中没有改变过。"),
        make_empty_xml(),
        make_subheading_xml("4.2 核心算法实现（Claude + DeepSeek配合）"),
        make_body_xml("把轨道力学课本上的公式逐段输入Claude——开普勒方程、3-1-3旋转矩阵、J2摄动加速度公式——让它翻译成Python。然后用DeepSeek审核公式实现的正确性。DeepSeek发现了一个J2分量系数错误（z分量应该是3-5(z/r)²而非1-5(z/r)²），并从球谐展开原始形式推导验证。两个工具交替使用：Claude写→DeepSeek审→发现问题丢回给Claude修。"),
        make_empty_xml(),
        make_subheading_xml("4.3 参考数据查询与参数验证（Kimi）"),
        make_body_xml("通过Kimi查询物理常数精确值（地心引力常数μ、J2系数、地球自转速率）、ISS和天宫等航天器的实际轨道参数、NORAD TLE格式规范。利用Kimi的长文本能力查阅轨道力学相关中文文献，将查到的数据作为预设轨道库的参考基准。"),
        make_empty_xml(),
        make_subheading_xml("4.4 GUI界面迭代开发（Claude + 通义千问）"),
        make_body_xml("GUI部分经历了三四轮迭代。第一版Claude生成基础框架→跑起来截图→发给Claude调整→再跑再看。通义千问在UI布局上给了关键建议：分标签页（Notebook）组织多个matplotlib图表，深蓝背景搭配高对比度轨道线配色，地面轨迹起点标圈终点标方框等细节。中文字体在matplotlib中的配置问题也是通义千问提示后解决的。"),
        make_empty_xml(),
        make_subheading_xml("4.5 联调与Bug修复（全工具链）"),
        make_body_xml("联调阶段出了几个典型问题：scipy的solve_ivp需要指定t_eval否则返回稀疏解、matplotlib中文乱码需要改rcParams、Tk图表更新后不刷新需要手动调draw()。这些问题Claude基本每轮都能给出正确的修复方案。最终在Windows 11上完成了全部功能的集成测试（见第五章运行效果）。"),
    ]
    insert_content_after_heading(body, "四、实验步骤", steps_items)

    # ── Section 五: 程序运行效果 ──
    print("  Section 五: 程序运行效果")
    clear_placeholders_after_heading(body, "五、程序运行效果")

    fig_captions = [
        "图1  程序启动初始界面（深色主题，左侧控制面板+右侧显示区）",
        "图2  添加ISS国际空间站卫星（预设轨道选择+参数自动填充）",
        "图3  添加天宫CSS空间站（双卫星列表管理）",
        "图4  模拟运行完成——综合视图（3D轨道+2D投影+参数面板）",
        "图5  3D轨道交互视图（ISS蓝色+天宫红色，含地球模型）",
        "图6  地面轨迹视图（ISS蓝色+天宫红色，经纬度投影）",
        "图7  碰撞预警——距离分析（双星距离曲线+风险评估弹窗）",
        "图8  多卫星管理（4颗不同类型轨道卫星的列表视图）",
        "图9  多轨道综合模拟结果（ISS+天宫+北斗MEO+闪电轨道共4星对比）",
    ]
    subsection_texts = [
        "5.1 程序启动与主界面", "5.2 添加卫星——预设轨道库", "5.3 多卫星管理",
        "5.4 模拟运行——综合视图", "5.5 3D轨道交互视图", "5.6 地面轨迹视图",
        "5.7 碰撞预警——距离分析", "5.8 多轨道类型添加", "5.9 多轨道综合模拟",
    ]
    subsection_descs = [
        "图1是一打开的样子。深蓝底色的窗口，左边是控制面板分三块——预设选择、自定参数、模拟设置，右边是空白的图表区。顶上菜单栏有文件、模拟、视图、帮助，底栏显示\"就绪\"。等用户添加卫星之后才有东西可看。",
        "图2是选好ISS预设后点添加的结果。下拉框选了\"国际空间站 ISS (~400km LEO)\"，右侧的自定参数面板会自动填上对应的六根数，下面还带一段轨道说明。点了添加后，ISS出现在左下角的卫星列表里（树形表显示名字、半长轴、偏心率、倾角），状态栏也跳成\"已添加: ISS\"。",
        "图3是在ISS基础上又加了天宫CSS。列表里现在两条记录——蓝色ISS半长轴6786km倾角51.64°，红色Tiangong半长轴6768km倾角41.5°。两个空间站的轨道高度差不多，但倾角差了10度，后面看轨道图的时候能清楚看出区别。底栏计数变成了2。",
        "图4是模拟跑完之后切到\"综合视图\"标签页的效果。设了6小时模拟、60秒步长，开了J2摄动。综合视图是2×2布局：左上是3D轨道（蓝线ISS红线天宫，中间浅蓝球是地球），右上是XY平面投影，左下是XZ平面投影，右下是参数面板列着两颗星的所有轨道根数。底栏显示\"模拟完成 | 2颗卫星 | 6h共361步 | J2=On\"。",
        "图5是\"3D轨道视图\"标签页，全屏3D坐标系。可以看到ISS的轨道面（51.64°倾角）和天宫的轨道面（41.5°倾角）掰开了一个角度。鼠标能拖拽旋转、滚轮缩放，随便换角度看。左上角工具栏可以缩放、平移、保存图片。蓝色和红色的轨道圈都贴着中间的半透明地球模型。",
        "图6切到\"地面轨迹\"标签页，显示两颗卫星在地球表面的经纬度投影。蓝色ISS轨迹覆盖了南北纬约51.6°，红色天宫覆盖约41.5°，恰好对应各自的轨道倾角。起点的圆圈和终点的方框标得很清楚。右侧图例一目了然。",
        "图7是点了\"碰撞检测\"之后的效果。弹出了一个评估报告窗口，表格里列着两颗星的最小距离、风险等级和发生时间。程序自动切到\"距离分析\"标签页，画出了两颗星之间距离随时间变化的曲线，橙色虚线是50km预警线，红点标出了最近的位置。本场景中ISS和天宫差着几百公里，风险等级是\"安全（SAFE）\"。",
        "图8是继续加了北斗MEO和闪电轨道之后的卫星列表。现在清单一共4颗：两颗LEO近圆（ISS、天宫），一颗MEO近圆（北斗，半长轴27906km，约LEO的4倍），一颗大椭圆闪电轨道（偏心率0.74）。不用看图表，光看列表里这几行数字就能感受到轨道类型的差异有多大。",
        "图9是4颗星一起跑的综合视图。不同轨道的尺度对比特别直观——LEO轨道紧挨着地球，北斗MEO是个大圆圈，闪电轨道拉出一个长椭圆，远地点快怼到画面边缘了（近40000km）。XY和XZ两个投影面里四种轨道线同时呈现，同时跑、同时画。左下地面轨迹能看到不同倾角对应的纬度覆盖差异，右下参数面板列出了全部四颗星的详细数据。",
    ]

    # Build all content for section 五 as a single list
    run_content = [
        make_body_xml("在Windows 11上跑了完整的功能测试，下面9张截图记录了从打开程序到多星模拟的全过程。"),
        make_empty_xml(),
    ]

    for i, (rid, (img_bytes, fname)) in enumerate(image_list):
        if i >= 9:
            break

        # Add subsection heading and description
        run_content.append(make_subheading_xml(subsection_texts[i]))
        run_content.append(make_body_xml(subsection_descs[i]))

        # Add image and caption
        try:
            img_p, cap_p = make_image_paragraph(doc, img_bytes, i + 1, fig_captions[i])
            run_content.append(img_p)
            run_content.append(cap_p)
            print(f"    Inserted image {i+1}: {fig_captions[i][:40]}...")
        except Exception as e:
            print(f"    Warning: failed to insert image {i+1}: {e}")

    insert_content_after_heading(body, "五、程序运行效果", run_content)

    # ── Section 六: 实验总结 ──
    print("  Section 六: 实验总结")
    clear_placeholders_after_heading(body, "六、实验总结")

    summary_items = [
        make_body_xml("回头想，这个项目几个收获："),
        make_body_xml("（1）对轨道力学的理解比单纯做作业深入了很多。以前背公式考试就过了，现在公式变成代码一行一行跑出来，哪一步数据不对马上就发现。课本上的J2摄动说\"升交点会进动\"，程序跑出来肉眼看到轨道面真的在慢慢转，这种感觉是看书得不到的。"),
        make_body_xml("（2）和AI协作这件事，比想象的难，也比想象的简单。难在第一次用不熟，prompt写得太笼统出来的代码基本要重写；简单在熟悉之后——把需求拆细、一次只让它做一件事、跑完验证再给下一步——效率能翻好几倍。1849行代码自己手写大概要做一两周，最后实际花了大概两天。"),
        make_body_xml("（3）写GUI比写算法麻烦。轨道计算的逻辑是明确的，但让tkinter里的图表刷新、标签页切换、按钮响应都正常工作，花的调试时间比算法部分多得多。matplotlib嵌在tkinter里的后端问题（Tk vs Agg）、中文字体缺字问题，解决起来全是Google+AI反复试出来的，没有一步到位的方案。"),
        make_body_xml("（4）跨学科的思路。以前觉得AI和航天是两个完全不同的赛道。做完这个发现，AI能做的事比想象的多——但它擅长的是\"实现\"，不是\"设计\"。说清楚要做什么、怎么验证、什么算对，这是人的事。把它当成一个打字飞快的助手用，比把它当成万能答案机靠谱得多。"),
    ]
    insert_content_after_heading(body, "六、实验总结", summary_items)

    # ── Section 七: 课程学习总结 ──
    print("  Section 七: 课程学习总结")
    clear_placeholders_after_heading(body, "七、课程学习总结")

    # AI comparison table
    ai_headers = ["AI工具", "核心优势", "适用场景", "评分"]
    ai_rows = [
        ["Claude", "代码能力强，工程化思路清晰", "主力写代码、搭架构", "★★★★★"],
        ["DeepSeek", "数学推导严谨，会主动指出公式错误", "验证算法、核对推导", "★★★★☆"],
        ["Kimi", "中文资料搜索最好，长文本支持好", "查文献、确认参数", "★★★★☆"],
        ["通义千问", "设计建议实用，中文交流顺畅", "UI方案咨询", "★★★☆☆"],
    ]
    ai_table = make_table_xml(ai_headers, ai_rows)

    all_learn = [
        make_subheading_xml("7.1 四个AI工具实际用下来的对比"),
        make_body_xml("跑完全程之后对这几个工具的差别有了很具体的感受：", indent=False),
        ai_table,
        make_empty_xml(),
        make_body_xml("这四个工具分开用效果一般，配合起来就好很多。我的流程基本固定了：Claude写代码→DeepSeek审算法→Kimi补资料→通义千问提UI意见。这个流水线比任何一个单打独斗都靠谱。"),
        make_body_xml("但有一说一，AI工具是\"辅助\"不是\"替代\"这件事在这项目里体会很深。它写出来的代码第一版能跑的概率不到一半，需要自己看懂然后指挥它改。如果自己完全不懂轨道力学和Python，它写出来的bug你根本看不出来。说白了，AI降低了从想法到代码的成本，但没降低理解问题本质的难度。"),
        make_empty_xml(),
        make_subheading_xml("7.2 还能怎么改进"),
        make_body_xml("时间有限，有些地方做了但不够好，列在这里："),
        make_body_xml("（1）摄动力不全：目前只有J2和简化的阻力，日月引力、太阳光压、高阶引力场（J3、J4）都没加。后面如果能接上poliastro或astropy这种专业库，精度能上一个量级。"),
        make_body_xml("（2）TLE要从Space-Track自动拉数据：现在是手动下载文件导入的。Celestrak有公开API，直接请求更新多省事。"),
        make_body_xml("（3）碰撞概率算得太粗糙：位置误差椭球体没考虑，协方差传播没做。要真用来评估风险，这个必须改。"),
        make_body_xml("（4）地球可视化可以升级：现在就是个蓝色球。如果能贴上Blue Marble纹理、加上海岸线（cartopy就很好用），观感能上一个档次。"),
        make_body_xml("（5）长时间模拟性能优化：模拟跨度拉长到几个月的时候，solve_ivp要跑好几分钟。换成变步长策略或者并行能快一些。"),
    ]
    insert_content_after_heading(body, "七、课程学习总结", all_learn)

    # ── Section 八: 主要参考资料（非必写，已删除）──
    print("  Section 八: 主要参考资料 (skipped - cleared)")
    clear_placeholders_after_heading(body, "八、主要参考资料")

    # ── Section 九: 核心代码说明 ──
    print("  Section 九: 核心代码说明")
    clear_placeholders_after_heading(body, "九、核心代码说明")

    code_items = [
        make_body_xml("本系统由6个Python源文件组成，代码总计1849行。以下简要说明各模块的核心设计。", indent=True),
        make_empty_xml(),
        make_subheading_xml("orbit_core.py —— 轨道计算引擎（304行）"),
        make_body_xml("实现开普勒轨道传播与数值积分两条计算路径。核心函数包括：开普勒方程牛顿迭代求解器（kepler_solver，收敛精度1e-14）、轨道六根数到ECI位置速度的坐标转换（coe2rv，使用3-1-3欧拉角旋转矩阵）、J2摄动加速度计算（j2_perturbation）、大气阻力模型（drag_acceleration，7层指数密度模型）、scipy solve_ivp驱动的数值传播器（propagate_numerical）。"),
        make_empty_xml(),
        make_subheading_xml("visualization.py —— 可视化模块（239行）"),
        make_body_xml("基于matplotlib的轨道可视化系统。支持2D三平面投影（plot_2d_projections）、3D交互式轨道（plot_3d_orbit，含mplot3d地球球体模型）、地面轨迹图（plot_ground_track，经纬度投影处理跨180°经线）、双星距离-时间曲线（plot_distance）。所有图表通过FigureCanvasTkAgg嵌入tkinter GUI。"),
        make_empty_xml(),
        make_subheading_xml("gui.py —— 图形用户界面（989行）"),
        make_body_xml("基于tkinter的主界面框架。采用Notebook标签页组织多视图、左侧控制面板（预设轨道下拉选择+自定义六根数输入+模拟参数设置）、卫星列表Treeview管理、菜单栏（文件/模拟/视图/帮助）、状态栏实时反馈。深色主题配色方案。"),
        make_empty_xml(),
        make_subheading_xml("collision.py —— 碰撞预警模块（137行）"),
        make_body_xml("实现双星最小距离计算（find_min_distance，逐时间步遍历）、三级碰撞风险评估（<1km红色危险、1-10km橙色警告、10-50km黄色注意）、连续接近事件检测（detect_close_approaches）和简化碰撞概率估算。"),
        make_empty_xml(),
        make_subheading_xml("utils.py —— 工具函数（170行）"),
        make_body_xml("包含物理常数定义（WGS84参数、引力常数）、NORAD TLE两行轨道根数格式解析器（parse_tle）、ECI/ECEF/LLA坐标系统转换函数、7种预设轨道参数库（ISS、天宫、北斗MEO、GEO、闪电轨道、太阳同步轨道、星链）。"),
    ]
    insert_content_after_heading(body, "九、核心代码说明", code_items)

    # 5. Save
    print("\n[5/5] Saving document...")

    # Remove any leftover template-only paragraphs (the section heading formatting hints)
    # Ensure clean XML structure

    doc.save(str(OUTPUT_PATH))
    print(f"  Saved: {OUTPUT_PATH}")

    # Verify
    print("\n" + "=" * 60)
    print("Verification:")
    print(f"  Paragraphs: {len(doc.paragraphs)}")
    print(f"  Tables: {len(doc.tables)}")
    print(f"  Images extracted: {len(image_list)}")

    # Count actual images in output
    output_imgs = len(body.findall(".//" + qn("wp:inline")))
    print(f"  Images in output: {output_imgs}")

    # List section headings found
    print("\n  Sections found in output:")
    for p in body.findall(qn("w:p")):
        text = "".join(t.text or "" for t in p.findall(".//" + qn("w:t")))
        for sh in SECTION_HEADINGS:
            if sh in text and text.strip().startswith(("一", "二", "三", "四", "五", "六", "七", "八", "九")):
                print(f"    {text.strip()[:60]}")
                break

    print("\nDone!")


if __name__ == "__main__":
    main()
