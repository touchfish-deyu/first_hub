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

输出：

- CSV：`cases/betterme_pilates_test_cases.csv`
- 调用日志：`pipeline/logs/llm_calls.jsonl`
- 校验摘要：`pipeline/logs/validation_summary.json`

默认生成器使用确定性离线工作流，不依赖 API key，确保评审方可以直接复现同量级用例。脚本会把页面上下文摘要落到 `pipeline/outputs/page_context.json`，并在日志中记录 prompt hash、上下文 hash、输入摘要和输出摘要。`.env.example` 保留了后续接入 OpenAI/Claude 的配置位。

可选：如果要验证 LLM 模式的配置校验路径，可设置 API key 后运行：

```powershell
python pipeline\run.py --mode llm --provider openai
```

## 当前用例规模

最近一次运行生成 206 条用例，校验错误为 0。

| 模块 | 数量 |
|---|---:|
| Quiz | 50 |
| Paywall | 47 |
| Checkout | 44 |
| Cross-cutting | 35 |
| Subscription | 30 |

| 来源标签 | 数量 |
|---|---:|
| [AI生成] | 31 |
| [AI+人工修改] | 114 |
| [人工原创] | 61 |

`[AI+人工修改] + [人工原创]` 合计 175 条，占 85.0%，高于题目要求的 30%。

## 数据流

```mermaid
flowchart LR
    A[目标 URL / 产品描述] --> B[页面上下文提取]
    B --> C[page_context.json]
    C --> D[Prompt v3 + prompt hash]
    D --> E[AI 种子回放 / LLM 模式]
    E --> F[人工规则补全]
    F --> G[去重 dedupe]
    G --> H[字段与枚举校验 validate]
    H --> I[UTF-8 BOM CSV]
    H --> J[validation_summary.json]
    D --> K[llm_calls.jsonl]
    L[人工 Review Gate] --> F
```

## 脚本能力对应题目要求

| 要求 | 实现 |
|---|---|
| 输入 URL + 测试目标描述 | `--url`、`--target` 参数 |
| 页面信息提取 | `--fetch-html` 可保存目标页 HTML 快照；默认生成 `pipeline/outputs/page_context.json` 上下文摘要 |
| 结构化生成 | 内部统一生成字段对象，再写入 CSV |
| 去重 | 基于模块、子模块、步骤、预期结果的 hash 去重 |
| 质量校验 | 必填字段、用例 ID、模块、优先级、类型、来源标签、风险 ID、步骤编号 |
| 调用日志 | `pipeline/logs/llm_calls.jsonl`，包含 prompt hash、上下文 hash、输入摘要、输出摘要 |
| Prompt 版本管理 | `pipeline/prompts/*_v1.txt`、`*_v2.txt`、`*_v3.txt` |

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
