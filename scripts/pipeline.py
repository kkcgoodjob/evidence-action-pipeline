#!/usr/bin/env python3
"""证据到行动流水线：需求 CSV / 视频 JSON 校验、评分、索引与报告骨架。

需求：
  python pipeline.py needs --input needs.csv --outdir OUT --title 主题
视频：
  python pipeline.py videos --input records.json --outdir OUT --topic 主题

口播：
  python pipeline.py spoken --input narration.json --facts facts.json --sources sources.csv --outdir OUT

可选 --exclusions exclusions.csv 合并人工排除清单；已有输出需 --force 才重建。
仅使用 Python 标准库。输入字段见 assets/ 模板。
"""

import argparse
import csv
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

NEED_VERSION = "need-v1.0:6I+6U+4R+4W-3C"
VIDEO_VERSION = "video-v1.1:0.40H+0.25R/5+0.20F/5+0.10T+0.05En"
NEED_REQUIRED = [
    "need_id", "subject", "scene_task", "workaround", "blocker", "statement",
    "evidence", "evidence_level", "claim_type", "strength", "I", "U", "R", "W", "C",
]
VIDEO_REQUIRED = [
    "title", "url", "publish_time", "like", "comment", "relevance", "repro",
    "evidence_level", "claim_type",
]
LEVELS = {"L1", "L2", "L3", "L4", "L5"}
CLAIMS = {"事实", "推断", "假设"}
VAGUE_WORDS = ["更好", "提升体验", "优化体验", "体验不好", "更方便", "更高效", "简单易用"]
CAUSAL_WORDS = ["直接翻倍", "保证爆款", "必然提升", "流量密码"]
SPOKEN_VERSION = "spoken-v1.0"
SPOKEN_FACTS_VERSION = "spoken-facts-v1.0"
SPOKEN_LOGIC_BEATS = ["hook", "empathy", "misdiagnosis", "reframe", "mechanism", "proof", "path"]
SPOKEN_LOGIC_LABELS = {
    "hook": "钩：自我指认并开缺口",
    "empathy": "共鸣：说出他说不清的难受",
    "misdiagnosis": "误判：翻转他的归因",
    "reframe": "重定义：给可自检的判断标准",
    "mechanism": "机制：讲清为什么有效",
    "proof": "证据：证明机制而非实力",
    "path": "路径：给可执行动作",
}
SPOKEN_LOGIC_REQUIRED = ["hook", "empathy", "misdiagnosis", "mechanism", "path"]
SPOKEN_CAUSAL_MARKERS = ["因为", "所以", "导致", "才会", "才可能", "是因为", "结果是", "从而", "这意味着", "问题在于"]
SPOKEN_CONTRAST_MARKERS = ["不是", "其实", "真正", "只是", "并非", "而是", "并不"]
SPOKEN_CLAIM_TYPES = {"事实", "推断", "假设"}
SPOKEN_NONCLAIM_TYPES = {"建议", "修辞"}
SPOKEN_NO_GO = ["保证提分", "保证爆款", "必然提升", "直接翻倍", "稳过", "内部原题", "百分百命中", "轻松逆袭"]
SPOKEN_STOCK_OPENERS = ["大家好", "各位好", "今天给大家", "今天我们来聊"]
SPOKEN_VAGUE_VISUALS = {"相关画面", "相关素材", "合适素材", "TBD", "待补", "待定"}


def die(message):
    raise ValueError(message)


def cell(value, limit=None):
    text = "" if value is None else str(value)
    text = text.replace("|", "／").replace("\r", " ").replace("\n", " ").strip()
    if limit and len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def read_csv(path, required):
    p = Path(path)
    if not p.is_file():
        die(f"找不到文件：{path}")
    with p.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        missing = [name for name in required if name not in fields]
        if missing:
            die(f"{path} 缺少列：{', '.join(missing)}")
        rows = [dict(row) for row in reader if any((v or "").strip() for v in row.values())]
    if not rows:
        die(f"{path} 没有有效数据行")
    return rows, fields


def read_exclusions(path):
    if not path:
        return []
    rows, _ = read_csv(path, ["object_or_claim", "reason", "revival_condition"])
    return rows


def strict_score(raw, key, object_id, allowed=(1, 3, 5)):
    try:
        value = int(float(str(raw).strip()))
    except (TypeError, ValueError):
        die(f"{object_id} 的 {key} 不是数字：{raw!r}")
    if value not in allowed:
        die(f"{object_id} 的 {key} 必须是 {'/'.join(map(str, allowed))}，实际为 {value}")
    return value


def to_number(raw, key, object_id, allow_missing=False):
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if allow_missing:
            return None
        die(f"{object_id} 缺少数值 {key}")
    if isinstance(raw, (int, float)):
        value = float(raw)
    else:
        text = str(raw).strip().replace(",", "").lower()
        multiplier = 1.0
        if text.endswith("w") or text.endswith("万"):
            multiplier, text = 10000.0, text.rstrip("w万")
        elif text.endswith("k") or text.endswith("千"):
            multiplier, text = 1000.0, text.rstrip("k千")
        try:
            value = float(text) * multiplier
        except ValueError:
            die(f"{object_id} 的 {key} 不是有效数字：{raw!r}")
    if not math.isfinite(value) or value < 0:
        die(f"{object_id} 的 {key} 必须是非负有限数")
    return value


def validate_claim(row, object_id):
    level = (row.get("evidence_level") or "").strip().upper()
    claim = (row.get("claim_type") or "").strip()
    if level not in LEVELS:
        die(f"{object_id} 的 evidence_level 必须是 L1–L5")
    if claim not in CLAIMS:
        die(f"{object_id} 的 claim_type 必须是 事实/推断/假设")
    expected = "事实" if level in {"L1", "L2"} else ("推断" if level == "L3" else "假设")
    if claim != expected:
        die(f"{object_id} 的 {level} 应映射为“{expected}”，不是“{claim}”")
    if level in {"L4", "L5"} and not (row.get("verification") or row.get("verify_method") or "").strip():
        die(f"{object_id} 是 {level} 假设，必须填写 verification/verify_method")
    return level, claim


