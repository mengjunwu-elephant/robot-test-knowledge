"""Fill a specialized-test report with confirmed items and test methods."""
import argparse
import operator
from collections import Counter
from decimal import Decimal
import json
import os
import re
from pathlib import Path

NAVY = None
HEADER_FILL = "1F4E79"
PLACEHOLDER_FILL = "FFF2CC"
LABEL_FILL = "D6E3F0"
PENDING_VALUES = {"", "待确认", "YYYY-MM-DD"}
PASS_WORDS = "通过|合格|达标"
FAIL_WORDS = "不通过|未通过|失败|不合格|不达标|未达标"
VERDICT_WORDS = (
    rf"通过了?验收|{FAIL_WORDS}|部分通过|{PASS_WORDS}|"
    r"(?:不符合|符合|未满足|满足|未达到|达到)(?:已确认的?)?(?:预期|验收要求|验收标准|准出标准|规格要求)"
)
RESULT_VERDICT_RE = re.compile(
    rf"(?:因此|所以|据此|由此)?\s*(?:(?:结果|结论|判定)(?:为|[:：])?\s*)?"
    rf"(?:本项|该项|本轮|本次|各项|所有测试项|所有指标|全部指标)?\s*(?:测试|验收)?\s*"
    rf"(?:(?:结果|结论|判定)(?:为|[:：])?\s*)?(?:均|全部|共有|已)?\s*(?:\d+\s*项\s*)?"
    rf"(?:{VERDICT_WORDS})(?:\s*\d+\s*项)?(?:[（(](.+)[）)]|[：:]\s*(.+))?[！!]?"
)
RANK_RELATION = r"优于|劣于|等于|相当于|[><=＞＜＝]"
METHOD_NAMES = re.compile(
    r"峰峰值|峰值|均值|中位数|最大值|最小值|末值|瞬时值|累计值|原始值|滤波值|上升沿|下降沿|\bp\d+(?:\.\d+)?\b"
)
INCOMPARABLE_MARKERS = ("未统一", "无法直接比较", "不可比", "不能直接比较", "口径不同", "口径不一致")
INCOMPARABLE_CONCLUSION = "取值方式未统一，本轮暂不对比。"
TEMPLATE = Path(__file__).resolve().parents[3] / "assets/templates/专项测试报告模板_v1.0.docx"
PREPARATION_FIELDS = (
    "产品型号、软硬件及工具版本",
    "采集入口及处理链路",
    "安装位置、高度及朝向",
    "坐标、单位及换算方法",
    "取值阶段与有效标志",
    "时间同步及测量精度",
)


def load_docx():
    try:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor
    except ImportError as exc:
        raise SystemExit(
            "缺少依赖 python-docx。请先运行: python -m pip install python-docx"
        ) from exc
    return {
        "Document": Document,
        "WD_TABLE_ALIGNMENT": WD_TABLE_ALIGNMENT,
        "WD_ALIGN_PARAGRAPH": WD_ALIGN_PARAGRAPH,
        "WD_LINE_SPACING": WD_LINE_SPACING,
        "OxmlElement": OxmlElement,
        "qn": qn,
        "Cm": Cm,
        "Pt": Pt,
        "RGBColor": RGBColor,
    }


DOCX = None


def docx():
    global DOCX, NAVY
    if DOCX is None:
        DOCX = load_docx()
        NAVY = DOCX["RGBColor"](0x1F, 0x4E, 0x79)
    return DOCX


def set_run_font(run, size, bold=False, color=None, east_asia="微软雅黑"):
    api = docx()
    run.bold = bold
    run.font.size = api["Pt"](size)
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(api["qn"]("w:eastAsia"), east_asia)
    if color is not None:
        run.font.color.rgb = color


def shade_cell(cell, fill):
    api = docx()
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = api["OxmlElement"]("w:shd")
    shd.set(api["qn"]("w:fill"), fill)
    shd.set(api["qn"]("w:val"), "clear")
    tcPr.append(shd)


