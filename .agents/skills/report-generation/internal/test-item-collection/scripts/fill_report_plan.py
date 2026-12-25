"""Fill a specialized-test report with confirmed items and test methods."""
import argparse
import hashlib
import operator
from collections import Counter
from decimal import Decimal
import json
import os
import re
from pathlib import Path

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
UNIT = r"(?:fps|ms|[μµu]s|s|mm|cm|m|km|kg|g|m/s|mm/s|Hz|kHz|℃|°C|°|%|次|个|秒|毫秒|分钟|帧|条|件|V|A|N|dB)"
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
    if record.get("event") and record["event"] not in ("完整", "重测", "正常"):
        return str(record["event"])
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


def inherit_scope(parent, child):
    """A more specific measurement may narrow, never expand, confirmed scope."""
    row = {**parent, **child}
    for key, normal in (("period", "current"), ("evidence_kind", "hardware"),
                        ("valid", True), ("comparable", True)):
        if parent.get(key, normal) != normal:
            row[key] = parent[key]
    if parent.get("event") not in (None, "", "完整", "重测", "正常"):
        row["event"] = parent["event"]
    if parent.get("status") not in (None, "", "已执行"):
        row["status"] = parent["status"]
    if parent.get("group") in ("H", "highest", "独立最高档"):
        row["comparable"] = False
    if parent.get("target_version") is not None:
        row["target_version"] = parent["target_version"]
    for key in ("results_confirmed", "expected_confirmed", "conclusion_confirmed", "comparison_confirmed"):
        if parent.get(key) is False:
            row[key] = False
    return row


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
                    prev = records[key]
                    entry = {"valid": False, "duplicates": [*prev.get("duplicates", [prev]), entry]}
                records[key] = entry
    shared = {k:item[k] for k in ("target_version", "period", "evidence_kind", "unit", "event", "valid") if k in item}
    for name, record in records.items():
        records[name] = inherit_scope(shared, record)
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
        records = object_records(item)
        if records and any(not measured(records.get(name, {})) or records.get(name,{}).get("status")=="部分完成"
                           for name in (item.get("_objects") or records)):
            return "部分完成"
        return "已执行"
    if exclusion(item) or any(exclusion(r) for r in object_records(item).values()):
        return "待确认"
    if explicit or (filled(item.get("data")) and item["data"] not in ("未执行", "暂无数据", "未采集")
                    and not isinstance(item["data"], (dict, list))):
        return "待确认"
    return "未执行"


def consistent_with_expected(item, record, verdict):
    expected = item.get("expected")
    if not known(expected) or item.get("expected_confirmed") is not True:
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
    if status != "已执行" or item.get("conclusion_confirmed") is not True:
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
    return (len(parse_objects(plan)) > 1 or
            (plan.get("report_type") or "").strip().startswith(("多产品", "多对象对比")))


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
    if (item.get("results_confirmed") is not True or item.get("status") == "部分完成"
            or not has_measured_data(item) or direction not in ("higher", "lower")
            or item.get("comparison_confirmed", plan.get("comparison_confirmed")) is not True):
        return False
    records = object_records(item)
    values = [records.get(name, {}) for name in participants]
    if not all(measured(record) and record.get("status") != "部分完成" and record.get("comparable") is not False for record in values):
        return False
    for key in ("round", "window", "method", "version_group", "condition", "metric", "group"):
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
    if not known(value_method) or not known(comparison_condition(plan)):
        return "待确认"
    if unified is not True:
        return "待确认"
    ranking = (plan.get("overall") or {}).get("comparison")
    participants, relations = ranking_chain(ranking, names)
    candidates = scoped_items(plan)
    target = (plan.get("overall") or {}).get("comparison_item")
    if target:
        candidates = [item for item in candidates if item.get("name") == target]
    if not participants or len(candidates) != 1:
        return "待确认"
    item = candidates[0]
    rows = [row for _, group in grouped(item) for row in group]
    for key in ("condition", "round", "group"):
        selected = (plan.get("overall") or {}).get("comparison_" + key)
        if selected is not None:
            rows = [r for r in rows if r.get(key) == selected]
    if len(rows) != 1 or rows[0].get("comparable") is False or rows[0].get("group") in ("highest", "H", "独立最高档"):
        return "待确认"
    if not ranking_supported(plan, rows[0], participants, relations):
        return "待确认"
    ranked = [name for name in names if name in participants]
    missing = [name for name in names if name not in participants]
    ranking = ranking.strip().rstrip("。.!！") + "。"
    ranking += f"本轮对比对象：{'、'.join(ranked)}。"
    if missing:
        ranking += f"未纳入对比的对象：{'、'.join(missing)}。"
    return ranking