def prepare_outputs(outdir, filenames, force):
    paths = [Path(outdir) / name for name in filenames]
    existing = [str(path) for path in paths if path.exists()]
    if existing and not force:
        die("输出已存在，拒绝覆盖；确认从规范输入重建时加 --force：" + "；".join(existing))
    Path(outdir).mkdir(parents=True, exist_ok=True)
    return paths


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def exclusion_lines(external, generated):
    lines = ["| 对象 | 被排除的说法 | 排除理由 | 复活条件 |", "|---|---|---|---|"]
    for row in external:
        lines.append(
            f"| {cell(row.get('object_id') or row.get('exclusion_id') or '-')} | "
            f"{cell(row.get('object_or_claim'))} | {cell(row.get('reason'))} | "
            f"{cell(row.get('revival_condition'))} |"
        )
    for object_id, statement, reason, revival in generated:
        lines.append(f"| {cell(object_id)} | {cell(statement)} | {cell(reason)} | {cell(revival)} |")
    if not external and not generated:
        lines.append("| - | 本次无脚本排除项；仍须人工确认候选池排除记录 | - | - |")
    return lines


def run_needs(args):
    rows, original_fields = read_csv(args.input, NEED_REQUIRED)
    external = read_exclusions(args.exclusions)
    seen = set()
    output = []
    for row in rows:
        row = dict(row)
        object_id = (row.get("need_id") or "").strip() or "?"
        if object_id in seen:
            die(f"重复 need_id：{object_id}")
        seen.add(object_id)
        for key in ("subject", "scene_task", "workaround", "blocker", "statement", "evidence"):
            if not (row.get(key) or "").strip():
                die(f"{object_id} 的 {key} 不得为空")
        level, claim = validate_claim(row, object_id)
        strength = strict_score(row.get("strength"), "strength", object_id)
        values = {key: strict_score(row.get(key), key, object_id) for key in ("I", "U", "R", "W", "C")}
        score = 6 * values["I"] + 6 * values["U"] + 4 * values["R"] + 4 * values["W"] - 3 * values["C"]
        no_go = any(values[key] == 1 for key in ("I", "U", "R", "W"))
        flags = []
        if values["C"] == 5:
            flags.append("重投入")
        if not no_go and score >= 70 and values["I"] <= 3:
            flags.append("易做但价值有限")
        if no_go:
            decision = "no-go"
        elif score >= 70 and level != "L2":
            decision = "优先"
        elif score >= 50:
            decision = "观察"
        else:
            decision = "放弃"
        if level == "L2" and score >= 70 and not no_go:
            flags.append("L2不得单独支撑优先，已降为观察")
        if level == "L2" and strength == 5:
            flags.append("L2单独支撑强度5，需补L1行为证据")
        lint = []
        if len(row["statement"].strip()) < 10:
            lint.append("陈述过短")
        lint.extend(f"空泛表述:{word}" for word in VAGUE_WORDS if word in row["statement"])
        if claim != "事实" and not (row.get("verify_method") or "").strip():
            lint.append("缺verify_method")
        row.update({
            "evidence_level": level, "S": score, "level": decision,
            "no_go": "Y" if no_go else "N", "flags": "／".join(flags),
            "lint": "／".join(lint), "formula_version": NEED_VERSION,
        })
        output.append(row)

    output.sort(key=lambda row: (1 if row["no_go"] == "Y" else 0, -row["S"]))
    active = [row for row in output if row["no_go"] == "N" and row["level"] in {"优先", "观察"}]
    generated = []
    for row in output:
        if row in active:
            continue
        if row["no_go"] == "Y":
            reason = f"价值四项至少一项为1（S={row['S']}）"
            revival = "补齐触底维度证据后重新评分"
        else:
            reason = f"S={row['S']}，低于50"
            revival = "提高价值或降低成本后重算"
        generated.append((row["need_id"], row["statement"], reason, revival))

    fields = list(original_fields)
    for extra in ("S", "level", "no_go", "flags", "lint", "formula_version"):
        if extra not in fields:
            fields.append(extra)
    scored_path, report_path = prepare_outputs(args.outdir, ["needs_scored.csv", "报告.md"], args.force)
    write_csv(scored_path, output, fields)

    lines = [f"# {args.title}", "", "## 结论", ""]
    if args.scope:
        lines += [f"**素材范围**：{args.scope}", ""]
    if args.verdict:
        lines += [args.verdict, ""]
    if not active:
        lines += ["本次无需求通过门槛，全部进入判定清单。", ""]
    headline = sorted(active, key=lambda row: (0 if row["level"] == "优先" else 1, -row["S"]))
    for index, row in enumerate(headline[:3], 1):
        lines.append(f"{index}. **{cell(row['statement'], 80)}** —— {cell(row['blocker'])}，S={row['S']}，{row['level']}")
    lines += ["", "## 需求清单", "", "| 编号 | 主体 | 需求陈述 | 卡点 | 强度 | S | 判定 | 提示 |", "|---|---|---|---|---|---|---|---|"]
    for row in active:
        lines.append(
            f"| {cell(row['need_id'])} | {cell(row['subject'], 30)} | {cell(row['statement'], 80)} | "
            f"{cell(row['blocker'])} | {row['strength']} | {row['S']} | {row['level']} | {cell(row['flags'])} |"
        )
    lines += ["", "## 反需求（人工填写）", "", "反需求是用户明确不想要的规避型真实需求，不得与判定清单混写。", ""]
    lines += ["## 判定清单", ""] + exclusion_lines(external, generated)
    weak = [row for row in active if row["claim_type"] != "事实"]
    lines += ["", "## 确认区与实验卡", "", "| 编号 | 等级/类型 | 验证方式 | 成功标准 | 失败标准 | 状态 |", "|---|---|---|---|---|---|"]
    experiment_rows = weak if weak else active
    if not experiment_rows:
        lines.append("| - | - | - | - | - | 无候选 |")
    for row in experiment_rows:
        lines.append(
            f"| {cell(row['need_id'])} | {row['evidence_level']}/{row['claim_type']} | "
            f"{cell(row.get('verify_method') or '待补')} | {cell(row.get('verify_rule') or '待补')} | "
            f"{cell(row.get('kill_rule') or '待补')} | 未执行 |"
        )
    lines += ["", f"评分口径：`{NEED_VERSION}`。完整证据、评分字段和 lint 见 `needs_scored.csv`。", ""]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"OK needs: {len(output)} 条；优先 {sum(r['level']=='优先' for r in output)} / 观察 {sum(r['level']=='观察' for r in output)} / 放弃 {sum(r['level']=='放弃' for r in output)} / no-go {sum(r['no_go']=='Y' for r in output)}")
    print(f"OK {scored_path}")
    print(f"OK {report_path}")