def set_cell_border(cell):
    api = docx()
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = api["OxmlElement"]("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = api["OxmlElement"](f"w:{edge}")
        element.set(api["qn"]("w:val"), "single")
        element.set(api["qn"]("w:sz"), "4")
        element.set(api["qn"]("w:space"), "0")
        element.set(api["qn"]("w:color"), "8FA4B8")
        tcBorders.append(element)
    tcPr.append(tcBorders)


def set_cell_text(cell, text, *, bold=False, size=10.5, fill=None, center=False, color=None):
    api = docx()
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = (
        api["WD_ALIGN_PARAGRAPH"].CENTER if center else api["WD_ALIGN_PARAGRAPH"].LEFT
    )
    paragraph.paragraph_format.space_before = api["Pt"](2)
    paragraph.paragraph_format.space_after = api["Pt"](2)
    run = paragraph.add_run("" if text is None else str(text))
    set_run_font(run, size, bold=bold, color=color)
    if fill:
        shade_cell(cell, fill)
    set_cell_border(cell)
    for p in cell.paragraphs:
        p.paragraph_format.line_spacing_rule = api["WD_LINE_SPACING"].SINGLE


def add_paragraph(doc, text, *, size=11, bold=False, space_before=6, space_after=6, color=None, center=False):
    api = docx()
    p = doc.add_paragraph()
    p.alignment = api["WD_ALIGN_PARAGRAPH"].CENTER if center else api["WD_ALIGN_PARAGRAPH"].LEFT
    p.paragraph_format.space_before = api["Pt"](space_before)
    p.paragraph_format.space_after = api["Pt"](space_after)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    set_run_font(run, size, bold=bold, color=color)
    return p


def add_heading_styled(doc, text, level):
    size = 18 if level == 1 else 16
    heading = add_paragraph(doc, text, size=size, bold=True, space_before=14, space_after=8, color=NAVY)
    heading.paragraph_format.keep_with_next = True
    return heading


def set_table_pagination(table, *, repeat_header=False):
    xml_element = docx()["OxmlElement"]
    for row in table.rows:
        row._tr.get_or_add_trPr().append(xml_element("w:cantSplit"))
    if repeat_header:
        header = table.rows[0]
        header._tr.get_or_add_trPr().append(xml_element("w:tblHeader"))
        for cell in header.cells:
            cell.paragraphs[0].paragraph_format.keep_with_next = True


def add_table(doc, headers, rows):
    api = docx()
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = api["WD_TABLE_ALIGNMENT"].CENTER
    table.autofit = True
    for i, header in enumerate(headers):
        set_cell_text(
            table.rows[0].cells[i],
            header,
            bold=True,
            size=10.5,
            fill=HEADER_FILL,
            center=True,
            color=api["RGBColor"](255, 255, 255),
        )
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            fill = PLACEHOLDER_FILL if str(value).startswith("【") else None
            set_cell_text(table.rows[r].cells[c], value, size=10.5, fill=fill)
    set_table_pagination(table, repeat_header=True)
    doc.add_paragraph()
    return table


def add_kv_table(doc, pairs):
    api = docx()
    table = doc.add_table(rows=len(pairs), cols=2)
    table.alignment = api["WD_TABLE_ALIGNMENT"].CENTER
    for i, (key, value) in enumerate(pairs):
        set_cell_text(table.rows[i].cells[0], key, bold=True, size=10.5, fill=LABEL_FILL)
        fill = PLACEHOLDER_FILL if str(value).startswith("【") or str(value) in PENDING_VALUES else None
        set_cell_text(table.rows[i].cells[1], value, size=10.5, fill=fill)
        table.rows[i].cells[0].width = api["Cm"](4.2)
        table.rows[i].cells[1].width = api["Cm"](12.3)
    set_table_pagination(table)
    doc.add_paragraph()
    return table


def placeholder(text):
    return f"【{text}】"


def filled(value):
    if isinstance(value, (dict, list)):
        entries = value.values() if isinstance(value, dict) else value
        return any(filled(entry) for entry in entries)
    text = "" if value is None else str(value).strip()
    if not text or text in PENDING_VALUES:
        return False
    if text.startswith("【") and text.endswith("】"):
        return False
    if text.startswith("待实测") or text.startswith("待确认"):
        return False
    return True


# A value is evidence only in its own measurement field. Never walk arbitrary
# metadata (unit, source name, limits, notes) looking for a nonempty value.
MISSING = re.compile(
    r"未执行|未实测|未测试|未测|未采集|未提供|未取得|未获取|未记录|待补|待填|待测|待实测|待确认|待定|"
    r"历史|上轮|上次|上版|上一|旧版|前次|往次|参考值|无效|未知|暂无|没有|无(?:有效|实测)?(?:数据|读数|记录|结果|样本)|"
    r"无实测|尚无|尚未|阻塞|不适用|无验收|无预期|未设定|未确认|未定义|未明确|未批准|未确定|缺失|缺少|"
    r"(?i:\b(?:n/?a|null|none|tbd|pending|unknown|historical|not executed)\b)"
)
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
UNIT = r"(?:ms|[μµu]s|s|mm|cm|m|km|kg|g|m/s|mm/s|Hz|kHz|℃|°C|°|%|次|个|秒|毫秒|分钟|帧|条|件|V|A|N|dB)"
READING = re.compile(
    rf"(?P<label>有效次数|记录数|次数|异常次数|错误次数|误差|延迟|响应时间|耗时|实测值?|读数|峰值|结果)?"
    rf"\s*(?:为|[:=：])?\s*(?P<number>{NUMBER})\s*(?P<unit>{UNIT})?"
)
OPERATORS = {
    "不超过": "<=", "至多": "<=", "小于等于": "<=", "不大于": "<=", "≤": "<=", "<=": "<=",
    "不少于": ">=", "至少": ">=", "大于等于": ">=", "不小于": ">=", "≥": ">=", ">=": ">=",
    "小于": "<", "<": "<", "大于": ">", ">": ">", "为": "==", "等于": "==", "=": "==", "==": "==",
}
LIMIT = re.compile(
    rf"(?P<label>有效次数|记录数|次数|异常次数|错误次数|误差|延迟|响应时间|耗时|实测值?|读数|峰值|结果)?"
    rf"\s*(?P<op>{'|'.join(map(re.escape, OPERATORS))})?\s*(?P<number>{NUMBER})\s*(?P<unit>{UNIT})?"
)
COMPARATORS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq}


