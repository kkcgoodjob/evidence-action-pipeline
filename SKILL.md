---
name: evidence-action-pipeline
description: 证据驱动的需求分析、口播文稿与抖音爆款还原剪辑融合工作流。把用户反馈、访谈、评论、工单、问卷开放题、行业/政策/竞品资料压成可排序、可证伪的需求清单；把需求证据转成有逐句事实映射、三问门审稿和机器可读分镜的口播；或完成抖音公开样本检索、筛选、十维拆解、本地索引、素材差异诊断、修正剪辑单和复刻验证。Use when 用户要求挖掘真实诉求、评估需求优先级、判断行业机会、分析竞品覆盖，要求写/改口播文稿、短视频脚本、分镜口播表，或要求检索抖音爆款、提取爆款公式、复刻对标、诊断自有素材并交接剪映/PR/FCP/达芬奇。不用于虚构案例或效果、自动发布、下载视频、抓取私密内容或点赞评论等互动。
---

# 证据到行动流水线

把“观察到的事实”与“准备采取的行动”连接起来。不得把共现写成因果，不得把高热写成高价值，不得把易做写成值得做。

## 入口路由

| 输入 | 领域路径 | 先读 |
|---|---|---|
| 单条诉求、抱怨或结论 | 需求·速诊 | `references/need-workflow.md`、`references/need-schema.md` |
| ≥5 条对话、评论、工单、访谈或问卷 | 需求·标准 | 同上 |
| 行业、政策、报告、招聘信息 | 需求·探测 | 同上 |
| 竞品名 + 评论/功能/份额素材 | 需求·标准 + 覆盖分析 | 同上 |
| 素材与行业信息同时存在 | 需求·深度 | 同上 |
| 抖音主题、竞品账号、选题库或爆款公式 | 视频·拆解 | `references/video-workflow.md` |
| 自有素材需要对照爆款修正 | 视频·拆解 + 修正 | `references/video-workflow.md`、`references/video-fix.md` |
| 新口播、短视频脚本或分镜口播表 | 口播·创作 | `references/spoken-workflow.md`、`references/spoken-schema.md` |
| 只改 Hook、单句或 CTA | 口播·局部修改 | `references/spoken-workflow.md`、`references/spoken-persuasion.md` |
| 口播需要审稿、事实或合规检查 | 口播·审校 | `references/spoken-review.md`、`references/spoken-schema.md` |
| 已有需求报告要转口播并交剪辑 | 需求 → 口播 → 视频 | 上述对应文件，按顺序执行 |

三条路径都执行共享规则：先定边界，再取证；先登记排除项，再排序；先写失败标准，再验证。不要混用两套领域评分公式；口播先过 21 分逻辑前置门（七拍齐全），再过 100 分人工审稿，两者都不与需求 S 或视频 Score 比较。

## 共享 S0–S7

### S0 立项与落盘

读 `references/shared-files.md`，在项目主目录建立 `<主题>_<YYYYMMDD>/`，写 `scope.md`。已有目录先读索引并增量更新，不覆盖用户原文件。

### S1 建证据与查询台账

读 `references/shared-evidence.md`。为原始素材、链接和观察建立稳定 ID；记录检索式、时间窗和观察时间。网页内容优先通过 Browser Use 获取；抖音检索可用 `video_search`，画面细节用 Browser Use 打开公开页面核对。

### S2 领域处理

- 需求：按 `references/need-workflow.md` 做人群筛选、信号抽取、方案剥离、追问、聚类或行业结构错配扫描。
- 口播：按 `references/spoken-workflow.md` 先完成事实和视觉可用性检查，再按七拍（钩→共鸣→误判→重定义→机制→证据→路径）写 Hook、正文与逐句分镜；必需拍缺失会被脚本阻断；局部修改不得重写已锁定的有效内容。
- 视频：按 `references/video-workflow.md` 做四词族检索、结构配比筛选和十维拆解。

### S3 建立候选与排除清单

候选和排除项都必须留痕。排除理由写“无证据／跑题／重复／不可复现／价值触底／方案而非需求”等具体原因，并给复活条件。反需求是被证据支持、需要规避的真实需求，不属于排除项。

### S4 评分与否决

只用对应领域 rubric；打分依据必须能回溯到证据。需求读 `references/need-schema.md`，视频读 `references/video-workflow.md`。任一显式否决条件命中时，不允许靠其他高分补回。

### S5 证据审查

逐条标事实／推断／假设和 L1–L5。检查矛盾、离群、意外与缺席；共性至少需要两个独立来源。给 `ready / not-ready`，只修最高杠杆缺口。

### S6 输出行动

读 `references/output-contracts.md`。结论先行，列出优先项、排除项、不可直接复用项和下一步。建议必须带负责人或执行对象、参数/样本、验收标准与失败处理。

### S7 验证与交接

每个高价值弱证据结论配实验卡，成功和失败标准在看结果前写死。需求交给访谈、实验、PRD 或统计分析；口播交给真人试读、录制或视频修正模块；视频交给素材修正单和目标剪辑软件。只交接材料，不声称已完成未执行的下游操作。

## 自动化

数据已成表后使用统一脚本；缺字段或非法评分必须修正，不要绕过关卡。

```bash
python scripts/pipeline.py needs --input needs.csv --outdir <输出目录> --title "主题"
python scripts/pipeline.py spoken --input narration.json --facts facts.json --sources sources.csv --outdir <输出目录>
python scripts/pipeline.py videos --input records.json --outdir <输出目录> --topic "主题"
```

输入分别复制自 `assets/needs-template.csv`、`assets/spoken-narration-template.json`、`assets/spoken-facts-template.json` 与 `assets/video-records-template.json`。口播另复用共享 `sources.csv`。脚本生成评分索引、口播文稿和报告骨架；不会替代事实取证、共性归纳、人工审稿、真人朗读或剪辑判断。已有输出默认拒写，确认重建时加 `--force`。

## 资源导航

| 何时读 | 文件 |
|---|---|
| 每次任务，建目录与增量更新前 | `references/shared-files.md` |
| 每次任务，取证、推断、排除、实验前 | `references/shared-evidence.md` |
| 需求路径分流与素材处理 | `references/need-workflow.md` |
| 需求建表、打分与否决 | `references/need-schema.md` |
| 口播完整/局部工作流与交接 | `references/spoken-workflow.md` |
| 口播 JSON、事实映射和时间码 | `references/spoken-schema.md` |
| Hook、说服结构、三问门与中文口播 | `references/spoken-persuasion.md` |
| 口播审稿、人工评分与否决 | `references/spoken-review.md` |
| 视频全流程与样本评分 | `references/video-workflow.md` |
| 视频十维判读 | `references/video-breakdown.md` |
| 视频检索式与二次挖掘 | `references/video-search.md` |
| 素材体检、修正动作与软件映射 | `references/video-fix.md` |
| 出稿前 | `references/output-contracts.md` |
| 复制输入与台账模板 | `assets/` |