def days_between(raw, today):
    if not raw:
        return 365.0
    text = str(raw).replace("年", "-").replace("月", "-").replace("日", "").strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            parsed = datetime.strptime(text[:16], fmt).date()
            return float(max((today - parsed).days, 0))
        except ValueError:
            continue
    return 365.0


def run_videos(args):
    input_path = Path(args.input)
    if not input_path.is_file():
        die(f"找不到文件：{args.input}")
    with input_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    records = data.get("records", data) if isinstance(data, dict) else data
    if not isinstance(records, list) or not records:
        die("records 为空或格式不对")
    external = read_exclusions(args.exclusions)
    seen = set()
    today = date.today()
    for index, row in enumerate(records, 1):
        if not isinstance(row, dict):
            die(f"第 {index} 条记录不是对象")
        object_id = str(row.get("id") or f"V{index:02d}")
        row["id"] = object_id
        missing = [key for key in VIDEO_REQUIRED if key not in row or row.get(key) is None or (isinstance(row.get(key), str) and not row.get(key).strip())]
        if missing:
            die(f"{object_id} 缺少字段：{', '.join(missing)}")
        url = str(row["url"]).strip()
        if url in seen:
            die(f"重复视频 URL：{url}")
        seen.add(url)
        level, claim = validate_claim(row, object_id)
        row["evidence_level"], row["claim_type"] = level, claim
        like = to_number(row.get("like"), "like", object_id)
        comment = to_number(row.get("comment"), "comment", object_id)
        collect = to_number(row.get("collect"), "collect", object_id, allow_missing=True)
        relevance = to_number(row.get("relevance"), "relevance", object_id)
        repro = to_number(row.get("repro"), "repro", object_id)
        if not 1 <= relevance <= 5 or not 1 <= repro <= 5:
            die(f"{object_id} 的 relevance/repro 必须在 1–5")
        row.update(_like=like, _comment=comment, _collect=collect, _relevance=relevance, _repro=repro)
        collect_missing = collect is None
        raw = ((0.7 if collect_missing else 0.6) * math.log(like + 1)
               + 0.3 * math.log(comment + 1)
               + (0.0 if collect_missing else 0.1 * math.log(collect + 1)))
        row["_raw"] = raw
        row["_collect_missing"] = collect_missing
        row["_days"] = days_between(row.get("publish_time"), today)

    max_raw = max(row["_raw"] for row in records)
    for row in records:
        object_id = row["id"]
        like, comment = row["_like"], row["_comment"]
        collect = 0.0 if row["_collect_missing"] else row["_collect"]
        heat = row["_raw"] / max_raw if max_raw > 0 else 0.0
        fresh = math.exp(-row["_days"] / 60.0)
        engagement = (comment + collect) / like if like else 0.0
        en = min(engagement / 0.02, 1.0)
        score = 10 * (0.40 * heat + 0.25 * row["_relevance"] / 5 + 0.20 * row["_repro"] / 5 + 0.10 * fresh + 0.05 * en)
        flags = []
        if row["_collect_missing"]:
            flags.append("收藏未取到：0.1权重转给like")
        if row["_days"] == 365.0:
            flags.append("发布日期未知/无法解析，新鲜度按365天")
        if row["claim_type"] != "事实" and not (row.get("verification") or "").strip():
            flags.append("弱证据缺verification")
        borrow_text = str(row.get("borrow") or "")
        flags.extend(f"效果承诺待证:{word}" for word in CAUSAL_WORDS if word in borrow_text)
        if row["_relevance"] == 1:
            decision = "no-go"
            flags.append("主题相关性触底")
        elif row["_repro"] < 3:
            decision = "reference-only"
            flags.append("F<3，仅参考不做模板")
        elif row["evidence_level"] == "L2":
            decision = "reference-only"
            flags.append("L2不得直接复刻")
        else:
            decision = "candidate"
        row.update(_heat=heat, _fresh=fresh, _engagement=engagement, _en=en, _score=score,
                   _decision=decision, _flags=flags)

    output = []
    for index, row in enumerate(records, 1):
        output.append({
            "序号": row["id"] or f"{index:02d}", "标题": row.get("title", ""), "账号": row.get("author", ""),
            "链接": row["url"], "发布时间": row.get("publish_time", ""), "点赞": row.get("like", ""),
            "评论": row.get("comment", ""), "收藏": "" if row["_collect_missing"] else row.get("collect", ""),
            "收藏状态": "未取到" if row["_collect_missing"] else "已取到", "时长秒": row.get("duration", ""),
            "类型": row.get("type", ""), "核心主张": row.get("core", ""), "内容架构": row.get("structure", ""),
            "剪辑技法": row.get("editing", ""), "关键词文案": row.get("keywords", ""), "话题标签": row.get("hashtags", ""),
            "色彩": row.get("color", ""), "空间构图": row.get("space", ""), "声音": row.get("audio", ""),
            "字幕包装": row.get("subtitle", ""), "钩子": row.get("hook", ""), "收束": row.get("cta", ""),
            "主题相关性R": row["_relevance"], "复现度F": row["_repro"], "借鉴价值": row.get("borrow", ""),
            "证据等级": row["evidence_level"], "命题类型": row["claim_type"], "热度raw": round(row["_raw"], 5),
            "H": round(row["_heat"], 5), "新鲜度T": round(row["_fresh"], 5),
            "互动率E": round(row["_engagement"], 7), "互动标准化En": round(row["_en"], 5),
            "Score": round(row["_score"], 3), "判定": row["_decision"], "风险提示": "／".join(row["_flags"]),
            "公式版本": VIDEO_VERSION, "验证方式": row.get("verification", ""), "备注": row.get("note", ""),
        })
    index_path, report_path = prepare_outputs(args.outdir, ["index.csv", "报告.md"], args.force)
    write_csv(index_path, output, list(output[0].keys()))

    ranked = sorted(records, key=lambda row: -row["_score"])
    candidates = [row for row in records if row["_decision"] == "candidate"]
    quota = [
        ("候选总数6–8", len(candidates), 6 <= len(candidates) <= 8),
        ("头部H≥0.8至少2", sum(row["_heat"] >= 0.8 for row in candidates), sum(row["_heat"] >= 0.8 for row in candidates) >= 2),
        ("中腰部0.3≤H<0.8至少2", sum(0.3 <= row["_heat"] < 0.8 for row in candidates), sum(0.3 <= row["_heat"] < 0.8 for row in candidates) >= 2),
        ("近30天至少1", sum(row["_days"] <= 30 for row in candidates), sum(row["_days"] <= 30 for row in candidates) >= 1),
        ("高复现F≥4至少2", sum(row["_repro"] >= 4 for row in candidates), sum(row["_repro"] >= 4 for row in candidates) >= 2),
    ]
    lines = [f"# {args.topic} 抖音公开样本分析报告", "", "## 立项卡", "",
             f"- 检索/重建日期：{today.isoformat()}", f"- 输入样本：{len(records)} 条；候选：{len(candidates)} 条",
             f"- 评分口径：`{VIDEO_VERSION}`；H 仅在本批可比", "", "## 样本结构检查", "",
             "| 条件 | 实际 | 状态 |", "|---|---|---|"]
    for name, actual, passed in quota:
        lines.append(f"| {name} | {actual} | {'满足' if passed else '未满足，需说明'} |")
    lines += ["", "## 样本总览（按Score排序）", "",
              "| # | 标题 | 账号 | 赞 | 评 | R | F | H | T | Score | 判定 | 链接 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in ranked:
        lines.append(
            f"| {cell(row['id'])} | {cell(row['title'], 30)} | {cell(row.get('author'))} | {cell(row.get('like'))} | "
            f"{cell(row.get('comment'))} | {row['_relevance']:g} | {row['_repro']:g} | {row['_heat']:.3f} | "
            f"{row['_fresh']:.3f} | {row['_score']:.2f} | {row['_decision']} | {cell(row['url'])} |"
        )
    lines += ["", "## 十维横向矩阵", "",
              "| 维度 | " + " | ".join(cell(row["id"]) for row in records) + " | 共性与反例（人工归纳） |",
              "|---" * (len(records) + 2) + "|"]
    dimensions = [("核心", "core"), ("架构", "structure"), ("剪辑", "editing"), ("文案", "keywords"),
                  ("标签", "hashtags"), ("色彩", "color"), ("空间", "space"), ("声音", "audio"),
                  ("字幕", "subtitle"), ("钩子", "hook"), ("收束", "cta")]
    for label, key in dimensions:
        lines.append(f"| {label} | " + " | ".join(cell(row.get(key) or "待核", 20) for row in records) + " |  |")
    lines += ["", "## 共性公式（人工填写）", "",
              "| 公式 | 命中样本 | 独立账号数 | 反例 | 类型/等级 | 验证方式 |", "|---|---|---|---|---|---|", ""]
    lines += ["**可复用项与不可直接复用项**：根据候选资源约束填写，不承诺传播效果。", "", "## 判定清单", ""]
    generated = []
    for row in records:
        if row["_decision"] == "no-go":
            generated.append((row["id"], row["title"], "主题相关性R=1", "主题边界变化后重评"))
        elif row["_decision"] == "reference-only":
            reason = "；".join(row["_flags"]) or "仅参考"
            revival = "补足资源使F≥3且完成证据核验"
            generated.append((row["id"], row["title"], reason, revival))
    lines += exclusion_lines(external, generated)
    lines += ["", "## 确认区与复刻实验卡", "", "| 编号 | 类型/等级 | 验证方式 | 成功标准 | 失败标准 | 状态 |", "|---|---|---|---|---|---|"]
    for row in candidates:
        lines.append(
            f"| {cell(row['id'])} | {row['claim_type']}/{row['evidence_level']} | {cell(row.get('verification') or '待补')} | "
            f"{cell(row.get('success_rule') or '待补')} | {cell(row.get('kill_rule') or '待补')} | 未执行 |"
        )
    if not candidates:
        lines.append("| - | - | - | - | - | 无候选 |")
    lines += ["", "## 附录：链接", ""]
    for row in records:
        lines.append(f"- {cell(row['id'])} {cell(row['title'])} — {cell(row['url'])} — {cell(row.get('publish_time'))}")
    lines += ["", "完整评分中间量、收藏缺失状态和风险提示见 `index.csv`。", ""]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"OK videos: {len(records)} 条；candidate {len(candidates)} / reference-only {sum(r['_decision']=='reference-only' for r in records)} / no-go {sum(r['_decision']=='no-go' for r in records)}")
    for name, actual, passed in quota:
        if not passed:
            print(f"WARN 样本结构：{name}，实际 {actual}")
    print(f"OK {index_path}")
    print(f"OK {report_path}")