def known(value):
    return (filled(value) and str(value).strip() not in {"/", "-", "—", "无"}
            and not MISSING.search(str(value)))


def exclusion(record):
    """Keep out-of-scope observations visible without crediting them to this run."""
    if record.get("period", "current") != "current":
        return "历史参考" if record.get("period") == "history" else "轮次待确认"
    kind = record.get("evidence_kind", "hardware")
    if kind != "hardware":
        return "仅仿真" if kind == "simulation" else "证据来源待确认"
    target = record.get("target_version")
    if target is not None and (not known(target) or record.get("version") != target):
        return "版本不匹配或缺少实测版本"
    if record.get("valid", True) is not True:
        return "记录有效性待确认"
    if record.get("status", "") not in ("", "已执行", "部分完成"):
        return str(record.get("status") or "状态待确认")
    return ""


def current(record):
    return not exclusion(record)


def raw_value(record):
    data = record.get("data")
    if not isinstance(data, dict):
        return data
    if not current(data):
        return None
    for field in ("value", "reading", "读数", "实测值", "记录"):
        if field in data:
            return data[field]
    return None


def number_and_unit(value, pattern=READING, unit=None):
    if isinstance(value, bool):
        return None
    match = pattern.fullmatch(str(value).strip().rstrip("。"))
    if not match or (unit and match["unit"] and unit != match["unit"]):
        return None
    label = match["label"] or ""
    implied = "次" if label.endswith(("次数", "记录数")) else ""
    return Decimal(match["number"]), match["unit"] or unit or implied, label, match.groupdict().get("op")


def reading(record):
    data = record.get("data")
    unit = data.get("unit") if isinstance(data, dict) else None
    if unit and record.get("unit") and unit != record["unit"]:
        return None
    return number_and_unit(raw_value(record), unit=unit or record.get("unit"))


def measured(record):
    if not current(record):
        return False
    value = raw_value(record)
    if isinstance(value, bool):
        return True
    if isinstance(value, list):
        return any(number_and_unit(v) or isinstance(v, bool) for v in value)
    if not known(value):
        return False
    if reading(record):
        return True
    # Narrative observations require a human-confirmed, current source.
    return (isinstance(value, str) and record.get("observation_confirmed") is True
            and record.get("period") == "current" and known(record.get("evidence"))
            and not re.search(r"\.(?:csv|log|png|xlsx|txt|jpg)$", value, re.I))


def object_records(item):
    raw = item.get("object_data") or {}
    records = {}
    if isinstance(raw, dict):
        for name, value in raw.items():
            records[str(name)] = value if isinstance(value, dict) else {"data": value}
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name") or entry.get("object")
            if name:
                key = str(name)
                if key in records:
                    # Do not silently choose the last round for the same object.
                    entry = {"valid": False, "data": [records[key].get("data"), entry.get("data")]}
                records[key] = entry
    shared = {k:item[k] for k in ("target_version", "period", "evidence_kind") if k in item}
    if shared:
        records = {name: {**shared, **record} for name, record in records.items()}
    return records


