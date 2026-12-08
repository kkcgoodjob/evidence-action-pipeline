# 口播数据规范

`narration.json` 是口播与分镜真源；`facts.json` 是事实登记；`sources.csv` 复用融合 Skill 的共享来源台账。三份文件共同支持逐句回查。

## 1. narration.json 顶层

| 字段 | 必填 | 规则 |
|---|---|---|
| version | 是 | `spoken-v1.0` |
| topic | 是 | 本条具体主题 |
| mode | 是 | `full` 或 `point_edit` |
| audience | 是 | 一个明确人群与场景 |
| need_id | 否 | 有需求报告时填写稳定ID |
| core_claim | 是 | 本条唯一核心观点 |
| platform | 是 | 只填目标平台，不借用无证据算法结论 |
| duration_seconds | 是 | 正数目标时长 |
| timing_status | 是 | `estimated` 或 `measured` |
| timing_basis | measured时必填 | 音轨/计时依据；估算时写“真人试读前的结构估算”等 |
| voice_profile | 是 | 人设、节奏或样稿来源 |
| primary_cta | 是 | 一个低门槛动作 |
| hook_alternatives | full必填 | 至少3个不同机制的开头 |
| cta_alternatives | full必填 | 至少2个与正文一致的备选 |
| logic_waivers | 否 | 合并或省略逻辑拍时的豁免声明，见下 |
| segments | 是 | 非空数组，按播放顺序排列 |
| review | 是 | 三问门、证据审查和朗读状态 |

`review` 的三个状态字段均为 `passed` 或 `pending`：

```json
{
  "three_question_gate": "pending",
  "evidence_review": "pending",
  "read_aloud": "pending",
  "notes": "记录仍需人工处理的问题"
}
```

任一 `pending` 时输出 `not-ready`，不能将脚本结构通过等同于发布就绪。

## 2. segments 逐段字段

| 字段 | 规则 |
|---|---|
| segment_id | 唯一、非空，建议 S01、S02… |
| beat | 制作节拍：hook/context/turn/mechanism/action/boundary/cta 等 |
| logic_beat | full必填；七拍之一：hook/empathy/misdiagnosis/reframe/mechanism/proof/path |
| voice | 主播实际朗读文本，非空 |
| claim | 布尔值；是否提出可核验主张 |
| claim_type | claim=true 时为事实/推断/假设；false 时为建议/修辞 |
| fact_id | claim=true 必填且存在；false 必须为 null |
| subtitle | 屏幕重点，可为压缩表达，不得改变原意 |
| visual | 具体可拍/可录/可检查画面，禁“相关画面”“TBD” |
| visual_source | 真人录制、屏幕录制、具体素材路径或来源 |
| start/end | 非负数字，end>start；全段时间码连续，第一段从0开始 |
| emotion | 直接、共鸣、解释、提醒等 |
| pause_after_ms | 非负整数；无停顿填0 |

估算时间码在输出中显示“约”；`measured` 必须有 `timing_basis`。脚本只检查连续性，不会把连续性误当成真人实测。

### 逻辑拍规则

- `full` 模式第一段必须是 `hook`；
- 必需拍：`hook`、`empathy`、`misdiagnosis`、`mechanism`、`path`；
- 可选拍：`reframe`、`proof`；
- 七拍必须按表中的先后顺序出现，不能倒置；
- 缺必需拍直接阻断；确有模型需要合并时，写 `logic_waivers`：

```json
{"beat": "reframe", "reason": "清单模型把判断标准并入误判段，避免重复"}
```

理由少于10字仍阻断。豁免只在审校报告中列为警告，不会静默通过。

### 措辞级警告

以下问题不阻断，但会在审校报告里提示人工确认：

- 机制段没有“因为/所以/导致/才会”等因果连接词；
- 误判段没有“不是/其实/真正/只是”等归因对比词；
- 证据段没有绑定任何 `fact_id`，无法证明其可核验。

## 3. facts.json

```json
{
  "version": "spoken-facts-v1.0",
  "facts": [
    {
      "fact_id": "F01",
      "claim": "可回查的事实或显式推断",
      "evidence_level": "L1",
      "claim_type": "事实",
      "status": "verified",
      "source_ids": ["S01"],
      "logic_chain": "",
      "caveat": "",
      "verification": ""
    }
  ]
}
```

| 字段 | 规则 |
|---|---|
| fact_id | 唯一、非空 |
| claim | 与口播句含义一致，不得只登记相近主题 |
| evidence_level | L1–L5，映射遵循共享证据规则 |
| claim_type | 事实/推断/假设；L1/L2→事实，L3→推断，L4/L5→假设 |
| status | verified/contested/unverified；被正文引用的 unverified 阻断 |
| source_ids | 至少1个，全部存在于 sources.csv |
| logic_chain | L3必填，写 A+B→结论 |
| caveat | L2、L3、L4/L5及 contested 必填，说明边界 |
| verification | L4/L5必填，写可证伪动作 |

L3至少引用两个不同 `independent_group` 的来源。多个互相转载页面不自动构成独立证据。

## 4. sources.csv 最小使用字段

使用共享模板，至少维护：`source_id`、`title_or_alias`、`url_or_file`、`observed_at`、`evidence_level`、`independent_group`。

- source_id 唯一；
- url_or_file 必须可回查；
- observed_at 表示本次实际观察日期，不得凭记忆填写；
- L3推断的独立性通过 `independent_group` 检查；
- 视觉素材的授权信息可填 `notes`，进入实际剪辑前仍需检查许可。

## 5. 自动校验边界

脚本可检查字段、ID引用、证据映射、逻辑拍是否齐全与顺序、时间码、空泛画面、禁用承诺和人工审查状态；不能自动证明句子有吸引力、来源内容真实或三问门确实通过。因果连接词与归因对比词只做警告，不替代人工判断。人工勾选必须基于实际阅读与朗读。
