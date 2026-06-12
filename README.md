# BetterMe Pilates SDET Challenge

本仓库是 BetterMe Pilates `Quiz -> Paywall -> Checkout` 漏斗的测试设计交付物。重点是可直接给工程团队使用的测试用例集合，并提供可重复运行的生成脚本、风险导图和 AI 协作记录。

目标 URL：https://betterme-pilates.com/first-page-brand-palette?flow=2117

## 交付物

| 交付物 | 文件 |
|---|---|
| 思维导图 + Top 10 风险表 | `docs/funnel_map_and_risks.md` |
| 测试用例集合 CSV | `cases/betterme_pilates_test_cases.csv` |
| AI 提效脚本 | `pipeline/run.py` |
| AI 协作记录 | `docs/ai_collaboration_record.md` |
| 运行证据 | `docs/run_evidence.md` |

## 5 分钟跑通

环境要求：Python 3.10+。

```powershell
python pipeline\run.py
```

可选：抓取目标页 HTML 快照，便于后续人工审阅。

```powershell
python pipeline\run.py --fetch-html
```

可选：逐步点击漏斗并保存每一步快照，再把快照路径写回 CSV。

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python pipeline\crawl_funnel.py --max-depth 5 --max-options 5 --max-states 30
python pipeline\run.py
```

输出：

- CSV：`cases/betterme_pilates_test_cases.csv`
- 调用日志：`pipeline/logs/llm_calls.jsonl`
- 校验摘要：`pipeline/logs/validation_summary.json`
- 点击快照：`pipeline/outputs/funnel_snapshots/`

默认生成器使用确定性离线工作流，不依赖 API key，确保评审方可以直接复现同量级用例。脚本会把页面上下文摘要落到 `pipeline/outputs/page_context.json`，并在日志中记录 prompt hash、上下文 hash、输入摘要和输出摘要。`.env.example` 保留了后续接入 OpenAI/Claude 的配置位。

可选：如果要验证 LLM 模式的配置校验路径，可设置 API key 后运行：

```powershell
python pipeline\run.py --mode llm --provider openai
```

## 当前用例规模

最近一次运行生成 216 条用例，校验错误为 0，其中 10 条用例绑定了真实点击快照。

| 模块 | 数量 |
|---|---:|
| Quiz | 60 |
| Paywall | 47 |
| Checkout | 44 |
| Cross-cutting | 35 |
| Subscription | 30 |

| 来源标签 | 数量 |
|---|---:|
| [AI生成] | 31 |
| [AI+人工修改] | 114 |
| [人工原创] | 71 |

`[AI+人工修改] + [人工原创]` 合计 185 条，占 85.7%，高于题目要求的 30%。

## 数据流

```mermaid
flowchart LR
    A[目标 URL / 产品描述] --> B[页面上下文提取]
    B --> C[page_context.json]
    C --> D[点击漏斗并保存快照]
    D --> E[funnel_snapshots/manifest.json]
    E --> F[Prompt v3 + prompt hash]
    F --> G[AI 种子回放 / LLM 模式]
    G --> H[人工规则补全 + 快照用例]
    H --> I[去重 dedupe]
    I --> J[字段与枚举校验 validate]
    J --> K[UTF-8 BOM CSV]
    J --> L[validation_summary.json]
    F --> M[llm_calls.jsonl]
    N[人工 Review Gate] --> H
```

## 脚本能力对应题目要求

| 要求 | 实现 |
|---|---|
| 输入 URL + 测试目标描述 | `--url`、`--target` 参数 |
| 页面信息提取 | `--fetch-html` 可保存目标页 HTML 快照；默认生成 `pipeline/outputs/page_context.json` 上下文摘要 |
| 点击后快照 | `pipeline/crawl_funnel.py` 逐步点击漏斗选项，保存每个状态的 PNG/HTML/JSON 和 `manifest.json` |
| 结构化生成 | 内部统一生成字段对象，再写入 CSV |
| 去重 | 基于模块、子模块、步骤、预期结果的 hash 去重 |
| 质量校验 | 必填字段、用例 ID、模块、优先级、类型、来源标签、风险 ID、步骤编号 |
| 调用日志 | `pipeline/logs/llm_calls.jsonl`，包含 prompt hash、上下文 hash、输入摘要、输出摘要 |
| Prompt 版本管理 | `pipeline/prompts/*_v1.txt`、`*_v2.txt`、`*_v3.txt` |
| 快照用例追踪 | CSV 额外包含 `漏斗路径`、`快照路径`，用于区分不同点击选项后的页面差异 |

## 安全说明

BetterMe 是真实生产环境，严禁真实付款。Checkout 相关用例只使用以下方式覆盖：

- 已知拒付测试卡 `4000 0000 0000 0002`
- DevTools 或脚本阻断 `stripe.com` 等支付网关域名
- 在脚本或测试环境中拦截支付请求并模拟响应

## 仓库结构

```text
.
├── cases/
│   └── betterme_pilates_test_cases.csv
├── docs/
│   ├── ai_collaboration_record.md
│   ├── funnel_map_and_risks.md
│   └── run_evidence.md
├── pipeline/
│   ├── logs/
│   │   ├── llm_calls.jsonl
│   │   └── validation_summary.json
│   ├── outputs/
│   │   └── page_context.json
│   │   └── funnel_snapshots/
│   │       ├── manifest.json
│   │       └── *.png / *.html / *.json
│   ├── prompts/
│   │   ├── checkout_v1.txt
│   │   ├── checkout_v2.txt
│   │   ├── checkout_v3.txt
│   │   ├── crosscutting_v1.txt
│   │   ├── crosscutting_v2.txt
│   │   ├── crosscutting_v3.txt
│   │   ├── paywall_v1.txt
│   │   ├── paywall_v2.txt
│   │   ├── paywall_v3.txt
│   │   ├── quiz_v1.txt
│   │   ├── quiz_v2.txt
│   │   ├── quiz_v3.txt
│   │   ├── subscription_v1.txt
│   │   ├── subscription_v2.txt
│   │   └── subscription_v3.txt
│   └── run.py
├── .env.example
├── requirements.txt
└── README.md
```
