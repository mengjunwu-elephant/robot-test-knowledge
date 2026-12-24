"""Expand the approved Word components. Keep style and pagination in the DOCX."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from docx.text.paragraph import Paragraph
from docx.text.run import Run

TEMPLATE = Path(__file__).resolve().parents[3] / "assets/templates/专项测试报告模板_v2.0.docx"
APPROVED = "f2aa1745ecdbded8122b9ac4053872c88ce57c998e5251314d1321f47eff9494"
FIELDS = set("""report_title goal scene tools controls versions when_where scope setup criteria
item_name objective priority prerequisites window step_1 step_2 metric object_1 object_2 object_3
evidence item_conclusion test level verdict overall follow_up resources records measurement terms""".split())
SUMMARY = ["序号", "测试项", "优先级", "测试结论"]
SUBHEADS = ["测试目的", "测试方法", "实测数据", "结论"]


def tags(node):
    return [t.get(qn("w:val")) for t in node.iter(qn("w:tag"))]


def master(path=TEMPLATE):
    doc = Document(path)
    fields = tags(doc.element)
    if set(fields) != FIELDS or len(fields) != len(FIELDS):
        raise ValueError(f"模板填写位置不一致，缺失 {sorted(FIELDS-set(fields))}，请核对重复或新增控件")
    if len(doc.tables) != 4 or len(doc.paragraphs) != 40:
        raise ValueError("模板缺少概述、测试项、实测表或汇总样板")
    if any(rel.is_external or rel.reltype.endswith("/image") for rel in doc.part.rels.values()):
        raise ValueError("空模板含外链或图片")
    if sha256(Path(path).read_bytes()).hexdigest() != APPROVED:
        raise ValueError(f"模板与评审稿不一致，请检查 {path.name}")
    return doc


def replace_fields(node, values):
    for slot in list(node.iter(qn("w:sdt"))):
        key, = tags(slot)
        run = OxmlElement("w:r")
        run.append(deepcopy(slot.find(qn("w:sdtPr")).find(qn("w:rPr"))))
        value = values[key]
        Run(run, None).text = "待确认" if value is None or value == "" else str(value)
        slot.getparent().replace(slot, run)


def set_text(p, value):
    # Retain all direct font / paragraph formatting, including CJK fonts.
    for r in list(p.findall(qn("w:r")))[1:]:
        p.remove(r)
    Run(p.find(qn("w:r")), None).text = str(value)


def heading(p, number, title=None):
    runs = p.findall(qn("w:r"))
    for fragment in runs[1:-1]:
        p.remove(fragment)
    Run(runs[0], None).text = number + " "
    if title is not None:
        Run(runs[1], None).text = title
    return p


def expand_table(sample, labels, rows, widths=None):
    """Reuse header/body cell geometry. Rescale to the same printable width."""
    table = deepcopy(sample)
    grid = table.find(qn("w:tblGrid"))
    if widths is None:
        total = sum(int(c.get(qn("w:w"))) for c in grid)
        first = min(2350, total // 2)
        width = (total - first) // (len(labels) - 1)
        widths = [first] + [width] * (len(labels) - 1)
        widths[-1] += total - sum(widths)
    if len(labels) != len(widths):
        raise ValueError("表头与列宽不匹配")
    grid.clear()
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    header, data = table.findall(qn("w:tr"))
    table.remove(header)
    table.remove(data)
    for index, values in enumerate([labels, *rows]):
        if len(values) != len(labels):
            raise ValueError(f"实测表第 {index + 1} 行列数不符")
        row = deepcopy(data if index else header)
        cells = row.findall(qn("w:tc"))
        for c in cells:
            row.remove(c)
        for col, value in enumerate(values):
            c = deepcopy(cells[min(col, len(cells)-1)])
            c.find(qn("w:tcPr")).find(qn("w:tcW")).set(qn("w:w"), str(widths[col]))
            p = c.find(qn("w:p"))
            replace_fields(p, dict.fromkeys(tags(p), value))
            set_text(p, value)
            # Keep the original font, rules and repeated header. Allow dense matrices to fit.
            if len(rows) > 2:
                spacing = p.find(".//" + qn("w:spacing"))
                gap = "0" if len(rows) >= 7 else "15"
                spacing.set(qn("w:before"), gap)
                spacing.set(qn("w:after"), gap)
                if len(rows) >= 7:
                    c.find(".//" + qn("w:tcMar") + "/" + qn("w:top")).set(qn("w:w"), "40")
            row.append(c)
        table.append(row)
    return table


def figure(doc, before, path, caption):
    from docx.image.image import Image
    image = Image.from_file(str(path))
    scale = min(5.7 / image.width.inches, 5.6 / image.height.inches, 1)
    p = OxmlElement("w:p")
    before.addprevious(p)
    para = Paragraph(p, doc)
    para.paragraph_format.keep_with_next = True
    para.add_run().add_picture(str(path), width=Inches(scale * image.width.inches))
    before.addprevious(caption)


def render(report):
    doc = master()
    # Detach only the reusable block. Never rewrite the overview or the footer.
    body = doc.element.body
    headings = [p._p for p in doc.paragraphs if p._p.pPr is not None and p._p.pPr.pStyle is not None
                and p._p.pPr.pStyle.val == "1"]
    _, item_start, summary, appendix = headings
    _, solo, multi, totals = [t._tbl for t in doc.tables]
    samples = list(body)[body.index(item_start):body.index(summary)]
    for part in samples:
        body.remove(part)
    for r_id, rel in list(doc.part.rels.items()):
        if rel.reltype.endswith("/glossaryDocument"):
            doc.part.drop_rel(r_id)
    normal = deepcopy(next(p for p in samples if "objective" in tags(p)))
    def line(msg):
        p = deepcopy(normal)
        replace_fields(p, {"objective": msg})
        return p

    items = report["items"]
    for i, item in enumerate(items, 1):
        chapter = i + 1
        for source in samples:
            p = deepcopy(source)
            if source is solo or source is multi:
                if (source is multi) == report["comparison"]:
                    for block in item["tables"]:
                        summary.addprevious(expand_table(p, *block))
                continue
            key = next(iter(tags(p)), None)
            if key == "step_2":
                continue
            if key == "step_1":
                for num, step in enumerate(item["steps"], 1):
                    row = deepcopy(p)
                    numbering = row.find(qn("w:pPr")).find(qn("w:numPr"))
                    numbering.getparent().remove(numbering)
                    marker = deepcopy(item_start.find(qn("w:r")))
                    marker.find(qn("w:rPr")).find(qn("w:sz")).set(qn("w:val"), "22")
                    Run(marker, None).text = f"{num}.  "
                    row.find(qn("w:sdt")).addprevious(marker)
                    replace_fields(row, {key: step})
                    if len(item["steps"]) <= 3:
                        Paragraph(row, doc).paragraph_format.keep_with_next = True
                    summary.addprevious(row)
                continue
            text = Paragraph(p, doc).text
            if text in ("单产品多轮测试", "多产品对比测试"):
                if (text == "多产品对比测试") != report["comparison"]:
                    continue
                if not report["comparison"] and not item["multiple"]:
                    set_text(p, "单产品测试")
            if key == "item_name":
                heading(p, f"{chapter}.", f"测试项{i}：")
                for mark in list(p.iter(qn("w:bookmarkStart"))) + list(p.iter(qn("w:bookmarkEnd"))):
                    p.remove(mark)
            elif re.fullmatch(r"2\.[1-4] .+", text):
                heading(p, str(chapter) + text[1:3])
                for mark in list(p.iter(qn("w:bookmarkStart"))) + list(p.iter(qn("w:bookmarkEnd"))):
                    p.remove(mark)
            if key == "evidence":
                Paragraph(p, doc).paragraph_format.keep_with_next = True
                for path, title in item["figures"]:
                    figure(doc, summary, path, line(title))
            replace_fields(p, item["fields"])
            summary.addprevious(p)
            if key == "evidence":
                for detail in item["details"]:
                    paragraph = line(detail)
                    if detail.startswith("执行状态"):
                        Paragraph(paragraph, doc).paragraph_format.keep_with_next = True
                    summary.addprevious(paragraph)

    # Only renumber the original summary and appendix headings.
    for p in list(body)[body.index(summary):]:
        if p.tag == qn("w:p"):
            m = re.match(r"([34])(\.\d*) ", Paragraph(p, doc).text)
            if m:
                heading(p, str(len(items) + int(m[1]) - 1) + m[2])
    matrix = [it["summary"] for it in items]
    totals.getparent().replace(totals, expand_table(totals, SUMMARY, matrix, [900,2600,1240,3540]))
    replace_fields(body, report["overview"])
    return doc


def verify(doc, report, original=None):
    """Cross-check the saved document against the confirmed plan, not its own counts."""
    items = report["items"]
    n = len(items)
    strings = [p.text for p in doc.paragraphs]
    headings = [p.text for p in doc.paragraphs if p._p.find(".//"+qn("w:outlineLvl")) is not None]
    expected = ["1. 测试概述", "1.1 测试目的", "1.2 测试环境", "1.3 测试范围与优先级",
                "1.4 测试准备", "1.5 数据记录与评定原则"]
    tables = iter(doc.tables[1:-1])
    for i, item in enumerate(items, 1):
        name, priority = item["summary"][1:3]
        expected.append(f"{i+1}. 测试项{i}：{name}")
        expected.extend(f"{i+1}.{j} {s}" for j,s in enumerate(SUBHEADS,1))
        for offset, field, value in ((2,"优先级","优先级："+priority),
                                     (4,"结论", item["summary"][-1])):
            label = expected[-(5-offset)]
            if label not in strings or strings[strings.index(label)+1:strings.index(label)+2] != [value]:
                raise ValueError(f"第 {i} 项{field}与确认清单不一致")
        for cols, rows in item["tables"]:
            table = next(tables, None)
            if table is None or [[c.text for c in r.cells] for r in table.rows] != [cols, *rows]:
                raise ValueError(f"第 {i} 项工况、对象或轮次回读不一致")
    expected.extend([f"{n+2}. 总体结论与建议", f"{n+2}.1 测试结论汇总", f"{n+2}.2 后续建议",
                     f"{n+3}. 附录", f"{n+3}.1 测试资源与逐次记录", f"{n+3}.2 测量方法与术语说明"])
    if headings != expected:
        pos = next((j for j,(a,b) in enumerate(zip(headings,expected)) if a!=b),min(len(headings),len(expected)))
        raise ValueError(f"章节顺序不符，第 {pos+1} 处预期 {expected[pos:pos+1]}，实际 {headings[pos:pos+1]}")
    start = strings.index("1.3 测试范围与优先级")+1
    scope = "\n".join(strings[start:strings.index("1.4 测试准备")])
    if scope != report["overview"]["scope"]:
        raise ValueError(f"概述 1.3 与确认范围不符，应为 {n} 项")
    last = doc.tables[-1]
    summary = [SUMMARY, *(item["summary"] for item in items)]
    if len(last.rows) != len(summary) or next(tables,None) is not None:
        raise ValueError(f"汇总或实测表数量有误，应汇总 {n} 项")
    for idx, (row, values) in enumerate(zip(last.rows, summary)):
        if [c.text for c in row.cells] != values:
            raise ValueError(f"汇总第 {idx} 项名称、顺序、优先级或结论不符")
    if tags(doc.element) or "总体结论："+report["overview"]["overall"] not in strings[strings.index(expected[-5])+1:]:
        raise ValueError("总体结论与分项不一致或残留模板控件")
    if original is not None:
        expected_text = [p.text for p in original.paragraphs]
        if strings != expected_text:
            pos = next((i for i, pair in enumerate(zip(strings, expected_text)) if pair[0] != pair[1]),
                       min(len(strings),len(expected_text)))
            raise ValueError(f"第 {pos+1} 段与确认计划不一致，请核对方法、证据或说明")
        if [[c.text for c in row.cells] for row in doc.tables[0].rows] != [
                [c.text for c in row.cells] for row in original.tables[0].rows]:
            raise ValueError("测试环境与确认计划不符")
        def images(document):
            return sorted(sha256(rel.target_part.blob).hexdigest() for rel in document.part.rels.values()
                          if rel.reltype.endswith("/image"))
        if len(doc.inline_shapes) != len(original.inline_shapes) or images(doc) != images(original):
            raise ValueError("图片与确认计划不符")
