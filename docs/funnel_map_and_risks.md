# BetterMe Pilates 漏斗梳理与风险标注

目标 URL：https://betterme-pilates.com/first-page-brand-palette?flow=2117

说明：本图把 Quiz 页面按交互原型抽象，而不是逐页堆叠。具体页面名以实际体验时的文案为准；测试设计关注字段约束、状态切换、价格/支付链路和订阅状态推断。

## 漏斗思维导图

```mermaid
mindmap
  root((BetterMe Pilates Funnel))
    Quiz[P0 Quiz]
      SingleChoice[P1 单选卡片: 年龄/目标/痛点/频率]
      MultiChoice[P1 多选卡片: 关注部位/偏好/障碍]
      NumericInput[P0 数值输入: 身高/当前体重/目标体重]
        Units[P0 单位切换: cm-ft/in, kg-lb]
        Constraints[P0 字段约束: 目标体重与当前体重关系]
      Slider[P1 滑动条/等级选择]
      FreeText[P1 自由文本: 姓名/邮箱/称呼]
      ImageChoice[P2 图片选择: 体态/身体类型/训练偏好]
      Loader[P0 计划生成 Loader]
      StateSwitch[P0 状态切换]
        Back[后退/浏览器后退]
        Refresh[刷新/关闭重进]
        Network[慢网/断网/恢复]
        DeepLink[直接跳中间 URL]
    Paywall[P0 Paywall]
      Plans[P0 套餐数量/推荐套餐/CTA]
      PriceMath[P0 总价/日均价/折扣/划线价]
      Timer[P0 倒计时/归零/本地时间篡改]
      ExitIntent[P1 退出意图弹窗]
      Bypass[P0 直接 URL/localStorage/cookie/DOM 绕过]
      Locale[P1 货币/地区/语言/时区]
    Checkout[P0 Checkout]
      Card[P0 卡号 Luhn/格式化/品牌识别]
      ExpCvv[P0 有效期/CVV]
      Holder[P1 持卡人/邮箱/国家/邮编]
      Wallets[P1 Apple Pay/Google Pay/PayPal]
      Gateway[P0 拒付/Stripe 拦截/超时/断网]
      Recovery[P0 双击提交/刷新/返回后恢复]
    CrossCutting[P1 Cross-cutting]
      Responsive[P1 375/768/1440]
      Browser[P1 Chrome/Safari/Firefox/Mobile Safari/微信内置]
      A11y[P2 键盘/焦点/aria/对比度]
      Analytics[P1 埋点顺序和重复提交]
      Performance[P1 首屏/弱网/资源失败]
    Subscription[P0 Subscription]
      Trial[P0 试用激活/试用转正]
      Renewal[P0 续费成功/续费失败/grace]
      CancelRefund[P0 取消/退款]
      PlanChange[P1 升级/降级]
      RegionTax[P1 地区税费变化]
```

## Quiz 原型归类

| 原型 | 代表页面/字段 | 深测重点 |
|---|---|---|
| 单选卡片 | 年龄段、主要目标、训练频率、痛点 | 必填、选中态、返回回显、跨页推荐映射 |
| 多选卡片 | 关注部位、训练偏好、障碍因素 | 0 项/全选/取消、最大选择数、状态保存 |
| 数值输入 | 身高、当前体重、目标体重 | min/max、min-1/max+1、单位换算、目标与当前体重约束 |
| 滑动条/等级选择 | 体能水平、活动频率 | 拖动精度、键盘操作、移动端触摸 |
| 自由文本 | 姓名、邮箱、称呼 | 空值、超长、Emoji、SQL/XSS、trim |
| 图片选择 | 体态、身体类型、训练偏好 | 图片加载失败、可访问名称、触控选中态 |
| 信息展示/Loader | 计划生成、过渡页 | 慢网、断网恢复、后退/刷新、防重复提交 |

## Top 10 风险表

| 风险 ID | P级 | 风险点 | 发生概率 | 业务影响 | 覆盖方式 |
|---|---|---|---|---|---|
| R01 | P0 | Quiz 中途刷新、后退、深链访问导致答案状态丢失或推荐结果与答案不匹配 | 高 | 用户无法进入 Paywall 或看到错误个性化方案，直接影响转化 | Q-001 至 Q-012、Q-025 至 Q-050、X-035 |
| R02 | P0 | 身高/体重/目标体重边界和单位换算错误，生成异常 BMI 或反向目标 | 高 | 推荐计划可信度下降，可能引发投诉 | Q-013 至 Q-024 |
| R03 | P0 | Paywall 总价、日均价、折扣、划线价计算不一致 | 中 | 价格信任受损，可能涉及合规风险 | PW-001 至 PW-014、PW-043 |
| R04 | P0 | 倒计时、退出弹窗或绕过逻辑可被刷新、本地时间、DOM/cookie 篡改 | 中 | 促销策略失效，Checkout 出现空套餐或错误价格 | PW-015 至 PW-047 |
| R05 | P0 | Checkout 卡号、有效期、CVV、姓名、邮箱等校验不一致 | 高 | 支付失败、重复提交、用户流失 | CK-001 至 CK-044 |
| R06 | P0 | Stripe 拦截、支付超时、断网恢复后状态不明或重复支付意图 | 中 | 订单/支付状态错乱，有重复扣款风险 | Q-045 至 Q-046、CK-018 至 CK-020、X-031 至 X-034 |
| R07 | P1 | 移动 Safari、微信内置浏览器、响应式布局导致 CTA 或输入框不可用 | 中 | 移动端主流流量受损 | X-001 至 X-020 |
| R08 | P1 | locale、货币、时区切换后 Paywall 与 Checkout 金额/文案不一致 | 中 | 跨地区用户误解价格或订阅日期 | Q-049、PW-036 至 PW-047、X-021 至 X-024、S-028 至 S-030 |
| R09 | P2 | 键盘导航、焦点、aria、错误提示对读屏不可用 | 中 | 可访问性体验差，部分用户无法完成购买 | Q-050、X-025 至 X-030 |
| R10 | P0 | 订阅生命周期状态机推断不足，取消、退款、grace、升降级权益错乱 | 中 | 用户权益和账单不一致，客服与合规成本高 | S-001 至 S-030 |

## 风险到用例链路检查

- CSV 字段 `关联风险 ID` 只允许填写 R01-R10。
- `pipeline/run.py` 在生成后执行字段、枚举、风险 ID、步骤编号和用例 ID 唯一性校验。
- 当前校验摘要见 `pipeline/logs/validation_summary.json`。