def item_scope(item):
    # A common target is checked against each object's own observed version.
    return {k:v for k,v in item.items() if k != "target_version"}


def has_measured_data(item):
    records = object_records(item)
    if records:
        return current(item_scope(item)) and any(measured(r) for r in records.values())
    return measured(item)


def resolved_status(item):
    explicit = item.get("status", "")
    if explicit in {"阻塞", "部分完成", "待确认", "未执行"}:
        return explicit
    if has_measured_data(item):
        return "已执行"
    if exclusion(item) or any(exclusion(r) for r in object_records(item).values()):
        return "待确认"
    if explicit or (filled(item.get("data")) and item["data"] not in ("未执行", "暂无数据", "未采集")
                    and not isinstance(item["data"], (dict, list))):
        return "待确认"
    return "未执行"


def consistent_with_expected(item, record, verdict):
    expected = item.get("expected")
    if not known(expected) or item.get("expected_confirmed", True) is not True:
        return False
    if not measured(record):
        return False
    actual = raw_value(record)
    if isinstance(expected, bool) or isinstance(actual, bool):
        return isinstance(expected, bool) and isinstance(actual, bool) and (expected == actual) == verdict
    limit = number_and_unit(expected, LIMIT, item.get("expected_unit"))
    value = reading(record)
    if limit and not value:
        return False
    if limit and value:
        threshold, unit, label, op = limit
        amount, actual_unit, actual_label, _ = value
        if unit == "次" and not actual_unit and isinstance(actual, (float, int)):
            actual_unit = "次"
        if unit != actual_unit:
            return False
        if label and actual_label and label != actual_label and {label, actual_label} != {"记录数", "有效次数"}:
            return False
        return COMPARATORS[OPERATORS.get(op, "==")](amount, threshold) == verdict
    # Complex/qualitative comparisons cannot be inferred by matching keywords.
    return (item.get("expected_confirmed") is True and item.get("comparison_confirmed") is True
            and known(item.get("comparison_note")) and known(record.get("evidence")))


def decision(item):
    status = resolved_status(item)
    supplied = str(item.get("conclusion") or "").strip().rstrip("。.!！")
    if status != "已执行" or item.get("conclusion_confirmed", True) is not True:
        return status, "待确认" if supplied or status == "部分完成" else f"{status}，不写结论"
    match = re.fullmatch(rf"({FAIL_WORDS}|{PASS_WORDS})(?:[（(][^()（）]+[）)])?", supplied)
    if not match:
        return status, "待确认"
    passed = bool(re.fullmatch(PASS_WORDS, match[1]))
    records = object_records(item)
    if records:
        if item.get("_objects") and set(records) != set(item["_objects"]):
            return status, "待确认"
        values = list(records.values())
        if any(r.get("status") == "部分完成" for r in values):
            return status, "待确认"
    else:
        values = [item]
    if not all(consistent_with_expected(item, record, passed) for record in values):
        return status, "待确认"
    return status, "通过" if passed else "不通过"


def resolved_overall_summary(plan, decisions):
    counts = Counter(verdict if verdict in ("通过", "不通过") else
                     "待确认" if status == "已执行" else status for status, verdict in decisions)
    lines = []
    if counts["通过"] + counts["不通过"]:
        lines.append(f"通过 {counts['通过']} 项，不通过 {counts['不通过']} 项。")
    else:
        lines.append("待确认")
    # Only carry over specific measurements, never unclassified free-form verdicts.
    text = (plan.get("overall") or {}).get("summary")
    for clause in re.split(r"[。；，,;\n]+", split_verdict_observations(text)[1]):
        if re.fullmatch(rf"(?:平均|最小|最大|累计|通过串口读取)?(?:耗时|有效次数|响应时间|延迟|误差|帧数)?\s*{NUMBER}\s*{UNIT}?", clause.strip()):
            lines.append(clause.strip() + "。")
    return lines[0] + ("\n" + "".join(lines[1:]) if lines[1:] else ""), counts


def is_comparison_report(plan):
    return (plan.get("report_type") or "").strip().startswith(("多产品", "多对象对比"))


def parse_objects(plan):
    raw = plan.get("objects") or ""
    parts = raw if isinstance(raw, list) else re.split(r"[、,，/]", raw)
    return list(dict.fromkeys(str(part).strip() for part in parts if str(part).strip()))