def scoped_items(plan):
    defaults = {key: plan[key] for key in ("target_version", "period", "evidence_kind", "conclusion_confirmed", "expected_confirmed", "results_confirmed", "comparison_confirmed") if key in plan}
    return [inherit_scope(defaults, item) for item in plan.get("confirmed_items") or []]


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


def preflight(plan):
    """Read-only preparation. Report gaps even when conditions are not yet enumerable."""
    gaps, seconds = [], 0
    if not plan.get("confirmed_items"):
        gaps.append("尚未确认测试项")
    if not plan.get("requirements"):
        gaps.append("需求来源与覆盖清单待补充")
    if not plan.get("workload"):
        gaps.append("工况数、轮次和单轮时长待确认，暂不能估算采集下限")
    if not plan.get("resources"):
        gaps.append("设备、工装和现场资源待确认")
    for row in plan.get("requirements", []):
        if row.get("coverage") not in ("已覆盖", "不适用") or not known(row.get("basis")):
            gaps.append(f"{row.get('source', '来源待确认')}：{row.get('requirement','条款待确认')} 缺覆盖或依据")
    for item in scoped_items(plan):
        for key in ("name", "purpose", "priority", "preconditions", "window", "steps", "expected", "metrics"):
            value = item.get(key) or (item.get("record") if key == "metrics" else None)
            if not filled(value):
                gaps.append(f"{item.get('name', '测试项')} 缺 {key}")
        if item.get("requires_focus_adjustment") and item.get("fixed_focus"):
            gaps.append(f"{item['name']} 固焦对象不适用调焦步骤，请按对象拆分")
    for group in plan.get("workload", []):
        modes, repeats, duration = (group[k] for k in ("modes", "repeats", "seconds"))
        if (not all(type(x) is int and x>0 for x in (modes,repeats))
                or type(duration) not in (int,float) or not 0 < duration < float("inf")):
            raise ValueError("工况数、轮次与时长必须为正")
        if "frames" in group:
            if (type(group["frames"]) is not int or group["frames"] <= 0
                    or type(group.get("fps")) not in (int,float) or not 0 < group["fps"] < float("inf")):
                raise ValueError("最低样本量与帧率必须为正")
            minimum = group["frames"] / group["fps"]
            if minimum > duration:
                gaps.append(f"{group.get('name','工况')} 窗口不足，每轮至少 {minimum:g} 秒")
            duration = max(minimum, duration)
        seconds += modes * repeats * duration
    coverage_note = coverage(plan, preview=True)
    if "范围待确认" in coverage_note:
        gaps.append("抽测范围待确认，请先说明未覆盖的工况")
    return {"items": len(plan.get("confirmed_items", [])), "gaps": gaps,
            "minimum_seconds": seconds if plan.get("workload") else None,
            "resources": plan.get("resources", "待确认"), "coverage": coverage_note}


def coverage(plan, preview=False):
    c = plan.get("coverage")
    if not c:
        return ""
    total, sampled = c["modes"], c["sampled"]
    counts = c["attempts"]
    if not counts or not all(type(x) is int and x >= 0 for x in [total, sampled, *counts.values()]):
        raise ValueError("档数和各类尝试次数须为非负整数")
    if sampled > total or sampled > sum(counts.values()) or (not sampled and sum(counts.values())):
        raise ValueError("抽测档数与核对档数或尝试次数冲突")
    unconfirmed = sampled < total and c.get("scope_confirmed") is not True
    if unconfirmed and not preview:
        raise ValueError("抽测范围待确认，请先说明未覆盖的工况")
    prefix = "抽测范围待确认。" if unconfirmed else ""
    return (prefix + f"核对 {total} 档，开流 {sampled} 档，其余 {total-sampled} 档未开流。"
            f"开流 {sum(counts.values())} 次，其中" +
            "，".join(f"{k} {v} 次" for k,v in counts.items()) + "。")


