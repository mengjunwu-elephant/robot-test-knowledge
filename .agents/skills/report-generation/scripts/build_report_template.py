"""Build the empty specialized-test report Word template."""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "templates" / "专项测试报告模板_v1.0.docx"

NAVY = RGBColor(0x1F, 0x4E, 0x79)
HEADER_FILL = "1F4E79"
PLACEHOLDER_FILL = "FFF2CC"
LABEL_FILL = "D6E3F0"


def set_run_font(run, size, bold=False, color=None, east_asia="微软雅黑"):
    run.bold = bold
    run.font.size = Pt(size)
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    if color is not None:
        run.font.color.rgb = color


def shade_cell(cell, fill):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")
    tcPr.append(shd)


def set_cell_border(cell):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "8FA4B8")
        tcBorders.append(element)
    tcPr.append(tcBorders)


def set_cell_text(cell, text, *, bold=False, size=10.5, fill=None, center=False, color=None):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(text)
    set_run_font(run, size, bold=bold, color=color)
    if fill:
        shade_cell(cell, fill)
    set_cell_border(cell)
    for p in cell.paragraphs:
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE


def add_paragraph(doc, text, *, size=11, bold=False, space_before=6, space_after=6, color=None, center=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    set_run_font(run, size, bold=bold, color=color)
    return p


def add_heading_styled(doc, text, level):
    size = 18 if level == 1 else 16
    return add_paragraph(doc, text, size=size, bold=True, space_before=14, space_after=8, color=NAVY)


def set_table_pagination(table, *, repeat_header=False):
    for row in table.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    if repeat_header:
        header = table.rows[0]
        header._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for cell in header.cells:
            cell.paragraphs[0].paragraph_format.keep_with_next = True


def add_table(doc, headers, rows, col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, header in enumerate(headers):
        set_cell_text(table.rows[0].cells[i], header, bold=True, size=10.5, fill=HEADER_FILL, center=True, color=RGBColor(255, 255, 255))
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            fill = PLACEHOLDER_FILL if str(value).startswith("【") else None
            set_cell_text(table.rows[r].cells[c], value, size=10.5, fill=fill)
    if col_widths:
        for row in table.rows:
            for i, width in enumerate(col_widths):
                row.cells[i].width = Cm(width)
    set_table_pagination(table, repeat_header=True)
    doc.add_paragraph()
    return table


def add_kv_table(doc, pairs):
    table = doc.add_table(rows=len(pairs), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, (key, value) in enumerate(pairs):
        set_cell_text(table.rows[i].cells[0], key, bold=True, size=10.5, fill=LABEL_FILL)
        fill = PLACEHOLDER_FILL if str(value).startswith("【") else None
        set_cell_text(table.rows[i].cells[1], value, size=10.5, fill=fill)
        table.rows[i].cells[0].width = Cm(4.2)
        table.rows[i].cells[1].width = Cm(12.3)
    set_table_pagination(table)
    doc.add_paragraph()
    return table


def build():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(11)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    add_paragraph(doc, "软件测试报告 — 【产品或模块】【专项名称】", size=22, bold=True, space_before=0, space_after=10, color=NAVY, center=True)
    add_paragraph(doc, "专项明细报告模板 v1.0　　黄色单元格为待填写项，生成前须替换或标明待确认 / 未执行 / 部分完成。", size=10.5, space_before=0, space_after=12, center=True)

    add_heading_styled(doc, "0. 报告登记", 1)
    add_kv_table(
        doc,
        [
            ("项目名称", "【填写】"),
            ("专项名称", "【填写】"),
            ("报告类型", "【单对象专项 / 多产品对比专项】"),
            ("被测对象", "【单对象填写名称；对比专项列出全部对象】"),
            ("型号与版本", "【完整软硬件 / 固件 / SDK 版本；未知填待确认】"),
            ("测试日期及场地", "【填写】"),
            ("测试负责人", "【填写】"),
            ("预期依据", "【需求 / 规格 / 已确认用例 / 本轮确认口径；缺失填待确认】"),
            ("取值方式", "【采集入口、真值量取、统计口径；对比专项须先统一】"),
            ("编写日期", "【YYYY-MM-DD】"),
        ],
    )

    add_heading_styled(doc, "1. 测试概述", 1)
    add_heading_styled(doc, "1.1 测试目的", 2)
    add_paragraph(doc, "【说明本专项要量化或对比什么，以及结果用于什么决策。不要写通过或失败。】")

    add_heading_styled(doc, "1.2 测试环境", 2)
    add_table(
        doc,
        ["项目", "说明"],
        [
            ["测试场景", "【填写】"],
            ["测试设备", "【填写】"],
            ["对比条件", "【单对象填不适用；对比专项写相同条件、顺序轮换等】"],
            ["型号与版本", "【与登记栏一致；未知填待确认】"],
            ["测试日期及房间", "【填写】"],
        ],
        [4.2, 12.3],
    )

    add_heading_styled(doc, "1.3 测试范围与优先级", 2)
    add_paragraph(doc, "【列出测试项数量、覆盖内容和优先级。未执行项单独列出，不计入已完成。无正式验收门槛时写明本轮采用的预期依据或统计档位。】")

    add_heading_styled(doc, "1.4 测试准备：坐标、安装与读取链路", 2)
    add_paragraph(doc, "【写明坐标定义、测距或测角基准、安装要求、采集入口和真值量取方法。准备核对不纳入性能评分。】")
    add_paragraph(doc, "对比专项准备记录（单对象专项删除本表，或只保留一列对象）：", size=10.5, bold=True)
    add_table(
        doc,
        ["准备记录项目", "对象A", "对象B", "对象C"],
        [
            ["产品型号、软硬件及工具版本", "【填写】", "【填写】", "【填写】"],
            ["采集入口及处理链路", "【填写】", "【填写】", "【填写】"],
            ["安装位置、高度及朝向", "【填写】", "【填写】", "【填写】"],
            ["坐标、单位及换算方法", "【填写】", "【填写】", "【填写】"],
            ["取值阶段与有效标志", "【填写】", "【填写】", "【填写】"],
            ["时间同步及测量精度", "【填写】", "【填写】", "【填写】"],
        ],
    )
    add_paragraph(doc, "【对比前核对各对象取值方式。不一致时先统一；本轮无法统一则后文对比结论写“取值方式未统一，本轮暂不对比”。】")

    add_heading_styled(doc, "1.5 数据记录与评定原则", 2)
    add_paragraph(doc, "【写明记录指标、无输出是否计入分母、统计方法见附录。结论必须对照已确认预期和实测数据。预期缺失、未执行或部分完成的项，只记录状态，不下通过或不通过结论。】")

    add_heading_styled(doc, "2. 测试项1：【测试项名称】", 1)
    add_heading_styled(doc, "2.1 测试目的", 2)
    add_paragraph(doc, "【验证……。】")

    add_heading_styled(doc, "2.2 测试方法", 2)
    add_paragraph(doc, "优先级：【P1 / P2 / P3】。")
    add_paragraph(doc, "执行状态：【已执行 / 部分完成 / 未执行 / 阻塞】。")
    add_paragraph(doc, "前置条件：【填写】。")
    add_paragraph(doc, "采集窗口：【填写】。")
    add_paragraph(doc, "预期结果 / 评定依据：【引用已确认预期；缺失填待确认】。")
    add_paragraph(doc, "测试步骤：")
    add_paragraph(doc, "1. 【步骤】")
    add_paragraph(doc, "2. 【步骤】")
    add_paragraph(doc, "3. 【对比专项补充：各对象测试顺序、轮次和统一取值方式】")

    add_heading_styled(doc, "2.3 实测数据", 2)
    add_paragraph(doc, "本项记录指标：【填写本项实际统计量。不以单点代替全程。】")
    add_paragraph(doc, "单对象专项使用下表；对比专项改为按对象分列，或复制本表。", size=10.5)
    add_table(
        doc,
        ["工况编号及条件", "次数/时长", "实测记录", "证据索引"],
        [
            ["【1-01】", "【填写】", "【原始记录或统计值；未测填未执行】", "【日志/截图路径】"],
            ["【1-02】", "【填写】", "【填写】", "【填写】"],
        ],
    )
    add_paragraph(doc, "对比专项分列表示例：", size=10.5, bold=True)
    add_table(
        doc,
        ["工况编号及条件", "对象A实测", "对象B实测", "对象C实测"],
        [
            ["【1-01】", "【填写】", "【填写】", "【填写】"],
            ["【1-02】", "【填写】", "【填写】", "【填写】"],
        ],
    )

    add_heading_styled(doc, "2.4 实测截图日志", 2)
    add_paragraph(doc, "【粘贴截图或写明日志、视频、原始表路径。对比专项按对象分别给出证据位置。无证据时写“无”并说明原因。】")
    add_paragraph(doc, "对象A证据位置：【填写】")
    add_paragraph(doc, "对象B证据位置：【单对象删除本行】")
    add_paragraph(doc, "对象C证据位置：【单对象删除本行】")

    add_heading_styled(doc, "2.5 测试结果", 2)
    add_paragraph(doc, "【用实测数据对照预期，写出可核对的数值、分布、异常和证据。不要在本节直接写通过或失败。】")
    add_table(
        doc,
        ["验证项", "预期结果/评定依据", "实测结果", "对照说明"],
        [
            ["【步骤或指标】", "【预期；缺失填待确认】", "【实测；未测填未执行】", "【一致 / 偏离 / 无法对照】"],
            ["【步骤或指标】", "【填写】", "【填写】", "【填写】"],
        ],
    )

    add_heading_styled(doc, "2.6 结论", 2)
    add_paragraph(doc, "【仅在本项已执行且预期依据明确时，根据 2.5 的对照结果写结论。未执行、部分完成或预期待确认时，只写状态，不下通过或不通过结论。对比专项在取值方式未统一时，不写对比结论。】")

    add_paragraph(doc, "【按实际测试项复制第 2 章。第 2 项起编号顺延为 3、4…，总体结论与附录编号随之顺延。删除模板中的示例占位和本说明。单对象专项删除对比分列表和多余对象证据行。】", size=10.5, bold=True)

    add_heading_styled(doc, "3. 总体结论与建议", 1)
    add_heading_styled(doc, "3.1 测试结论汇总", 2)
    add_paragraph(doc, "【先用文字列出已完成项的主要发现，再填汇总表。未执行项结论栏写未执行，不写通过。】")
    add_table(
        doc,
        ["序号", "测试项", "优先级", "执行状态", "测试结论"],
        [
            ["1", "【测试项1】", "【P1】", "【已执行 / 部分完成 / 未执行】", "【对照预期后的结论，或状态说明】"],
            ["2", "【测试项2】", "【填写】", "【填写】", "【填写】"],
        ],
    )

    add_heading_styled(doc, "3.2 对比结论", 2)
    add_paragraph(doc, "【仅多产品对比专项保留本节。取值方式已统一时，按同一口径比较并写明条件差异。取值方式未统一时，写“取值方式未统一，本轮暂不对比”，各对象结果仍保留在分项中。单对象专项删除本节。】")

    add_heading_styled(doc, "3.3 后续建议", 2)
    add_paragraph(doc, "【列出待确认事项、未执行项、需统一的取值方式，以及下一轮验证优先级。】")

    add_heading_styled(doc, "4. 附录", 1)
    add_heading_styled(doc, "4.1 测试资源与逐次记录", 2)
    add_paragraph(doc, "【列出用例、原始日志、截图、视频和统计表位置。知识库不保存具体项目实测报告。】")
    add_heading_styled(doc, "4.2 测量方法与术语说明", 2)
    add_paragraph(doc, "【说明误差、分位数、跳变、无输出、有效次数等本专项实际使用的定义。】")
    add_heading_styled(doc, "4.3 执行流程及比较规则", 2)
    add_paragraph(doc, "【说明采集顺序、复测轮次、对比档位是否仅为统计口径，以及取值方式如何统一。】")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(build())