def ranking_chain(ranking, names):
    if len(names) < 2 or not isinstance(ranking, str):
        return [], []
    alternatives = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    chain = ranking.strip().rstrip("。.!！")
    pattern = rf"(?:{alternatives})(?:\s*(?:{RANK_RELATION})\s*(?:{alternatives}))+"
    if not re.fullmatch(pattern, chain):
        return [], []
    tokens = re.split(rf"\s*({RANK_RELATION})\s*", chain)
    participants, relations = tokens[::2], tokens[1::2]
    if len(set(participants)) != len(participants) or any(p not in names for p in participants):
        return [], []
    return participants, relations


def ranking_supported(plan, item, participants, relations):
    direction = item.get("better", plan.get("better"))
    if (not has_measured_data(item) or direction not in ("higher", "lower")
            or item.get("comparison_confirmed", plan.get("comparison_confirmed", True)) is not True):
        return False
    records = object_records(item)
    values = [records.get(name, {}) for name in participants]
    if not all(measured(record) and record.get("status") != "部分完成" for record in values):
        return False
    for key in ("round", "window", "method", "version_group", "condition", "metric"):
        shared = item.get(key, plan.get(key))
        fields = [record.get(key, shared) for record in values]
        if any(f is not None and not known(f) for f in fields):
            return False
        if any(f != fields[0] for f in fields) or (shared is not None and shared != fields[0]):
            return False
    samples = [reading(record) for record in values]
    if not all(samples) or len({(sample[1], sample[2]) for sample in samples}) != 1:
        return False
    order = {"优于": 1, "劣于": -1, "等于": 0, "相当于": 0,
             ">": 1, "＞": 1, "<": -1, "＜": -1, "=": 0, "＝": 0}
    signs = [order[relation] for relation in relations]
    if 1 in signs and -1 in signs:
        return False
    for a, b, sign in zip(samples, samples[1:], signs):
        observed = (a[0] > b[0]) - (a[0] < b[0])
        if observed * (1 if direction == "higher" else -1) != sign:
            return False
    return True


def comparison_methods_disagree(description, names):
    if len(names) < 2:
        return False
    alternatives = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    assigned = re.findall(
        rf"(?:^|[，,。；;、\n])\s*({alternatives})\s*(?:使用|采用|取|用)\s*([^，,。；;、\n]+)", description,
    )
    methods = {}
    for name, value in assigned:
        statistics = METHOD_NAMES.findall(value.casefold().replace("平均值", "均值"))
        if statistics:
            methods.setdefault(name, set()).update(statistics)
    return len({frozenset(statistics) for statistics in methods.values()}) > 1


def comparison_condition(plan):
    env = ((plan.get("overview") or {}).get("environment") or {})
    value = (env.get("对比条件") or "").strip()
    if known(value):
        return value
    return "待确认" if is_comparison_report(plan) else "不适用"


def comparison_conclusion(plan):
    value_method = (plan.get("value_method") or "").strip()
    unified = plan.get("value_method_unified")
    names = parse_objects(plan)
    if (unified is False or any(marker in value_method for marker in INCOMPARABLE_MARKERS)
            or comparison_methods_disagree(value_method, names)):
        return INCOMPARABLE_CONCLUSION
    if not known(value_method) or comparison_condition(plan) == "待确认":
        return "待确认"
    if unified is not True:
        return "待确认"
    ranking = (plan.get("overall") or {}).get("comparison")
    participants, relations = ranking_chain(ranking, names)
    candidates = scoped_items(plan)
    target = (plan.get("overall") or {}).get("comparison_item")
    if target:
        candidates = [item for item in candidates if item.get("name") == target]
    if not participants or len(candidates) != 1 or not ranking_supported(plan, candidates[0], participants, relations):
        return "待确认"
    ranked = [name for name in names if name in participants]
    missing = [name for name in names if name not in participants]
    ranking = ranking.strip().rstrip("。.!！") + "。"
    ranking += f"本轮对比对象：{'、'.join(ranked)}。"
    if missing:
        ranking += f"未纳入对比的对象：{'、'.join(missing)}。"
    return ranking


def scoped_items(plan):
    defaults = {key: plan[key] for key in ("target_version", "period", "evidence_kind", "conclusion_confirmed") if key in plan}
    return [{**defaults, **item} for item in plan.get("confirmed_items") or []]


def display_measurement(record):
    data = record.get("data")
    reason = exclusion(record)
    if isinstance(data, dict):
        reason = reason or exclusion(data)
        value = data.get("value", data.get("reading"))
        if value is not None:
            data = f"{value} {data.get('unit') or record.get('unit') or ''}".strip()
    elif record.get("unit"):
        number = number_and_unit(data)
        if number and not number[1]:
            data = f"{data} {record['unit']}"
    text = str(data) if filled(data) else "待确认"
    return f"{text}（{reason}，不计入本轮）" if reason else text