def round_records(case):
    # Legacy lists may contain every device several times with explicit round IDs.
    entries = case.get("object_data")
    if "rounds" in case:
        if filled(entries) or filled(case.get("data")):
            raise ValueError("工况同时提供汇总读数与 rounds，请将实测值归入对应轮次")
        return case["rounds"]
    if isinstance(entries, list) and entries and all(isinstance(e, dict) and known(e.get("round")) for e in entries):
        by_round = {}
        for entry in entries:
            by_round.setdefault(str(entry["round"]), []).append(entry)
        if len(by_round) > 1:
            return [dict(round=group[0]["round"], object_data=group) for group in by_round.values()]
    return [case]


def grouped(item):
    """One group per planned condition. Never propagate data between rounds."""
    conditions = item.get("conditions")
    if conditions is None:
        conditions = [item]
    elif any(filled(item.get(k)) for k in ("data", "object_data", "rounds")):
        raise ValueError("测试项同时提供读数与 conditions，请将数据归入对应工况")
    if not isinstance(conditions, list) or not conditions:
        raise ValueError("conditions 应为非空工况列表")
    groups = []
    for case in conditions:
        if not isinstance(case, dict):
            raise ValueError("工况必须是对象")
        rounds = round_records(case)
        if not isinstance(rounds, list) or not rounds:
            raise ValueError("rounds 应为非空轮次列表")
        defaults = {k:v for k,v in inherit_scope(item, case).items() if k in (
            "period","target_version","evidence_kind","version","window","method","unit","condition",
            "metric","expected","expected_unit","expected_confirmed","better","comparison_confirmed",
            "conclusion_confirmed","results_confirmed","status","_objects","comparable","group",
            "event","valid","version_group","observation_confirmed")}
        rows = []
        seen = set()
        for num, raw in enumerate(rounds,1):
            value = raw if isinstance(raw,dict) else {"data":raw}
            row = inherit_scope(defaults, value)
            if row.get("expected") != item.get("expected"):
                row["expected_confirmed"] = (known(row.get("expected")) and
                                             value.get("expected_confirmed", case.get("expected_confirmed")) is True
                                             and item.get("expected_confirmed") is not False)
            if row.get("condition") != case.get("condition", item.get("condition")):
                raise ValueError("轮次工况与所属工况不同，请拆分 conditions")
            row.pop("conditions",None)
            row.pop("rounds",None)
            if "rounds" in case:
                row.setdefault("round", num)
            ident = str(row.get("round", ""))
            if ident in seen:
                raise ValueError(f"工况 {case.get('condition')} 重复轮次 {ident}，请单列复测编号")
            seen.add(ident)
            rows.append(row)
        groups.append((case,rows))
    return groups


def verdict_for(item, rows):
    if len(rows)==1:
        return decision({**rows[0], "conclusion":item.get("conclusion")})
    state = item.get("status")
    if state in ("未执行","阻塞","部分完成","待确认"):
        return state, "待确认"
    states = [resolved_status(row) for row in rows]
    if any(s != "已执行" for s in states):
        if len(set(states))==1:
            return states[0], "待确认"
        return ("部分完成" if "已执行" in states else "待确认"), "待确认"
    outcomes = [decision({**row, "conclusion":item.get("conclusion")})[1] for row in rows]
    if len(set(outcomes)) != 1 or item.get("conclusion_confirmed") is not True:
        return "已执行", "待确认"
    return "已执行", outcomes[0]


def detail_text(value, fallback="待确认"):
    return str(value).strip() if value is not None and str(value).strip() else fallback


def measurement(record):
    if not filled(record.get("data")) and record.get("status"):
        return str(record["status"])
    return display_measurement(record)