def read_json_object(path):
    p = Path(path)
    if not p.is_file():
        die(f"找不到文件：{path}")
    with p.open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        die(f"{path} 顶层必须是JSON对象")
    return data


def spoken_number(raw, field, object_id):
    if isinstance(raw, bool) or raw is None:
        die(f"{object_id} 的 {field} 必须是非负数字")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        die(f"{object_id} 的 {field} 必须是非负数字：{raw!r}")
    if not math.isfinite(value) or value < 0:
        die(f"{object_id} 的 {field} 必须是非负有限数")
    return value


def run_spoken(args):
    data = read_json_object(args.input)
    facts_data = read_json_object(args.facts)
    errors = []
    warnings = []

    if data.get("version") != SPOKEN_VERSION:
        errors.append(f"narration version 必须是 {SPOKEN_VERSION}")
    if facts_data.get("version") != SPOKEN_FACTS_VERSION:
        errors.append(f"facts version 必须是 {SPOKEN_FACTS_VERSION}")

    source_rows, _ = read_csv(
        args.sources,
        ["source_id", "title_or_alias", "url_or_file", "observed_at", "evidence_level", "independent_group"],
    )
    sources = {}
    for index, row in enumerate(source_rows, 1):
        source_id = (row.get("source_id") or "").strip() or f"第{index}个来源"
        if source_id in sources:
            errors.append(f"重复 source_id：{source_id}")
            continue
        for key in ("title_or_alias", "url_or_file", "observed_at", "evidence_level"):
            if not (row.get(key) or "").strip():
                errors.append(f"{source_id} 的 sources.csv 字段 {key} 为空")
        if (row.get("evidence_level") or "").strip().upper() not in LEVELS:
            errors.append(f"{source_id} 的来源 evidence_level 必须为 L1–L5")
        sources[source_id] = row

    raw_facts = facts_data.get("facts")
    if not isinstance(raw_facts, list):
        die("facts.json 的 facts 必须是数组")
    facts = {}
    for index, fact in enumerate(raw_facts, 1):
        if not isinstance(fact, dict):
            errors.append(f"第 {index} 个 fact 不是对象")
            continue
        fact_id = str(fact.get("fact_id") or "").strip() or f"第{index}个fact"
        if fact_id in facts:
            errors.append(f"重复 fact_id：{fact_id}")
            continue
        if not str(fact.get("fact_id") or "").strip():
            errors.append(f"{fact_id} 缺少 fact_id")
        if not str(fact.get("claim") or "").strip():
            errors.append(f"{fact_id} 缺少 claim")
        try:
            validate_claim(fact, fact_id)
        except ValueError as exc:
            errors.append(str(exc))
        status = str(fact.get("status") or "").strip()
        if status not in {"verified", "contested", "unverified"}:
            errors.append(f"{fact_id} 的 status 必须为 verified/contested/unverified")
        source_ids = fact.get("source_ids")
        if not isinstance(source_ids, list) or not source_ids:
            errors.append(f"{fact_id} 的 source_ids 必须是非空数组")
            source_ids = []
        for source_id in source_ids:
            if source_id not in sources:
                errors.append(f"{fact_id} 引用了不存在的 source_id：{source_id}")
        level = str(fact.get("evidence_level") or "").strip().upper()
        caveat = str(fact.get("caveat") or "").strip()
        if (level in {"L2", "L3", "L4", "L5"} or status == "contested") and not caveat:
            errors.append(f"{fact_id} 为 {level or '?'}/{status or '?'}，必须填写 caveat")
        if level == "L3":
            if not str(fact.get("logic_chain") or "").strip():
                errors.append(f"{fact_id} 为L3，必须填写 logic_chain")
            groups = {
                (sources[source_id].get("independent_group") or "").strip()
                for source_id in source_ids
                if source_id in sources and (sources[source_id].get("independent_group") or "").strip()
            }
            if len(groups) < 2:
                errors.append(f"{fact_id} 为L3，至少需要两个不同 independent_group 的来源")
        facts[fact_id] = fact

    required = [
        "topic", "mode", "audience", "core_claim", "platform", "duration_seconds",
        "timing_status", "voice_profile", "primary_cta", "segments", "review",
    ]
    for key in required:
        if key not in data or data.get(key) is None or (isinstance(data.get(key), str) and not data.get(key).strip()):
            errors.append(f"narration 缺少顶层字段：{key}")
    mode = data.get("mode")
    if mode not in {"full", "point_edit"}:
        errors.append("mode 必须为 full 或 point_edit")
    timing_status = data.get("timing_status")
    if timing_status not in {"estimated", "measured"}:
        errors.append("timing_status 必须为 estimated 或 measured")
    if timing_status == "measured" and not str(data.get("timing_basis") or "").strip():
        errors.append("实测时间码必须填写 timing_basis")
    try:
        duration = spoken_number(data.get("duration_seconds"), "duration_seconds", "narration")
        if duration <= 0:
            errors.append("duration_seconds 必须大于0")
    except ValueError as exc:
        errors.append(str(exc))
        duration = 0.0

    hooks = data.get("hook_alternatives") or []
    ctas = data.get("cta_alternatives") or []
    if mode == "full":
        if not isinstance(hooks, list) or len([x for x in hooks if str(x).strip()]) < 3:
            errors.append("full 模式至少需要3个非空 hook_alternatives")
        if not isinstance(ctas, list) or len([x for x in ctas if str(x).strip()]) < 2:
            errors.append("full 模式至少需要2个非空 cta_alternatives")
    if not isinstance(hooks, list):
        hooks = []
    if not isinstance(ctas, list):
        ctas = []

    review = data.get("review")
    if not isinstance(review, dict):
        errors.append("review 必须是对象")
        review = {}
    for key in ("three_question_gate", "evidence_review", "read_aloud"):
        if review.get(key) not in {"passed", "pending"}:
            errors.append(f"review.{key} 必须为 passed 或 pending")
        elif review.get(key) == "pending":
            warnings.append(f"人工审查未完成：{key}")

    segments = data.get("segments")
    if not isinstance(segments, list) or not segments:
        die("narration.json 的 segments 必须是非空数组")
    seen_segments = set()
    used_fact_ids = []
    logic_beats = []
    previous_end = None
    final_end = None
    no_go_hits = set()
    text_to_scan = [str(data.get("primary_cta") or "")] + [str(x) for x in hooks + ctas]

    for index, segment in enumerate(segments, 1):
        if not isinstance(segment, dict):
            errors.append(f"第 {index} 个 segment 不是对象")
            continue
        segment_id = str(segment.get("segment_id") or "").strip() or f"第{index}段"
        if segment_id in seen_segments:
            errors.append(f"重复 segment_id：{segment_id}")
        seen_segments.add(segment_id)
        required_segment = [
            "segment_id", "beat", "voice", "claim", "claim_type", "fact_id", "subtitle",
            "visual", "visual_source", "start", "end", "emotion", "pause_after_ms",
        ]
        for key in required_segment:
            if key not in segment:
                errors.append(f"{segment_id} 缺少字段：{key}")
        for key in ("segment_id", "beat", "voice", "subtitle", "visual", "visual_source", "emotion"):
            if not str(segment.get(key) or "").strip():
                errors.append(f"{segment_id} 的 {key} 为空")
        voice = str(segment.get("voice") or "")
        text_to_scan.append(voice)
        logic_beat = str(segment.get("logic_beat") or "").strip()
        if logic_beat:
            if logic_beat not in SPOKEN_LOGIC_BEATS:
                errors.append(
                    f"{segment_id} 的 logic_beat 必须为 {'/'.join(SPOKEN_LOGIC_BEATS)}"
                )
            else:
                logic_beats.append((segment_id, logic_beat, voice))
        elif mode == "full":
            errors.append(f"{segment_id} 缺少 logic_beat（七拍之一）")
        if index == 1 and any(voice.lstrip().startswith(prefix) for prefix in SPOKEN_STOCK_OPENERS):
            errors.append(f"{segment_id} 使用空泛开场：{voice[:20]}")
        visual = str(segment.get("visual") or "").strip()
        if visual in SPOKEN_VAGUE_VISUALS:
            errors.append(f"{segment_id} 的 visual 过于空泛：{visual}")

        claim = segment.get("claim")
        claim_type = str(segment.get("claim_type") or "").strip()
        fact_id = segment.get("fact_id")
        if not isinstance(claim, bool):
            errors.append(f"{segment_id} 的 claim 必须是布尔值")
        elif claim:
            if claim_type not in SPOKEN_CLAIM_TYPES:
                errors.append(f"{segment_id} 的事实型 claim_type 必须为事实/推断/假设")
            if not fact_id or fact_id not in facts:
                errors.append(f"{segment_id} 引用了不存在的 fact_id：{fact_id}")
            else:
                fact = facts[fact_id]
                if str(fact.get("claim_type") or "").strip() != claim_type:
                    errors.append(f"{segment_id} 与 {fact_id} 的 claim_type 不一致")
                if fact.get("status") == "unverified":
                    errors.append(f"{segment_id} 引用了 unverified 事实：{fact_id}")
                if fact_id not in used_fact_ids:
                    used_fact_ids.append(fact_id)
        else:
            if claim_type not in SPOKEN_NONCLAIM_TYPES:
                errors.append(f"{segment_id} 的非事实 claim_type 必须为建议/修辞")
            if fact_id not in (None, ""):
                errors.append(f"{segment_id} claim=false 时 fact_id 必须为 null")

        try:
            start = spoken_number(segment.get("start"), "start", segment_id)
            end = spoken_number(segment.get("end"), "end", segment_id)
            pause = spoken_number(segment.get("pause_after_ms"), "pause_after_ms", segment_id)
            if pause != int(pause):
                errors.append(f"{segment_id} 的 pause_after_ms 必须为整数")
            if end <= start:
                errors.append(f"{segment_id} 的 end 必须大于 start")
            if index == 1 and abs(start) > 0.001:
                errors.append("第一段必须从0开始")
            if previous_end is not None and abs(start - previous_end) > 0.001:
                errors.append(f"{segment_id} 时间码不连续：start={start:g}，上一段end={previous_end:g}")
            previous_end = end
            final_end = end
        except ValueError as exc:
            errors.append(str(exc))
            previous_end = None

    for phrase in SPOKEN_NO_GO:
        if any(phrase in text for text in text_to_scan):
            no_go_hits.add(phrase)
    for phrase in sorted(no_go_hits):
        errors.append(f"命中禁用效果承诺：{phrase}")

    waivers = {}
    raw_waivers = data.get("logic_waivers") or []
    if not isinstance(raw_waivers, list):
        errors.append("logic_waivers 必须是数组")
        raw_waivers = []
    for index, waiver in enumerate(raw_waivers, 1):
        if not isinstance(waiver, dict):
            errors.append(f"第 {index} 个 logic_waiver 不是对象")
            continue
        beat = str(waiver.get("beat") or "").strip()
        reason = str(waiver.get("reason") or "").strip()
        if beat not in SPOKEN_LOGIC_BEATS:
            errors.append(f"logic_waiver 的 beat 不合法：{beat}")
        elif len(reason) < 10:
            errors.append(f"logic_waiver（{beat}）必须写不少于10字的理由")
        else:
            waivers[beat] = reason

    if mode == "full":
        present = [beat for _, beat, _ in logic_beats]
        for beat in SPOKEN_LOGIC_REQUIRED:
            if beat in present:
                continue
            if beat in waivers:
                warnings.append(
                    f"缺少逻辑节拍 {beat}（{SPOKEN_LOGIC_LABELS[beat]}），已声明豁免：{waivers[beat]}"
                )
            else:
                errors.append(f"完整模式缺少逻辑节拍 {beat}（{SPOKEN_LOGIC_LABELS[beat]}）")
        sequence = [SPOKEN_LOGIC_BEATS.index(beat) for beat in present]
        if sequence != sorted(sequence):
            errors.append("逻辑节拍顺序必须为 " + " → ".join(SPOKEN_LOGIC_BEATS))

        mechanism_text = "".join(text for _, beat, text in logic_beats if beat == "mechanism")
        if mechanism_text and not any(marker in mechanism_text for marker in SPOKEN_CAUSAL_MARKERS):
            warnings.append("机制段未出现因果连接词（因为/所以/导致/才会），需人工确认是否讲清因果")
        misdiagnosis_text = "".join(text for _, beat, text in logic_beats if beat == "misdiagnosis")
        if misdiagnosis_text and not any(
            marker in misdiagnosis_text for marker in SPOKEN_CONTRAST_MARKERS
        ):
            warnings.append("误判段未出现归因对比（不是/其实/真正/只是），可能只是又给了一个观点")
        proof_segments = [
            segment for segment in segments
            if isinstance(segment, dict) and segment.get("logic_beat") == "proof"
        ]
        if proof_segments and not any(segment.get("claim") is True for segment in proof_segments):
            warnings.append("证据段未绑定 fact_id，需人工确认证据可核验且确实证明机制")

    if mode == "full" and segments and isinstance(segments[0], dict):
        if segments[0].get("beat") != "hook":
            warnings.append("完整模式第一段 beat 不是 hook")
        if segments[0].get("logic_beat") != "hook":
            errors.append("完整模式第一段 logic_beat 必须是 hook")
        if not any(isinstance(s, dict) and s.get("beat") == "cta" for s in segments):
            errors.append("完整模式至少需要一个 beat=cta 的分段")
    if final_end is not None and duration:
        if abs(final_end - duration) > max(5.0, duration * 0.10):
            warnings.append(f"最后时间码 {final_end:g}s 与目标 {duration:g}s 差异较大")

    for fact_id in used_fact_ids:
        fact = facts[fact_id]
        level = str(fact.get("evidence_level") or "").upper()
        if level == "L2":
            warnings.append(f"{fact_id} 为L2单方断言，口播与字幕须保留来源边界")
        elif level == "L3":
            warnings.append(f"{fact_id} 为L3推断，口播须保留推断口吻与caveat")
        elif level in {"L4", "L5"}:
            warnings.append(f"{fact_id} 为{level}假设，只能以待验证假设表达")
        if fact.get("status") == "contested":
            warnings.append(f"{fact_id} 为 contested，必须同步展示caveat")

    if errors:
        die("口播校验失败：\n- " + "\n- ".join(dict.fromkeys(errors)))

    ready = all(review.get(key) == "passed" for key in ("three_question_gate", "evidence_review", "read_aloud"))
    status = "ready" if ready else "not-ready"
    script_path, review_path = prepare_outputs(args.outdir, ["口播文稿.md", "审校结果.md"], args.force)

    def time_label(segment):
        prefix = "约" if timing_status == "estimated" else ""
        return f"{prefix}{float(segment['start']):g}–{float(segment['end']):g}s"

    title = str(data["topic"]).strip()
    lines = [f"# {title}｜口播文稿", "", f"**状态：{status}**", ""]
    lines += [
        f"- 平台：{cell(data.get('platform'))}",
        f"- 目标时长：{duration:g}s；时间码：{'估算' if timing_status == 'estimated' else '实测'}",
        f"- 计时依据：{cell(data.get('timing_basis') or '未填写')}",
        f"- 声音设定：{cell(data.get('voice_profile'))}",
        "", "## 核心说服任务", "",
        f"- 受众：{cell(data.get('audience'))}",
        f"- 需求ID：{cell(data.get('need_id') or '未关联')}",
        f"- 核心观点：{cell(data.get('core_claim'))}",
        f"- 主CTA：{cell(data.get('primary_cta'))}",
        "", "## Hook备选", "",
    ]
    for index, hook in enumerate(hooks, 1):
        lines.append(f"{index}. {cell(hook)}")
    lines += ["", "## 完整口播", ""]
    for segment in segments:
        lines.append(str(segment["voice"]).strip())
        lines.append("")
    lines += [
        "## 分镜口播表", "",
        "| 段 | 节拍 | 逻辑拍 | 时间 | 口播 | 字幕 | 画面 | 素材来源 | fact | 类型 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for segment in segments:
        lines.append(
            f"| {cell(segment['segment_id'])} | {cell(segment['beat'])} | {cell(segment.get('logic_beat') or '—')} | {time_label(segment)} | "
            f"{cell(segment['voice'])} | {cell(segment['subtitle'])} | {cell(segment['visual'])} | "
            f"{cell(segment['visual_source'])} | {cell(segment.get('fact_id') or '—')} | {cell(segment['claim_type'])} |"
        )
    lines += ["", "## 逻辑主线（七拍）", "", "| 拍 | 段 | 状态 |", "|---|---|---|"]
    for beat in SPOKEN_LOGIC_BEATS:
        ids = [segment_id for segment_id, value, _ in logic_beats if value == beat]
        if ids:
            state = "有"
        elif beat in waivers:
            state = "已豁免"
        elif beat in SPOKEN_LOGIC_REQUIRED:
            state = "缺（阻断）"
        else:
            state = "未用（可选）"
        lines.append(f"| {cell(SPOKEN_LOGIC_LABELS[beat])} | {cell('、'.join(ids) or '—')} | {state} |")
    lines += ["", "## 使用事实与边界", ""]
    if not used_fact_ids:
        lines += ["本条未登记事实句；新增数据或效果主张时必须重新进入事实流程。", ""]
    used_source_ids = []
    for fact_id in used_fact_ids:
        fact = facts[fact_id]
        lines.append(
            f"- **{fact_id}｜{cell(fact.get('evidence_level'))}/{cell(fact.get('claim_type'))}/{cell(fact.get('status'))}**："
            f"{cell(fact.get('claim'))}"
        )
        if fact.get("logic_chain"):
            lines.append(f"  - 逻辑链：{cell(fact.get('logic_chain'))}")
        if fact.get("caveat"):
            lines.append(f"  - 边界：{cell(fact.get('caveat'))}")
        if fact.get("verification"):
            lines.append(f"  - 验证：{cell(fact.get('verification'))}")
        for source_id in fact.get("source_ids", []):
            if source_id not in used_source_ids:
                used_source_ids.append(source_id)
    lines += ["", "### 来源", ""]
    for source_id in used_source_ids:
        source = sources[source_id]
        lines.append(
            f"- **{source_id}** {cell(source.get('title_or_alias'))} — {cell(source.get('url_or_file'))} "
            f"（观察：{cell(source.get('observed_at'))}）"
        )
    lines += ["", "## CTA备选", ""]
    for index, cta in enumerate(ctas, 1):
        lines.append(f"{index}. {cell(cta)}")
    lines += [
        "", "## 交接提醒", "",
        "- 估算时间码必须经真人试读或TTS校准；当前脚本未执行TTS、录制、剪辑或发布。",
        "- 修改 `narration.json` 后重新生成本文件；不要只手改派生MD。",
        "- 文本改变且已有音轨时，必须同步重做音轨、字幕与镜头时长。", "",
    ]
    script_path.write_text("\n".join(lines), encoding="utf-8")

    missing_required = [] if mode != "full" else [
        beat for beat in SPOKEN_LOGIC_REQUIRED
        if beat not in {value for _, value, _ in logic_beats} and beat not in waivers
    ]
    review_lines = [
        f"# {title}｜审校结果", "", f"**状态：{status}**", "",
        "## 自动检查", "", "| 项目 | 结果 |", "|---|---|",
        f"| 分段 | {len(segments)} |",
        f"| 正文使用事实 | {len(used_fact_ids)} |",
        f"| 涉及来源 | {len(used_source_ids)} |",
        f"| 逻辑节拍 | {'局部修改，不检查七拍' if mode != 'full' else str(len({value for _, value, _ in logic_beats})) + '/7 已用；必需拍' + ('齐' if not missing_required else '缺：' + '、'.join(missing_required))} |",
        f"| 目标/末尾时间码 | {duration:g}s / {final_end:g}s |",
        f"| 时间码性质 | {'估算，需实测' if timing_status == 'estimated' else '实测，依据：' + cell(data.get('timing_basis'))} |",
        "| 禁用承诺与空泛画面 | 未发现自动阻断项 |",
        "", "## 警告与待办", "",
    ]
    if warnings:
        for warning in dict.fromkeys(warnings):
            review_lines.append(f"- {cell(warning)}")
    else:
        review_lines.append("- 无自动警告；仍需人工判断吸引力、声音与真实传播效果。")
    gate_passed = review.get("three_question_gate") == "passed"
    mark = "x" if gate_passed else " "
    review_lines += [
        "", "## 逻辑评分（21分，人工）", "",
        f"缺拍：{cell('、'.join(SPOKEN_LOGIC_LABELS[beat] for beat in missing_required) or '无')}。每项0–3分，低于14分不建议开拍；否决项见 `spoken-review.md`。", "",
        "| 维度 | 得分 | 依据 |", "|---|---|---|",
        "| 钩子自我指认 | /3 |  |",
        "| 缺口强度 | /3 |  |",
        "| 问题具体度 | /3 |  |",
        "| 归因落差 | /3 |  |",
        "| 可自检性 | /3 |  |",
        "| 机制因果链 | /3 |  |",
        "| 证据对应性 | /3 |  |",
        "| 路径可执行 | /3 |  |",
        "| 代价具体度 | /3 |  |",
        "", "## 逐句三问门", "",
        f"人工总状态：{cell(review.get('three_question_gate'))}。勾选由人工确认，脚本不代为判断。", "",
        "| 段 | 具象 | 可证伪/明确非事实 | 互换测试 | 命题类型 | 修改记录 |",
        "|---|---|---|---|---|---|",
    ]
    for segment in segments:
        review_lines.append(
            f"| {cell(segment['segment_id'])} | [{mark}] | [{mark}] | [{mark}] | {cell(segment['claim_type'])} |  |"
        )
    review_lines += ["", "## Top 3高杠杆修改", ""]
    if warnings:
        for index, warning in enumerate(list(dict.fromkeys(warnings))[:3], 1):
            review_lines.append(f"{index}. {cell(warning)}")
    else:
        review_lines.append("本次无自动Top 3；由人工审稿填写，脚本不虚构问题。")
    review_lines += [
        "", "## 已有效、应保留", "",
        "- 待人工填写：至少指出一个有效句或有效结构，避免只做同义重写。",
        "", "## Kill List", "",
        "- 自动检查未发现禁用承诺、断裂时间码或空泛画面；题外话、重复与AI腔仍需人工删除。",
        "", "## 事实与合规边界", "",
    ]
    caveated = [facts[fact_id] for fact_id in used_fact_ids if facts[fact_id].get("caveat")]
    if caveated:
        for fact in caveated:
            review_lines.append(f"- **{cell(fact.get('fact_id'))}**：{cell(fact.get('caveat'))}")
    else:
        review_lines.append("- 无额外caveat；这不等于已完成平台合规审查。")
    review_lines += [
        "", "## 发布前确认", "",
        f"- [{'x' if review.get('evidence_review') == 'passed' else ' '}] 已阅读来源原文并核对数字、时间和限定",
        f"- [{'x' if review.get('three_question_gate') == 'passed' else ' '}] 已完成逐句三问门与互换测试",
        f"- [{'x' if review.get('read_aloud') == 'passed' else ' '}] 已完成真人朗读或完整音轨试听",
        f"- [{' ' if timing_status == 'estimated' else 'x'}] 时间码已由真实音轨校准",
        "- [ ] CTA与正文承诺一致，素材可用且许可已核查",
        "- [ ] 未新增无来源事实、虚构案例或保证性结果",
        "", f"人工审查备注：{cell(review.get('notes') or '无')}", "",
    ]
    review_path.write_text("\n".join(review_lines), encoding="utf-8")
    print(f"OK spoken: {len(segments)} 段；事实 {len(used_fact_ids)}；{status}；警告 {len(list(dict.fromkeys(warnings)))}")
    print(f"OK {script_path}")
    print(f"OK {review_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    needs = subparsers.add_parser("needs", help="校验并评分需求CSV")
    needs.add_argument("--input", required=True)
    needs.add_argument("--outdir", required=True)
    needs.add_argument("--title", default="需求分析报告")
    needs.add_argument("--scope", default="")
    needs.add_argument("--verdict", default="")
    needs.add_argument("--exclusions", default="")
    needs.add_argument("--force", action="store_true")
    needs.set_defaults(func=run_needs)
    spoken = subparsers.add_parser("spoken", help="校验口播事实与分镜并生成文稿/审校报告")
    spoken.add_argument("--input", required=True, help="narration.json")
    spoken.add_argument("--facts", required=True, help="facts.json")
    spoken.add_argument("--sources", required=True, help="共享 sources.csv")
    spoken.add_argument("--outdir", required=True)
    spoken.add_argument("--force", action="store_true")
    spoken.set_defaults(func=run_spoken)
    videos = subparsers.add_parser("videos", help="校验并评分视频JSON")
    videos.add_argument("--input", required=True)
    videos.add_argument("--outdir", required=True)
    videos.add_argument("--topic", default="主题")
    videos.add_argument("--exclusions", default="")
    videos.add_argument("--force", action="store_true")
    videos.set_defaults(func=run_videos)
    args = parser.parse_args()
    try:
        args.func(args)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"[pipeline] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
