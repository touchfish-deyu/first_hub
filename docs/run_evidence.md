# 运行证据

命令：

```powershell
python pipeline\run.py
```

最近一次输出：

```text
Generated 216 cases -> D:\workstation\betterme\cases\betterme_pilates_test_cases.csv
{
  "mode": "offline",
  "total_cases": 216,
  "by_module": {
    "Quiz": 60,
    "Paywall": 47,
    "Checkout": 44,
    "Cross-cutting": 35,
    "Subscription": 30
  },
  "by_source": {
    "[AI生成]": 31,
    "[AI+人工修改]": 114,
    "[人工原创]": 71
  },
  "human_reviewed_ratio": 0.8565,
  "snapshot_case_count": 10,
  "validation_errors": []
}
```

CSV 预览：

```text
用例 ID,模块,子模块,优先级,用例类型,前置条件,步骤,预期结果,来源标签,关联风险 ID
Q-001,Quiz,Quiz - 年龄选择,P0,Happy,...
Q-002,Quiz,Quiz - 年龄选择,P0,Negative,...
```

日志文件：

- `pipeline/logs/llm_calls.jsonl`
- `pipeline/logs/validation_summary.json`
- `pipeline/outputs/page_context.json`
- `pipeline/outputs/funnel_snapshots/manifest.json`
- `pipeline/outputs/funnel_snapshots/*.png`

本次脚本增强点：

- `llm_calls.jsonl` 记录 `prompt_sha1`、`page_context_sha1`、输入摘要和输出摘要。
- `page_context.json` 记录页面快照来源、标题、输入控件、按钮、价格和关键词提取结果。
- Quiz 用例改为按原型使用专属检查点，避免把数值输入边界套到单选卡片上。
- `pipeline/crawl_funnel.py` 已用于真实点击漏斗并保存点击后的快照。本次保存了入口年龄页、年龄分支页、目标选择页、体型选择页等快照状态；CSV 只保留 10 条业务相关快照分支用例，完整快照清单见 `docs/funnel_snapshot_manifest_review.md`。