def describe_item(item, index, objects, compare, root):
    groups = grouped(item)
    rows = [r for _, rounds in groups for r in rounds]
    name = detail_text(item.get("name"),f"测试项{index}")
    priority = detail_text(item.get("priority"))
    if priority not in ("P1","P2","P3","待确认"):
        raise ValueError(f"{name} 的优先级 {priority} 须先确认与 P1/P2/P3 的映射")
    if compare:
        for row in rows:
            if not object_records(row) and measured(row):
                row["status"] = "部分完成"
    status, verdict = verdict_for(item, rows)
    if status != "已执行":
        verdict = f"{status}，待确认" if verdict=="待确认" else verdict
    columns = list(objects)
    for row in rows:
        for key in object_records(row):
            if key not in columns:
                columns.append(key)

    tables, details, figures = [], [], []
    observations = []
    notes = []
    references = {n:[] for n in (columns if compare else [""])}
    criteria = []
    for case, rounds in groups:
        for r in rounds:
            records = object_records(r)
            if r.get("expected") != item.get("expected"):
                criteria.append(f"{detail_text(r.get('condition'))} 第{r.get('round',1)}轮 {detail_text(r.get('expected'))}")
            label = "" if len(rows)==1 else detail_text(r.get("condition"),"工况待确认") + (
                f" 第{r['round']}轮" if "round" in r else "")
            for obj, record in [("", r), *records.items()]:
                prefix = " ".join(filter(None,[label, obj]))
                prefix = prefix+"：" if prefix else ""
                if filled(record.get("evidence")):
                    bucket = obj if compare else ""
                    references.setdefault(bucket,[]).append(
                        (label+" " if label else "")+(obj+" " if obj and not compare else "")+str(record["evidence"]))
                if observation := result_observation(record.get("result")):
                    observations.append(prefix+observation)
                if note := result_observation(record.get("comparison_note")):
                    notes.append(prefix+note)
                if record.get("event") and (not obj or record["event"] != r.get("event")):
                    observations.append(prefix+str(record["event"]))
                if obj and not compare and filled(record.get("data")):
                    observations.append(prefix+measurement(record))
                if "duplicates" in record:
                    for entry in record["duplicates"]:
                        observations.append(prefix+f"轮次待核 {entry.get('round','')} {display_measurement(entry)} "
                                            + str(entry.get("evidence","")))
            if compare and not records and filled(r.get("data")):
                observations.append("缺分对象读数，本轮不做比较。")
            if compare and filled(r.get("data")):
                observations.append("汇总记录："+display_measurement(r))
    parents = [case for case, rows_in_case in groups if "rounds" in case or
               (len(rows_in_case)>1 and isinstance(case.get("object_data"), list))]
    if "conditions" in item:
        parents.insert(0, item)
    for src in parents:
        if filled(src.get("evidence")):
            prefix = str(src["condition"]) + " " if src.get("condition") else ""
            references.setdefault("",[]).append(prefix + str(src["evidence"]))
        if result_observation(src.get("result")):
            observations.append(result_observation(src["result"]))
        if result_observation(src.get("comparison_note")):
            notes.append(result_observation(src["comparison_note"]))
    for image in item.get("figures", []):
        image_path = (root / image["path"]).resolve()
        if (not image_path.is_relative_to(root) or not image_path.is_file()
                or image_path.suffix.lower() not in (".jpg",".png",".jpeg") or not known(image.get("caption"))):
            raise ValueError(f"{name} 图片须在计划目录内且有对应工况说明")
        figures.append((image_path, image["caption"]))

    # Limit the width of a printed page. Further objects/rounds get another table.
    if compare:
        if len(objects)<2:
            raise ValueError("多产品对比至少需要两个明确对象")
        for start in range(0,len(columns),4):
            batch = columns[start:start+4]
            data = []
            for r in rows:
                title = detail_text(r.get("condition"))
                if "round" in r:
                    title += f" / 第{r['round']}轮"
                rec = object_records(r)
                data.append([title, *(measurement(rec.get(k,{})) for k in batch)])
            tables.append((["工况",*batch],data))
    else:
        labels = list(dict.fromkeys(str(r.get("round",1)) for r in rows))
        for start in range(0,len(labels),3):
            batch = labels[start:start+3]
            data = []
            for case, rounds in groups:
                by_id = {str(r.get("round",1)):measurement(r) for r in rounds}
                if not set(batch).intersection(by_id):
                    continue
                title = detail_text(case.get("condition"))
                if filled(case.get("duration")):
                    title += " / "+str(case["duration"])
                later = set(labels[start + 3:]).intersection(by_id)
                stats = detail_text(case.get("statistic"),"—") if not later else "—"
                data.append([title,*(by_id.get(k,"—") for k in batch),stats])
            tables.append((["工况",*(f"第 {k} 轮" for k in batch),"统计值"],data))

    separator = "\n" if any(references.values()) else "　"
    evidence = separator.join((obj+"：" if obj else "")+("、".join(values) if values else "待补充")
                         for obj,values in references.items())
    if not compare and evidence == "待补充" and status == "已执行":
        evidence = "见本项实测表，未提供其他记录索引"
    if observations:
        details.append("观察记录："+"\n".join(observations))
    if notes:
        details.append("对照说明："+"\n".join(notes))
    details.append(f"执行状态：{status}。")
    steps = item.get("steps") or ["待确认"]
    if not isinstance(steps,list):
        raise ValueError(f"{name} 操作步骤须为列表")
    expected = detail_text(item.get("expected"))
    if criteria:
        expected += "\n" + "\n".join(criteria)
    fields = dict(item_name=name, objective=item.get("purpose"), priority=priority,
                  prerequisites=item.get("preconditions"), window=detail_text(item.get("window"))+"\n评定依据："+expected,
                  metric=item.get("record") or item.get("metrics"),
                  evidence=evidence, item_conclusion=verdict)
    return dict(fields=fields, steps=steps, tables=tables, details=details,
                summary=[str(index), name, priority, verdict], decision=(status, verdict),
                figures=figures, multiple=len(rows)>len(groups))