def format_object_section(item, field, fallback):
    records = object_records(item)
    lines = []
    if filled(item.get(field)):
        lines.append(display_measurement(item) if field == "data" else str(item.get(field)))
    for name, record in records.items():
        value = record.get(field)
        if filled(value):
            lines.append(f"{name}：{display_measurement(record) if field == 'data' else value}")
        elif field == "data":
            lines.append(f"{name}：待确认")
    if lines:
        return "\n".join(lines)
    return str(item[field]) if item.get(field) else placeholder(fallback)


def split_verdict_observations(value):
    if not filled(value):
        return False, ""
    text = str(value).strip()
    parts = re.split(r"([，,。；;\n]+)", text)
    observations = []
    has_verdict = False
    for i in range(0, len(parts), 2):
        clause = parts[i].strip()
        verdict = RESULT_VERDICT_RE.fullmatch(clause)
        if verdict:
            has_verdict = True
            clause = (verdict[1] or verdict[2] or "").strip()
        if re.search(r"优于|劣于|不通过|未通过|通过(?!串口)|达标|合格|验收通过|失败(?!次数)|符合预期", clause):
            has_verdict = True
            continue
        if clause:
            separator = parts[i + 1] if i + 1 < len(parts) else ""
            observations.append(clause + separator)
    return has_verdict, "".join(observations).rstrip("，,；;\n")


def result_observation(value):
    return split_verdict_observations(value)[1]


def cover_note(items):
    if any(has_measured_data(item) for item in items):
        return "本报告已写入确认后的测试项、测试方法及已有实测结果。缺项保持待确认或未执行。"
    return "本报告已写入确认后的测试项、概述和测试方法。实测数据、截图日志、测试结果和结论待实测后填写。"