def check_results(record, location, confirmed=None):
    """Check nested measurements without treating names or empty columns as observations."""
    signed = record.get("results_confirmed", confirmed)
    evidence = ("data", "result", "figures", "statistic", "event", "comparison_note")
    if signed is not True and any(filled(record.get(k)) for k in evidence):
        raise ValueError(f"{location}有实测资料，先在对话确认后设置 results_confirmed")
    for key in ("conditions", "rounds", "object_data"):
        children = record.get(key) or []
        if key == "object_data" and isinstance(children, dict):
            children = children.values()
        for i, child in enumerate(children, 1):
            entry = child if isinstance(child, dict) else {"data": child}
            if entry.get("results_confirmed") is True and signed is not True:
                raise ValueError(f"{location}请在计划或分项确认 results_confirmed")
            check_results(entry, f"{location} {key} 第 {i} 条", signed)


def describe(plan, root=Path.cwd()):
    items = scoped_items(plan)
    if not items:
        raise ValueError("没有已确认测试项，请先确认范围或直接使用空模板")
    compare = is_comparison_report(plan)
    objects = parse_objects(plan)
    pending = plan.get("pending_items") or []
    overview = plan.get("overview") or {}
    environment = overview.get("environment") or {}
    overall = plan.get("overall") or {}
    n = len(items)
    scope = str(overview.get("scope") or "")
    for match in re.finditer(r"(?:共|合计|总计|已确认范围)\s*(\d+)\s*项", scope):
        if int(match[1])!=n:
            raise ValueError(f"概述 1.3 写 {match[1]} 项，确认清单为 {n} 项")
    analyzed = []
    for i, item in enumerate(items,1):
        item["_objects"] = objects if compare else []
        check_results(item, f"第 {i} 项")
        analyzed.append(describe_item(item,i,objects,compare,root.resolve()))
    summary, counts = resolved_overall_summary(plan,[it["decision"] for it in analyzed])
    if not any(has_measured_data(r) for item in items for _,rs in grouped(item) for r in rs):
        summary = "待确认"
    parts = [f"{k} {counts[k]} 项" for k in ("未执行","阻塞","部分完成","待确认") if counts[k]]
    if pending:
        parts.append(f"范围外待确认 {len(pending)} 项")
    if parts:
        summary += "\n"+"，".join(parts)+"。"
    ranking = comparison_conclusion(plan) if compare else ""
    if ranking:
        summary += "\n对比结论："+ranking
    advice = result_observation(overall.get("suggestions")) or "待确认"
    if ranking == INCOMPARABLE_CONCLUSION:
        advice += "\n下一轮统一采集入口、取值阶段、真值量取和统计口径后，再开展对比。"
    group = plan.get("report_type") or ("多产品对比专项" if compare else "单对象专项")
    if compare and group.startswith(("单产品","单对象")):
        raise ValueError("登记了多个对象，请核对报告类型及对象清单")
    if re.search(r"(?:共|合计|总计|已确认范围)\s*\d+\s*项", scope):
        scope = f"{group}，" + scope
    else:
        scope = f"{group}，共 {n} 项。" + scope
    if pending:
        scope += "\n待确认（未编写方法）："+"、".join(str(i.get("name") or "待确认") for i in pending)
    if stats := coverage(plan):
        scope += "\n"+stats
    prep = detail_text(overview.get("preparation"))
    for obj, fields in (overview.get("object_preparation") or {}).items():
        prep += "\n"+obj+"："+"，".join(f"{k} {v}" for k,v in fields.items())
    def env(k, default=None):
        return environment.get(k) if filled(environment.get(k)) else default
    principles = detail_text(overview.get("principles"))
    for key, label in (("expected_basis","判定依据"),("value_method","取值方式")):
        if known(plan.get(key)):
            principles += "\n"+label+"："+str(plan[key])
    versions = detail_text(env("型号与版本",plan.get("versions")))
    if objects:
        versions = "、".join(objects)+"，"+versions
    meta = [f"{label} {plan[k]}" for k,label in (("project_name","项目"),("owner","负责人"),("write_date","编写日期"))
            if known(plan.get(k))]
    appendix = plan.get("appendix") or {}
    data = dict(report_title=(plan.get("module") or "模块")+(plan.get("special_name") or "专项测试"),
                goal=overview.get("purpose"), scene=env("测试场景"),tools=env("测试设备"),
                controls=comparison_condition(plan), versions=versions,
                when_where=env("测试日期及房间",plan.get("date_place")), scope=scope,
                setup=prep, criteria=principles, overall=summary, follow_up=advice,
                resources="，".join([detail_text(appendix.get("resources")),*meta]),
                records=appendix.get("records"), measurement=appendix.get("measurement"), terms=appendix.get("terms"))
    return {"overview":data,"items":analyzed,"comparison":compare}