def build_document(plan):
    api = docx()
    doc = api["Document"](TEMPLATE)
    doc._body.clear_content()

    module = plan.get("module") or "模块"
    special = plan.get("special_name") or "专项测试"
    items = scoped_items(plan)
    comparison = is_comparison_report(plan)
    objects = parse_objects(plan) if comparison else []
    if comparison:
        items = [dict(item, _objects=objects) for item in items]
    decisions = [decision(item) for item in items]
    summary, counts = resolved_overall_summary(plan, decisions)
    registered_objects = plan.get("objects") or module
    if isinstance(registered_objects, list):
        registered_objects = "、".join(str(name) for name in registered_objects)
    add_paragraph(
        doc,
        f"软件测试报告 — {module}{special}",
        size=22,
        bold=True,
        space_before=0,
        space_after=10,
        color=NAVY,
        center=True,
    )
    add_paragraph(
        doc,
        cover_note(items),
        size=10.5,
        space_before=0,
        space_after=12,
        center=True,
    )

    add_heading_styled(doc, "0. 报告登记", 1)
    add_kv_table(
        doc,
        [
            ("项目名称", plan.get("project_name") or "待确认"),
            ("专项名称", special),
            ("报告类型", plan.get("report_type") or "单对象专项"),
            ("被测对象", registered_objects),
            ("型号与版本", plan.get("versions") or "待确认"),
            ("测试日期及场地", plan.get("date_place") or "待确认"),
            ("测试负责人", plan.get("owner") or "待确认"),
            ("预期依据", plan.get("expected_basis") or "待确认"),
            ("取值方式", plan.get("value_method") or "待确认"),
            ("编写日期", plan.get("write_date") or "待确认"),
        ],
    )

    overview = plan.get("overview") or {}
    env = overview.get("environment") or {}
    add_heading_styled(doc, "1. 测试概述", 1)
    add_heading_styled(doc, "1.1 测试目的", 2)
    add_paragraph(doc, overview.get("purpose") or placeholder("测试目的待确认"))
    add_heading_styled(doc, "1.2 测试环境", 2)
    add_table(
        doc,
        ["项目", "说明"],
        [
            ["测试场景", env.get("测试场景") or "待确认"],
            ["测试设备", env.get("测试设备") or "待确认"],
            ["对比条件", comparison_condition(plan)],
            ["型号与版本", env.get("型号与版本") or plan.get("versions") or "待确认"],
            ["测试日期及房间", env.get("测试日期及房间") or plan.get("date_place") or "待确认"],
        ],
    )
    add_heading_styled(doc, "1.3 测试范围与优先级", 2)
    add_paragraph(doc, overview.get("scope") or placeholder("测试范围待确认"))
    pending = plan.get("pending_items") or []
    if pending:
        add_paragraph(doc, "待确认测试项（未编写测试方法）：", bold=True)
        add_table(
            doc,
            ["测试项", "测试目的", "关注指标", "状态"],
            [
                [
                    item.get("name") or "",
                    item.get("purpose") or "",
                    item.get("metrics") or "",
                    item.get("status") or "待确认",
                ]
                for item in pending
            ],
        )
    add_heading_styled(doc, "1.4 测试准备：坐标、安装与读取链路", 2)
    add_paragraph(doc, overview.get("preparation") or placeholder("测试准备待确认"))
    if comparison:
        preparation = overview.get("object_preparation") or {}
        columns = objects or ["待确认对象"]
        add_table(
            doc,
            ["准备记录项目", *columns],
            [[field, *((preparation.get(name) or {}).get(field) or "待确认" for name in columns)]
             for field in PREPARATION_FIELDS],
        )
    add_heading_styled(doc, "1.5 数据记录与评定原则", 2)
    add_paragraph(doc, overview.get("principles") or placeholder("评定原则待确认"))

    for index, item in enumerate(items, start=1):
        chapter = index + 1
        status, verdict = decisions[index - 1]
        add_heading_styled(doc, f"{chapter}. 测试项{index}：{item.get('name') or '未命名测试项'}", 1)
        add_heading_styled(doc, f"{chapter}.1 测试目的", 2)
        add_paragraph(doc, item.get("purpose") or placeholder("测试目的待确认"))
        add_heading_styled(doc, f"{chapter}.2 测试方法", 2)

        def sentence(label, value):
            text = str(value if filled(value) else "待确认").rstrip("。.")
            add_paragraph(doc, f"{label}：{text}。")

        sentence("优先级", item.get("priority"))
        add_paragraph(doc, f"执行状态：{status}。")
        sentence("前置条件", item.get("preconditions"))
        sentence("采集窗口", item.get("window"))
        sentence("预期结果 / 评定依据", item.get("expected"))
        sentence("记录指标", item.get("record") or item.get("metrics"))
        add_paragraph(doc, "测试步骤：")
        steps = item.get("steps") or ["待确认"]
        for step_no, step in enumerate(steps, start=1):
            add_paragraph(doc, f"{step_no}. {step}")
        add_heading_styled(doc, f"{chapter}.3 实测数据", 2)
        records = object_records(item)
        condition = item.get("condition") or "待确认"
        if comparison:
            columns = list(dict.fromkeys([*objects, *records])) or ["待确认对象"]
            if filled(item.get("data")):
                add_paragraph(doc, f"汇总记录：{display_measurement(item)}")
            measurements = [display_measurement(records.get(name, {})) for name in columns]
            add_table(
                doc,
                ["工况编号及条件", *(f"{name}实测" for name in columns)],
                [[condition, *(value if filled(value) else "待确认" for value in measurements)]],
            )
        else:
            add_table(
                doc,
                ["工况编号及条件", "次数/时长", "实测记录", "证据索引"],
                [[condition, item.get("duration") or "待确认",
                  format_object_section(item, "data", "待实测后填写。不以单点代替全程。"),
                  item.get("evidence") or "待确认"]],
            )
        add_heading_styled(doc, f"{chapter}.4 实测截图日志", 2)
        add_paragraph(doc, format_object_section(item, "evidence", "待实测后填写证据位置。"))
        add_heading_styled(doc, f"{chapter}.5 测试结果", 2)
        observation = result_observation(item.get("result"))
        if not observation and not records and measured(item):
            observation = display_measurement(item)
        observations = [observation]
        for name, record in records.items():
            observation = result_observation(record.get("result"))
            if not observation and filled(record.get("data")):
                observation = display_measurement(record)
            if observation:
                observations.append(f"{name}：{observation}")
        add_table(
            doc,
            ["验证项", "预期结果/评定依据", "实测结果", "对照说明"],
            [[item.get("name") or "待确认", item["expected"] if filled(item.get("expected")) else "待确认",
              "\n".join(filter(None, observations)) or "待确认", result_observation(item.get("comparison_note")) or "待确认"]],
        )
        add_heading_styled(doc, f"{chapter}.6 结论", 2)
        add_paragraph(doc, verdict)
        if verdict == "待确认" and filled(item.get("conclusion")):
            if item.get("conclusion_confirmed") is False:
                reason = "拟写结论尚未确认"
            elif status != "已执行":
                reason = "缺少本轮有效执行依据"
            elif not known(item.get("expected")) or item.get("expected_confirmed") is False:
                reason = "缺少已确认的判据"
            else:
                reason = "请核对对象覆盖、实测值、单位与判据，拟写结论未获验证"
            add_paragraph(doc, f"复核原因：{reason}。")

    conclusion_no = len(items) + 2
    add_heading_styled(doc, f"{conclusion_no}. 总体结论与建议", 1)
    add_heading_styled(doc, f"{conclusion_no}.1 测试结论汇总", 2)
    overall = plan.get("overall") or {}
    add_paragraph(doc, summary)
    details = [f"已确认范围 {len(items)} 项"]
    details += [f"{name} {counts[name]} 项" for name in ("未执行", "阻塞", "部分完成", "待确认") if counts[name]]
    if pending:
        details.append(f"范围外待确认 {len(pending)} 项")
    if len(details) > 1:
        add_paragraph(doc, "草稿 · " + "，".join(details) + "。")
    else:
        add_paragraph(doc, details[0] + "。")
    unresolved = [item.get("name") or str(i) for i, (item, (_, v)) in enumerate(zip(items, decisions), 1)
                  if v == "待确认"]
    if unresolved:
        add_paragraph(doc, "待复核项目（核对本轮实测、判据与拟写结论）：" + "、".join(unresolved))
    add_table(
        doc,
        ["序号", "测试项", "优先级", "执行状态", "测试结论"],
        [
            [
                str(i),
                item.get("name") or "",
                item.get("priority") or "待确认",
                *decisions[i - 1],
            ]
            for i, item in enumerate(items, start=1)
        ]
        or [["-", "无已确认测试项", "-", "未执行", "未执行，不写结论"]],
    )
    comparison_text = comparison_conclusion(plan) if comparison else None
    if comparison_text:
        add_heading_styled(doc, f"{conclusion_no}.2 对比结论", 2)
        add_paragraph(doc, comparison_text)
    add_heading_styled(doc, f"{conclusion_no}.{3 if comparison else 2} 后续建议", 2)
    if suggestions := result_observation(overall.get("suggestions")):
        add_paragraph(doc, suggestions)
    elif pending:
        add_paragraph(doc, "先确认待确认测试项，再补充对应测试方法。实测完成前不写结论。")
    else:
        add_paragraph(doc, "按已确认测试方法执行专项测试，实测完成前不写结论。")
    if comparison_text == INCOMPARABLE_CONCLUSION:
        add_paragraph(doc, "下一轮统一采集入口、取值阶段、真值量取和统计口径后，再开展对比。")

    appendix_no = conclusion_no + 1
    add_heading_styled(doc, f"{appendix_no}. 附录", 1)
    add_heading_styled(doc, f"{appendix_no}.1 测试资源与逐次记录", 2)
    add_paragraph(doc, placeholder("待补充用例、日志、截图和统计表位置。"))
    add_heading_styled(doc, f"{appendix_no}.2 测量方法与术语说明", 2)
    add_paragraph(doc, placeholder("待补充本专项实际使用的误差、分位数、跳变和有效次数定义。"))
    add_heading_styled(doc, f"{appendix_no}.3 执行流程及比较规则", 2)
    add_paragraph(doc, placeholder("待补充采集顺序、复测轮次和取值方式。"))
    return doc


def default_output(plan, project_dir):
    module = plan.get("module") or "模块"
    special = plan.get("special_name") or "专项测试"
    return Path(project_dir) / f"软件测试报告 — {module}{special}.docx"


def candidate_outputs(path):
    path = Path(path)
    yield path
    index = 2
    while True:
        yield path.with_name(f"{path.stem} ({index}){path.suffix}")
        index += 1


def save_exclusive(doc, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for candidate in candidate_outputs(path):
        try:
            fd = os.open(str(candidate), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        os.close(fd)
        try:
            doc.save(candidate)
            saved = docx()["Document"](candidate)
            def extracted(document):
                return ([p.text for p in document.paragraphs],
                        [[c.text for row in t.rows for c in row.cells] for t in document.tables])
            if extracted(doc) != extracted(saved):
                raise ValueError("报告回读不一致，停止交付，请复核输入与模板")
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
    raise RuntimeError("unable to allocate report output path")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    output = save_exclusive(
        build_document(plan),
        args.output or default_output(plan, args.project_dir),
    )
    print(output)


if __name__ == "__main__":
    main()