def default_output(plan, project_dir):
    module = plan.get("module") or "模块"
    special = plan.get("special_name") or "专项测试"
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", f"{module}{special}")
    return Path(project_dir) / f"软件测试报告 — {title}.docx"


def candidate_outputs(path):
    path = Path(path)
    yield path
    index = 2
    while True:
        yield path.with_name(f"{path.stem} ({index}){path.suffix}")
        index += 1


def save_exclusive(doc, path, renderer, report):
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
            saved = renderer.Document(candidate)
            renderer.verify(saved, report, doc)
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
    raise RuntimeError("unable to allocate report output path")


def load_renderer():
    import importlib.util
    path = Path(__file__).with_name("report_word.py")
    spec = importlib.util.spec_from_file_location("report_word", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def receipt(path, report):
    stat = path.stat()
    return dict(path=str(path.resolve()), modified_ns=stat.st_mtime_ns, template_version="2.0",
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                stage=[it["decision"] for it in report["items"]])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check", action="store_true", help="只读检查缺口与采集下限")
    actions.add_argument("--verify", type=Path, help="核对现有报告与确认清单")
    parser.add_argument("--sha256", help="与交接记录中的文件摘要比对")
    parser.add_argument("--receipt", action="store_true", help="返回路径、摘要、保存时间与阶段")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    try:
        if args.check:
            print(json.dumps(preflight(plan),ensure_ascii=False))
            return
        if args.sha256 and not args.verify:
            parser.error("--sha256 需配合 --verify")
        report = describe(plan,args.plan.parent)
        renderer = load_renderer()
        if args.verify:
            output = args.verify
            renderer.verify(renderer.Document(output), report, renderer.render(report))
            if args.sha256 and receipt(output,report)["sha256"]!=args.sha256.lower():
                raise ValueError("文件摘要与交接记录不一致，请核对当前版本，不推断操作人")
        else:
            output = save_exclusive(renderer.render(report), args.output or default_output(plan, args.project_dir),
                                    renderer, report)
        print(json.dumps(receipt(output,report),ensure_ascii=False) if args.receipt else output)
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
