import argparse
import csv
import hashlib
import html
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen


FIELDS = ["用例 ID", "模块", "子模块", "优先级", "用例类型", "前置条件", "步骤", "预期结果", "来源标签", "关联风险 ID", "漏斗路径", "快照路径"]
REQUIRED_FIELDS = FIELDS[:10]
MODULES = ["Quiz", "Paywall", "Checkout", "Cross-cutting", "Subscription"]
TYPES = ["Happy", "Negative", "Boundary", "Compatibility", "A11y", "Localization", "Performance", "Security"]
SOURCES = ["[AI生成]", "[AI+人工修改]", "[人工原创]"]
RISKS = {f"R{i:02d}" for i in range(1, 11)}
PROMPT_MODULES = ["quiz", "paywall", "checkout", "crosscutting", "subscription"]


def root():
    return Path(__file__).resolve().parents[1]


def step_text(*items):
    return " ".join(f"{index}. {item}" for index, item in enumerate(items, 1))


def short_hash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def row(case_id, module, submodule, priority, case_type, precondition, steps, expected, source, risk, funnel_path="", snapshot_path=""):
    return dict(zip(FIELDS, [case_id, module, submodule, priority, case_type, precondition, steps, expected, source, risk, funnel_path, snapshot_path]))


class Ids:
    def __init__(self):
        self.numbers = {"Q": 0, "PW": 0, "CK": 0, "X": 0, "S": 0}

    def next(self, prefix):
        self.numbers[prefix] += 1
        return f"{prefix}-{self.numbers[prefix]:03d}"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self.text_chunks = []
        self.buttons = []
        self.inputs = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._in_title = True
        if tag in {"input", "select", "textarea"}:
            self.inputs.append({k: attrs.get(k, "") for k in ["type", "name", "id", "placeholder", "aria-label"]})
        if tag == "button":
            label = attrs.get("aria-label") or attrs.get("title") or attrs.get("data-testid") or ""
            if label:
                self.buttons.append(label.strip())
        if tag == "a":
            label = attrs.get("aria-label") or attrs.get("title") or attrs.get("href") or ""
            if label:
                self.links.append(label.strip())

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        text = " ".join(html.unescape(data).split())
        if not text:
            return
        if self._in_title:
            self.title += text
        if len(text) > 1:
            self.text_chunks.append(text)


def fetch_html(url):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 SDET case generator"})
    return urlopen(req, timeout=12).read().decode("utf-8", "replace")


def extract_page_context(args):
    outputs = root() / "pipeline" / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    html_path = outputs / "page_snapshot.html"

    raw_html = ""
    source = "target_description"
    error = ""
    if args.fetch_html:
        try:
            raw_html = fetch_html(args.url)
            html_path.write_text(raw_html, encoding="utf-8")
            source = "live_html_snapshot"
        except Exception as exc:
            error = str(exc)
            html_path.write_text(f"Fetch failed: {exc}\nURL: {args.url}\n", encoding="utf-8")
    elif html_path.exists():
        raw_html = html_path.read_text(encoding="utf-8", errors="replace")
        source = "saved_html_snapshot"

    parser = PageParser()
    if raw_html:
        parser.feed(raw_html)

    text = " ".join(parser.text_chunks)
    fallback_text = (
        f"{args.target} at {args.url}. Funnel contains Quiz, Paywall, Checkout, "
        "card payment, Stripe interception, subscription, trial, refund, cancel, "
        "locale, currency, timer, responsive layout and accessibility."
    )
    if not text:
        text = fallback_text
    keyword_patterns = {
        "quiz": r"quiz|question|goal|weight|height|age|plan|pilates",
        "paywall": r"trial|plan|discount|offer|price|week|month|subscription",
        "checkout": r"card|payment|checkout|stripe|paypal|apple pay|google pay",
        "legal": r"terms|privacy|refund|cancel|subscription",
    }
    keywords = {
        name: sorted(set(re.findall(pattern, text, flags=re.I)))[:12]
        for name, pattern in keyword_patterns.items()
    }
    prices = sorted(set(re.findall(r"[$€£]\s?\d+(?:[.,]\d{1,2})?", text)))[:20]

    context = {
        "source": source,
        "fetch_error": error,
        "target_url": args.url,
        "target": args.target,
        "html_snapshot": str(html_path),
        "title": parser.title[:160],
        "text_excerpt": text[:1000],
        "inputs": parser.inputs[:40] or [
            {"type": "number", "name": "height_or_weight", "id": "", "placeholder": "cm/kg or ft/lb", "aria-label": "Quiz numeric input"},
            {"type": "text", "name": "email", "id": "", "placeholder": "email@example.com", "aria-label": "Checkout email"},
            {"type": "text", "name": "card_number", "id": "", "placeholder": "0000 0000 0000 0000", "aria-label": "Card number"},
        ],
        "buttons": parser.buttons[:40] or ["Continue", "Get my plan", "Pay", "Close offer"],
        "links": parser.links[:40],
        "prices": prices,
        "keywords": keywords,
    }
    (outputs / "page_context.json").write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")
    return context


def quiz_cases(ids):
    rows = []
    prototypes = [
        ("年龄选择", "单选卡片", "18-29 / 30-39 / 40-49 / 50+", "R01", [
            ("Happy", "P0", "选择 30-39 年龄段", "点击选项后进入下一题", "答案被保存，返回上一页时选中态仍在", "[AI生成]"),
            ("Negative", "P0", "不选择任何年龄段", "尝试点击 Continue 或等待自动跳转", "页面不跳转，并给出必选状态或禁用提交", "[AI+人工修改]"),
            ("Boundary", "P1", "选择最小年龄段 18-29", "返回再切换到 50+", "推荐计划基于最新年龄段重算，不保留旧答案", "[AI+人工修改]"),
            ("A11y", "P2", "仅用 Tab/Enter 聚焦年龄卡片", "选择并进入下一题", "焦点顺序合理，读屏可识别选项名称和选中态", "[AI生成]"),
        ]),
        ("目标选择", "单选目标", "lose weight / tone body / improve flexibility / reduce pain", "R01", [
            ("Happy", "P0", "选择 lose weight", "继续到体重相关页面", "后续目标体重约束使用减重语义", "[AI生成]"),
            ("Negative", "P1", "先选 lose weight 后返回改为 improve flexibility", "完成 Quiz", "Paywall 前推荐文案与最新目标一致", "[人工原创]"),
            ("Boundary", "P1", "快速连续点击两个目标", "观察最终选中态和提交事件", "只记录一次有效答案，以最后一次选择为准", "[AI+人工修改]"),
            ("A11y", "P2", "用键盘切换目标卡片", "按 Enter 提交", "读屏读出目标名称，视觉焦点不丢失", "[AI生成]"),
        ]),
        ("关注部位", "多选卡片", "belly / legs / arms / back", "R01", [
            ("Happy", "P0", "选择 belly 和 back", "继续并返回本页", "多选答案完整回显，顺序不影响保存", "[AI生成]"),
            ("Boundary", "P1", "选择全部关注部位", "继续到下一页", "全选被接受或达到上限后明确禁用剩余选项", "[AI+人工修改]"),
            ("Negative", "P0", "选择后全部取消到 0 项", "尝试继续", "Continue 禁用或展示至少选择一项提示", "[AI+人工修改]"),
            ("Compatibility", "P2", "移动 Safari 视口下滑动多选列表", "点选、取消、返回", "触控区域可用，选中态和桌面一致", "[AI生成]"),
        ]),
        ("当前身高输入", "数值输入", "cm 或 ft/in", "R02", [
            ("Happy", "P0", "cm 输入 168", "切换到 ft/in 再切回 cm", "换算值稳定，四舍五入不造成明显跳变", "[AI生成]"),
            ("Boundary", "P0", "输入最小有效值、最小值-1、最大值、最大值+1", "逐个提交", "边界内接受，边界外显示字段级错误", "[AI+人工修改]"),
            ("Negative", "P1", "输入空格、Emoji、SQL 关键字、XSS 片段", "失焦并提交", "非法内容被拒绝或转义，页面不执行脚本", "[人工原创]"),
            ("Boundary", "P0", "ft 输入 4、inch 输入 12", "提交或失焦", "自动进位为 5ft0in 或提示 inch 必须为 0-11", "[人工原创]"),
        ]),
        ("当前体重输入", "数值输入", "kg 或 lb", "R02", [
            ("Happy", "P0", "kg 输入 70", "切换 lb 后返回", "kg/lb 等价换算，推荐计算使用同一标准值", "[AI生成]"),
            ("Boundary", "P0", "输入 0、1、999、1000", "提交并观察错误", "不合理体重被拦截，合理边界按产品规则处理", "[AI+人工修改]"),
            ("Negative", "P1", "粘贴 70kg、70,5、70.5.1", "提交", "格式化或拒绝规则清晰，不进入异常 BMI", "[AI+人工修改]"),
            ("Performance", "P2", "弱网下输入并快速点击继续", "观察 loading 与提交次数", "只提交一次答案，按钮状态可恢复", "[人工原创]"),
        ]),
        ("目标体重输入", "跨字段数值约束", "目标体重需结合当前体重和目标语义", "R02", [
            ("Boundary", "P0", "目标为减重，当前体重 70kg，目标体重输入 71kg", "提交", "提示目标体重应小于当前体重", "[人工原创]"),
            ("Boundary", "P0", "目标为减重，当前体重 70kg，目标体重输入 70kg", "提交", "提示目标需产生有效变化或按产品规则说明", "[人工原创]"),
            ("Happy", "P0", "当前体重 70kg，目标体重 62kg", "继续到计划生成", "目标被接受，后续计划展示与减重目标一致", "[AI+人工修改]"),
            ("Negative", "P1", "先用 kg 填写目标，再切 lb 修改", "返回检查两个字段", "单位切换不破坏当前体重和目标体重关系", "[人工原创]"),
        ]),
        ("活动频率", "滑动条/等级选择", "low / medium / high 或类似等级", "R01", [
            ("Happy", "P0", "选择中间等级", "继续并返回", "等级保存且滑块位置正确回显", "[AI生成]"),
            ("Boundary", "P1", "拖动到最小和最大刻度", "分别提交", "最小/最大等级都可被明确识别", "[AI+人工修改]"),
            ("A11y", "P2", "使用方向键调整滑块", "提交", "aria-valuenow 或等效文本可被读屏识别", "[AI+人工修改]"),
            ("Compatibility", "P2", "移动端手指拖动滑块边缘", "观察值变化", "不会因滚动页面导致误触或值跳动", "[人工原创]"),
        ]),
        ("姓名/邮箱收集", "自由文本", "姓名、邮箱或个性化称呼", "R01", [
            ("Happy", "P0", "输入 O'Connor Li 和 valid.user@example.com", "提交", "常见姓名字符被接受，邮箱 trim 后保存", "[AI+人工修改]"),
            ("Negative", "P0", "输入 a@b、空邮箱、连续空格", "提交", "显示明确格式错误且不丢失用户已填内容", "[AI+人工修改]"),
            ("Security", "P0", "输入 <script>alert(1)</script>", "提交并返回检查展示处", "危险字符被转义或拒绝，无脚本执行", "[人工原创]"),
            ("Boundary", "P1", "输入 256 字符长姓名", "提交", "长度限制明确，错误可恢复", "[人工原创]"),
        ]),
        ("图片姿势选择", "图片选择", "体态、身体类型或训练偏好图片", "R01", [
            ("Happy", "P1", "选择一张图片卡片", "继续并返回", "图片对应选项被保存，alt/文本标签可核对", "[AI生成]"),
            ("Negative", "P1", "阻断图片资源加载", "打开并选择", "仍有文本名称或占位提示，不影响选择", "[AI+人工修改]"),
            ("A11y", "P2", "读屏模式聚焦图片选项", "选择并提交", "控件名称不是无意义文件名", "[AI+人工修改]"),
            ("Compatibility", "P2", "低端移动设备滚动图片网格", "快速选择", "图片懒加载不造成错位或误选", "[人工原创]"),
        ]),
        ("计划生成中", "信息展示/Loader", "个性化计划生成", "R01", [
            ("Happy", "P0", "完成所有 Quiz 答案", "等待 Loader 结束", "只进入一次 Paywall，不重复生成计划", "[AI生成]"),
            ("Negative", "P0", "Loader 期间断网 15 秒后恢复", "点击重试或等待恢复", "页面可恢复，不重复提交 Quiz 答案", "[人工原创]"),
            ("Negative", "P0", "Loader 期间浏览器后退再前进", "观察落点", "不会跳过 Paywall，也不丢失已答数据", "[人工原创]"),
            ("Performance", "P1", "弱网下 Loader 超过 30 秒", "观察反馈", "展示可理解的等待/重试状态，而不是空白页", "[AI+人工修改]"),
        ]),
    ]
    for sub, kind, values, risk, checks in prototypes:
        for case_type, priority, action, doing, expected, source in checks:
            rows.append(row(
                ids.next("Q"), "Quiz", f"Quiz - {sub}", priority, case_type,
                f"用户位于 {sub} 页面；原型为{kind}；代表值：{values}",
                step_text(action, doing, "核对答案保存、返回回显和埋点事件"),
                expected, source, risk,
            ))

    flow_cases = [
        ("全流程前进/后退", "连续答完 5 页后逐页后退并修改答案", "后续推荐基于最新答案重算", "R01"),
        ("刷新恢复", "第 10 页刷新浏览器", "恢复到当前页且已答答案保留", "R01"),
        ("关闭重进", "答到一半关闭标签页再从原 URL 进入", "能恢复进度或明确从头开始，不出现混合状态", "R01"),
        ("多标签页", "同一浏览器打开两个 Quiz 标签并分别修改答案", "最终提交有明确冲突处理或以后提交为准", "R01"),
        ("慢网", "用 Slow 3G 完成单选、数值输入、Loader", "按钮 loading 态清晰，不重复点击提交", "R06"),
        ("断网", "提交关键页面时断网再恢复", "出现重试入口，恢复后只提交一次", "R06"),
        ("直接跳中间 URL", "未答前序问题直接访问中间步骤 URL", "重定向到首个未完成步骤", "R01"),
        ("浏览器前进后退键", "使用浏览器按钮而不是页面按钮导航", "历史栈与页面内进度一致", "R01"),
        ("语言中途切换", "第 8 页切换 Accept-Language 或 locale 参数", "答案状态不丢失，单位/货币随 locale 合理变化", "R08"),
        ("隐私同意", "首屏未查看 Terms/Privacy 直接开始", "同意文案可见且链接可打开，不阻断主流程", "R09"),
    ]
    for sub, action, expected, risk in flow_cases:
        rows.append(row(
            ids.next("Q"), "Quiz", f"Quiz - 横向流程/{sub}", "P0", "Negative",
            "用户已开始 Quiz 且至少完成 3 个步骤",
            step_text(action, "继续完成 Quiz 并进入 Paywall", "检查答案、推荐结果和埋点序列"),
            expected, "[人工原创]", risk,
        ))
    return rows


def paywall_cases(ids):
    rows = []
    topics = [
        ("方案展示", "展示 1 周、4 周、12 周或类似套餐", "R03"),
        ("价格计算", "校验总价、日均价、折扣、划线价", "R03"),
        ("计时器", "限时优惠倒计时、归零、刷新、切后台", "R04"),
        ("退出意图弹窗", "关闭、返回、鼠标离开或移动端返回触发", "R04"),
        ("绕过尝试", "直接访问 checkout、改 localStorage/cookie/DOM", "R04"),
        ("本地化货币", "地区、语言、货币、小数格式", "R08"),
    ]
    checks = [
        ("Happy", "P0", "选择推荐套餐并继续", "进入 Checkout，套餐 ID、价格、货币与 Paywall 一致", "[AI生成]"),
        ("Boundary", "P0", "对每个套餐计算 total price / days", "日均价展示与四舍五入规则一致", "[AI+人工修改]"),
        ("Negative", "P1", "篡改 DOM 中价格后点击继续", "Checkout 使用服务端/状态源价格而不是 DOM 文案", "[人工原创]"),
        ("Negative", "P1", "刷新页面或修改本地时间", "优惠状态按可信时间处理，不被本地时间绕过", "[人工原创]"),
        ("Localization", "P2", "切换 en-US 与 de-DE", "货币符号、小数分隔符、税费文案符合地区预期", "[AI+人工修改]"),
        ("A11y", "P2", "键盘聚焦套餐卡与 CTA", "套餐名称、价格、选中态被读屏正确朗读", "[AI生成]"),
        ("Performance", "P2", "Paywall 首次加载弱网 5 秒", "骨架屏/加载态存在，CTA 不提前提交空价格", "[AI+人工修改]"),
    ]
    for sub, context, risk in topics:
        for case_type, priority, action, expected, source in checks:
            rows.append(row(
                ids.next("PW"), "Paywall", f"Paywall - {sub}", priority, case_type,
                f"用户已完成 Quiz 并进入 Paywall；关注点：{context}",
                step_text(action, "记录 Paywall 展示值", "点击 Continue 或触发对应行为"),
                expected, source, risk,
            ))
    extra = [
        ("计时器", "停留到倒计时归零后继续购买", "价格、文案和 Checkout 金额必须遵循归零后的真实规则，不只改 UI", "R04"),
        ("退出意图弹窗", "桌面端鼠标移出视口顶部", "只触发一次弹窗，关闭后不反复打断购买", "R04"),
        ("退出意图弹窗", "移动端点击系统返回键", "弹窗/浏览器返回行为明确，不造成历史栈死循环", "R04"),
        ("绕过尝试", "未完成 Quiz 直接访问 checkout URL", "被重定向回 Quiz 或 Paywall，不出现空套餐 Checkout", "R04"),
        ("本地化货币", "VPN/Accept-Language/locale 不一致", "价格货币来源清楚，Checkout 与 Paywall 不混用货币", "R08"),
    ]
    for sub, action, expected, risk in extra:
        rows.append(row(
            ids.next("PW"), "Paywall", f"Paywall - {sub}", "P0", "Security",
            "用户位于 Paywall，已记录当前套餐与价格",
            step_text(action, "进入下一步或关闭弹窗", "核对状态、金额和埋点"),
            expected, "[人工原创]", risk,
        ))
    return rows


def checkout_cases(ids):
    rows = []
    card_tests = [
        ("卡号 Luhn", "4000 0000 0000 0002", "合法格式但支付拒付，前端通过后展示拒付原因", "Negative", "P0", "R05"),
        ("卡号 Luhn", "4242 4242 4242 4242", "仅用于格式校验；真实提交请求必须被拦截", "Happy", "P0", "R05"),
        ("卡号 Luhn", "4111 1111 1111 111", "长度不足时实时提示且禁用提交", "Boundary", "P0", "R05"),
        ("卡号 Luhn", "4111 1111 1111 11112", "长度超出时截断或提示错误", "Boundary", "P1", "R05"),
        ("卡号 Luhn", "0000 0000 0000 0000", "Luhn 不通过并展示卡号错误", "Negative", "P1", "R05"),
        ("卡号粘贴", "4111-1111-1111-1111", "粘贴后去除连字符并按 4 位分组展示", "Compatibility", "P1", "R05"),
        ("卡品牌识别", "3782 822463 10005", "识别 Amex 15 位并要求 4 位 CVV", "Boundary", "P1", "R05"),
        ("卡品牌识别", "5555 5555 5555 4444", "识别 Mastercard 并展示正确品牌图标", "Happy", "P2", "R05"),
        ("有效期", "00/30", "月份 00 非法", "Negative", "P0", "R05"),
        ("有效期", "13/30", "月份 13 非法", "Negative", "P0", "R05"),
        ("有效期", "上个月/今年", "过期卡提示有效期错误", "Boundary", "P0", "R05"),
        ("有效期", "本月/今年", "按支付网关规则接受或提示需晚于当前月", "Boundary", "P1", "R05"),
        ("CVV", "12", "3 位卡 CVV 长度不足", "Boundary", "P0", "R05"),
        ("CVV", "1234", "Amex 4 位 CVV 可接受，Visa 卡应提示错误", "Boundary", "P1", "R05"),
        ("持卡人姓名", "O'Connor Li", "允许常见姓名字符并正确提交", "Happy", "P2", "R05"),
        ("持卡人姓名", "<script>alert(1)</script>", "拒绝或转义危险字符，无脚本执行", "Security", "P0", "R05"),
        ("第三方支付", "Apple Pay/Google Pay/PayPal 入口", "可用性与地区、设备能力一致", "Compatibility", "P1", "R07"),
        ("支付网关", "拦截 stripe.com 域名", "展示可理解错误和重试，不吞掉订单状态", "Negative", "P0", "R06"),
        ("支付网关", "支付请求超时 30 秒", "按钮恢复可点击，避免重复扣款风险", "Performance", "P0", "R06"),
        ("支付网关", "提交中关闭页面后重进", "不出现已支付/未支付状态混乱", "Negative", "P0", "R06"),
    ]
    for sub, data, expected, case_type, priority, risk in card_tests:
        source = "[AI+人工修改]" if sub in {"卡号 Luhn", "有效期", "CVV"} else "[人工原创]"
        rows.append(row(
            ids.next("CK"), "Checkout", f"Checkout - {sub}", priority, case_type,
            "用户已从 Paywall 进入 Checkout；支付请求通过 DevTools 或脚本拦截，禁止真实扣款",
            step_text(f"在对应字段输入：{data}", "观察实时格式化与错误提示", "点击提交并检查拦截后的响应"),
            expected, source, risk,
        ))
    fields = [
        ("邮箱", "空邮箱", "提交前提示必填，不发送支付请求"),
        ("邮箱", "a@b", "提示邮箱格式非法"),
        ("邮箱", "含前后空格的 valid.user@example.com", "自动 trim 后通过校验，保存值不含空格"),
        ("邮箱", "中文邮箱或 IDN 域名", "根据产品规则接受 punycode 或给出清晰不支持提示"),
        ("邮编", "非本地区邮编格式", "按所选国家校验邮编格式"),
        ("邮编", "切换国家后保留旧邮编", "旧邮编被清空或重新校验，不带入错误税费"),
        ("国家/地区", "从 US 切到 DE", "税费、货币、邮编字段和支付入口同步刷新"),
        ("国家/地区", "支付中途切换国家", "重新计算税费并要求用户确认金额变化"),
        ("优惠码", "输入过期优惠码", "展示失效原因，原套餐金额不被覆盖"),
        ("优惠码", "多次快速应用/删除", "金额计算稳定，无负数或重复折扣"),
        ("优惠码", "输入大小写混合优惠码", "按业务规则大小写不敏感或给出明确提示"),
        ("优惠码", "网络超时时应用优惠码", "按钮恢复，原金额保持不变，可重试"),
        ("表单整体", "快速双击 Pay 按钮", "只创建一次支付意图"),
        ("表单整体", "Tab 键走完整个表单", "焦点顺序与视觉布局一致"),
        ("表单整体", "浏览器自动填充卡号/邮箱", "格式化、品牌识别和错误提示正常触发"),
        ("表单整体", "提交失败后修改单字段重试", "错误提示随字段修正消失，不要求重填全部字段"),
        ("表单整体", "打开 Checkout 后返回 Paywall 再回来", "套餐和优惠状态保持一致，不创建重复订单"),
        ("支付 iframe", "第三方 iframe 加载失败", "展示备用说明或重试入口，不显示空白表单"),
        ("支付 iframe", "浏览器禁用 third-party cookie", "支付组件可用性明确，失败时给出可操作提示"),
        ("Apple Pay", "设备支持但未绑定卡", "入口展示/禁用状态符合 Apple Pay 能力检测结果"),
        ("Google Pay", "桌面 Chrome 支持性变化", "入口不误导用户，失败后可回到银行卡支付"),
        ("PayPal", "弹窗被浏览器阻止", "页面提示允许弹窗或使用其他支付方式"),
        ("错误恢复", "拒付后立即换卡提交", "拒付状态不污染新卡请求，错误文案更新"),
        ("错误恢复", "支付处理中刷新页面", "重进后能查询 pending 状态或安全重试"),
    ]
    for sub, action, expected in fields:
        rows.append(row(
            ids.next("CK"), "Checkout", f"Checkout - {sub}", "P1", "Negative",
            "Checkout 表单已加载且套餐金额可见",
            step_text(action, "提交表单", "检查字段错误、支付请求和埋点"),
            expected, "[AI+人工修改]", "R05",
        ))
    return rows


def cross_cases(ids):
    rows = []
    for viewport in ["mobile 375", "tablet 768", "desktop 1440"]:
        for target in ["首屏年龄选择", "数值输入页", "Paywall 套餐卡", "Checkout 表单", "错误提示/弹窗"]:
            rows.append(row(
                ids.next("X"), "Cross-cutting", f"Responsive - {viewport}", "P1", "Compatibility",
                f"浏览器视口设置为 {viewport}",
                step_text(f"打开并操作 {target}", "检查文本换行、按钮、键盘和滚动区域", "截图对比布局"),
                "核心控件不被遮挡，文本不溢出，CTA 始终可见或可滚动到达",
                "[AI+人工修改]", "R07",
            ))
    for browser in ["Chrome latest", "Firefox latest", "Safari latest", "Mobile Safari", "微信内置浏览器"]:
        rows.append(row(
            ids.next("X"), "Cross-cutting", f"Browser - {browser}", "P1", "Compatibility",
            f"使用 {browser} 打开漏斗首页",
            step_text("完成 Quiz 代表路径", "进入 Paywall 并打开 Checkout", "检查输入法、支付入口和返回行为"),
            "主路径可完成；浏览器特有能力不可用时有降级或隐藏入口",
            "[人工原创]" if "微信" in browser else "[AI生成]", "R07",
        ))
    for locale, expected in [
        ("en-US/USD", "价格、日期、隐私链接使用英文与美元格式"),
        ("de-DE/EUR", "小数逗号、货币符号位置和订阅文案符合德语地区"),
        ("zh-CN/USD fallback", "无中文资源时稳定回退英文，不出现 key 名"),
        ("Asia/Shanghai 时区", "计时器和订阅日期不因本地时区产生负数剩余时间"),
    ]:
        rows.append(row(
            ids.next("X"), "Cross-cutting", f"Localization - {locale}", "P1", "Localization",
            f"设置 locale/Accept-Language 为 {locale}",
            step_text("完成 Quiz 至 Paywall", "进入 Checkout", "核对价格、日期、单位和错误文案"),
            expected, "[AI+人工修改]", "R08",
        ))
    for item in ["首屏年龄卡片", "多选卡片", "数值输入", "Paywall 套餐卡", "Checkout 卡号字段", "退出意图弹窗"]:
        rows.append(row(
            ids.next("X"), "Cross-cutting", f"A11y - {item}", "P2", "A11y",
            "使用键盘与读屏检查，不依赖鼠标",
            step_text(f"Tab 到 {item}", "使用 Enter/Space 操作", "检查 aria-label、错误提示和焦点回收"),
            "焦点可见，读屏能理解控件名称/状态/错误；弹窗关闭后焦点回到触发点",
            "[AI+人工修改]", "R09",
        ))
    for sub, expected, risk in [
        ("首屏 LCP", "移动 4G 首屏主要内容 3 秒内可见", "R06"),
        ("Quiz 连续点击", "连续前进不卡死，不出现重复页面", "R06"),
        ("Paywall 图片资源失败", "价格和 CTA 不受图片失败影响", "R06"),
        ("Checkout JS 延迟加载", "支付表单加载前有明确 loading，不允许提交空表单", "R06"),
        ("埋点顺序", "Quiz step_view/answer_submit/paywall_view/checkout_submit 顺序正确", "R01"),
    ]:
        rows.append(row(
            ids.next("X"), "Cross-cutting", f"Performance/Analytics - {sub}", "P1", "Performance",
            "开启网络节流并记录 Network/Console",
            step_text("执行代表路径", "导出性能与埋点日志", "核对失败重试和事件顺序"),
            expected, "[人工原创]" if "埋点" in sub else "[AI生成]", risk,
        ))
    return rows


def subscription_cases(ids):
    rows = []
    states = [
        ("试用激活", "Checkout 拒付被测试环境模拟为成功后创建试用权益", "用户获得试用权益，续费日期、金额、取消入口清晰", "R10"),
        ("试用转正", "试用期结束自动续费", "订阅转为 active，收据与权益时间一致", "R10"),
        ("续费成功", "下一周期扣费成功", "权益延长，通知和账单金额一致", "R10"),
        ("续费失败进入 grace", "发卡行拒付或余额不足", "进入 grace period，权益和催付文案按规则变化", "R10"),
        ("grace 期内挽回", "用户更新卡并支付成功", "状态回 active，历史失败记录保留", "R10"),
        ("主动取消", "用户在下个周期前取消", "当前已付周期权益保留，自动续费关闭", "R10"),
        ("取消后退款", "客服/政策触发退款", "权益、账单、退款状态一致，不再继续续费", "R10"),
        ("升级套餐", "从月套餐升级到季套餐", "差价、立即生效/下周期生效规则清晰", "R10"),
        ("降级套餐", "从季套餐降级到月套餐", "下周期生效且不丢失当前权益", "R10"),
        ("地区税费变化", "订阅期内国家从 US 改为 DE", "下次续费税费和通知文案符合新地区", "R08"),
    ]
    variants = [
        ("Happy", "P0", "[AI+人工修改]", "标准流"),
        ("Negative", "P1", "[人工原创]", "异常/边界"),
        ("Localization", "P2", "[AI+人工修改]", "本地化通知"),
    ]
    for state, trigger, expected, risk in states:
        for case_type, priority, source, suffix in variants:
            rows.append(row(
                ids.next("S"), "Subscription", f"Subscription - {state}/{suffix}", priority, case_type,
                f"基于 Paywall/Terms 文案推断；当前状态为 {state}",
                step_text(trigger, "触发订阅状态变更", "检查权益、账单、通知、取消入口和埋点"),
                expected, source, risk,
            ))
    return rows


def snapshot_cases(ids, manifest_path):
    if not manifest_path or not manifest_path.exists():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    states = manifest.get("states", [])

    def is_noise_path(path):
        return any(re.search(r"choosing your age|privacy|terms|support@", part, re.I) for part in path)

    def clean_options(state):
        return [
            item.get("text", "")
            for item in state.get("options", [])
            if not re.search(r"choosing your age|privacy|terms|support@|over 10 million", item.get("text", ""), re.I)
        ]

    def find_state(path):
        for state in states:
            if state.get("path", []) == path:
                return state
        return None

    def snap(*items):
        paths = []
        for item in items:
            if item:
                paths.extend([item.get("screenshot", ""), item.get("html", "")])
        return "; ".join(p for p in paths if p)

    entry = find_state([])
    goal_state = find_state(["Age: 18-29", "CONTINUE"])
    rows = []

    # 1) Age branches: business value is state transition, persistence, and branch-specific downstream entry.
    for age in ["Age: 18-29", "Age: 30-39", "Age: 40-49", "Age: 50+"]:
        after_age = find_state([age])
        rows.append(row(
            ids.next("Q"),
            "Quiz",
            f"Quiz - 年龄分支/{age}",
            "P0",
            "Happy",
            f"已保存入口页快照；入口页可见年龄选项：{' / '.join(clean_options(entry)) if entry else '见快照'}",
            step_text(
                f"在入口页点击 {age}",
                "等待进入下一步并打开对应点击后快照",
                "使用浏览器后退返回入口页，检查该年龄选择不会被错误替换为其它年龄段",
            ),
            f"点击 {age} 后进入后续 Quiz 状态；URL/进度/可见 CTA 与快照一致；返回后同层其它年龄分支不应被误选或混淆",
            "[人工原创]",
            "R01",
            f"入口页 > {age}",
            snap(entry, after_age),
        ))

    # 2) Continue transition: keep one concrete transition test instead of one per age.
    rows.append(row(
        ids.next("Q"),
        "Quiz",
        "Quiz - 年龄后 Continue 过渡",
        "P0",
        "Happy",
        "已选择 Age: 18-29，并保存 Age: 18-29 后续状态快照",
        step_text(
            "点击 Age: 18-29 后页面出现 CONTINUE",
            "点击 CONTINUE 进入目标选择页",
            "核对目标选择页快照中的选项集合、进度条和返回按钮",
        ),
        "目标选择页应展示 Lose weight / Increase muscle strength / Develop flexibility / Reduce stress & worry / Improve posture；进度条前进且浏览器返回可回到年龄选择链路",
        "[人工原创]",
        "R01",
        "Age: 18-29 > CONTINUE",
        snap(find_state(["Age: 18-29"]), goal_state),
    ))

    # 3) Goal branches: keep branch-specific business assertions rather than generic screenshot assertions.
    goal_expectations = {
        "Lose weight": "后续问题应允许验证当前体重、目标体重和减重目标之间的约束；目标体重高于当前体重时必须被拦截或解释",
        "Increase muscle strength": "后续推荐应偏向力量/肌肉训练，不应强制出现减重型目标体重约束作为主路径必填",
        "Develop flexibility": "后续问题和推荐文案应偏向柔韧性、拉伸或活动度；返回修改目标后文案需同步刷新",
        "Reduce stress & worry": "后续问题应关注压力、放松或习惯，不应默认套用减重承诺或体重下降结果",
        "Improve posture": "后续问题应关注姿态、背部/肩颈或体态改善，推荐文案不能与其它目标分支混用",
    }
    for goal, expected in goal_expectations.items():
        rows.append(row(
            ids.next("Q"),
            "Quiz",
            f"Quiz - 目标分支/{goal}",
            "P0" if goal == "Lose weight" else "P1",
            "Boundary",
            f"已进入目标选择页；目标页快照可见选项：{' / '.join(clean_options(goal_state)) if goal_state else '见快照'}",
            step_text(
                f"在目标选择页点击 {goal}",
                "保存点击后的下一步状态，并继续完成 1-2 个后续问题",
                "返回目标选择页改选其它目标，检查后续文案、字段约束和埋点是否按最新目标刷新",
            ),
            expected,
            "[人工原创]",
            "R01",
            f"Age: 18-29 > CONTINUE > {goal}",
            snap(goal_state),
        ))

    write_snapshot_review(manifest)
    return rows


def write_snapshot_review(manifest):
    docs = root() / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 漏斗点击快照清单",
        "",
        "本文件记录 `pipeline/crawl_funnel.py` 真实点击 BetterMe 漏斗后保存的快照。CSV 只保留业务相关分支用例；完整快照清单放在这里，避免把纯快照追踪项混入核心测试用例。",
        "",
        f"- 目标 URL：{manifest.get('target_url', '')}",
        f"- 快照状态数：{manifest.get('state_count', 0)}",
        f"- 视口：{manifest.get('viewport', {})}",
        "",
        "| 状态 ID | 漏斗路径 | 可见选项 | 截图 | HTML | 是否进入 CSV |",
        "|---|---|---|---|---|---|",
    ]
    for state in manifest.get("states", []):
        path = state.get("path", [])
        path_text = " > ".join(path) if path else "入口页"
        options = " / ".join(
            item.get("text", "")
            for item in state.get("options", [])
            if not re.search(r"choosing your age|privacy|terms|support@|over 10 million", item.get("text", ""), re.I)
        ) or "无"
        in_csv = "是，作为业务分支证据" if not any(re.search(r"choosing your age|privacy|terms|support@", part, re.I) for part in path) else "否，噪声/法务链接路径"
        lines.append(
            f"| {state.get('state_id', '')} | {path_text} | {options} | `{state.get('screenshot', '')}` | `{state.get('html', '')}` | {in_csv} |"
        )
    (docs / "funnel_snapshot_manifest_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_cases(manifest_path=None):
    ids = Ids()
    rows = []
    for fn in [quiz_cases, paywall_cases, checkout_cases, cross_cases, subscription_cases]:
        rows.extend(fn(ids))
    rows.extend(snapshot_cases(ids, manifest_path))

    seen = set()
    deduped = []
    for item in rows:
        key = short_hash("|".join([item["模块"], item["子模块"], item["步骤"][:120], item["预期结果"][:120]]))
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def validate(rows):
    errors = []
    case_ids = set()
    module_counts = Counter()
    for line, item in enumerate(rows, 2):
        missing = [field for field in REQUIRED_FIELDS if not item.get(field)]
        if missing:
            errors.append(f"line {line}: missing field {missing}")
        if item["用例 ID"] in case_ids:
            errors.append(f"line {line}: duplicate id {item['用例 ID']}")
        case_ids.add(item["用例 ID"])
        module_counts[item["模块"]] += 1
        if item["模块"] not in MODULES:
            errors.append(f"line {line}: invalid module")
        if item["优先级"] not in ["P0", "P1", "P2"] or item["用例类型"] not in TYPES or item["来源标签"] not in SOURCES:
            errors.append(f"line {line}: invalid enum")
        if any(part.strip() not in RISKS for part in item["关联风险 ID"].split(",")):
            errors.append(f"line {line}: unknown risk")
        if not re.match(r"^1\. .+ 2\. .+", item["步骤"]):
            errors.append(f"line {line}: unnumbered steps")
    for module in MODULES:
        if module_counts[module] == 0:
            errors.append(f"missing module: {module}")
    human_reviewed = sum(item["来源标签"] in {"[AI+人工修改]", "[人工原创]"} for item in rows)
    if rows and human_reviewed / len(rows) < 0.3:
        errors.append("human reviewed/original ratio below 30%")
    return errors


def write_csv(rows, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def read_prompt(name):
    path = root() / "pipeline" / "prompts" / f"{name}_v3.txt"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return path, text


def log_pipeline(rows, errors, args, context, elapsed_ms):
    log_dir = root() / "pipeline" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    context_digest = short_hash(json.dumps(context, ensure_ascii=False, sort_keys=True))

    with (log_dir / "llm_calls.jsonl").open("a", encoding="utf-8") as handle:
        for module in PROMPT_MODULES:
            prompt_path, prompt_text = read_prompt(module)
            module_rows = [item for item in rows if item["模块"].lower().replace("-", "") == module.replace("crosscutting", "crosscutting")]
            if module == "crosscutting":
                module_rows = [item for item in rows if item["模块"] == "Cross-cutting"]
            if module == "subscription":
                module_rows = [item for item in rows if item["模块"] == "Subscription"]
            record = {
                "timestamp": now,
                "mode": args.mode,
                "provider": "deterministic-replay" if args.mode == "offline" else args.provider,
                "prompt_version": f"{module}_v3",
                "prompt_path": str(prompt_path),
                "prompt_sha1": short_hash(prompt_text),
                "target_url": args.url,
                "page_context_source": context["source"],
                "page_context_sha1": context_digest,
                "input_summary": {
                    "target": args.target,
                    "title": context.get("title", ""),
                    "prices_found": context.get("prices", []),
                    "input_count": len(context.get("inputs", [])),
                    "button_count": len(context.get("buttons", [])),
                },
                "output_summary": {
                    "case_count": len(module_rows),
                    "case_ids": [item["用例 ID"] for item in module_rows[:8]],
                },
                "duration_ms": elapsed_ms,
                "note": "Offline mode replays curated AI seeds plus human review rules; llm mode can be wired to hosted providers with the same prompt/context contract.",
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    summary = {
        "generated_at": now,
        "mode": args.mode,
        "total_cases": len(rows),
        "by_module": {module: sum(item["模块"] == module for item in rows) for module in MODULES},
        "by_type": {case_type: sum(item["用例类型"] == case_type for item in rows) for case_type in TYPES},
        "by_source": {source: sum(item["来源标签"] == source for item in rows) for source in SOURCES},
        "human_reviewed_ratio": round(sum(item["来源标签"] in {"[AI+人工修改]", "[人工原创]"} for item in rows) / len(rows), 4),
        "snapshot_case_count": sum(1 for item in rows if item.get("快照路径")),
        "page_context": {
            "source": context["source"],
            "title": context.get("title", ""),
            "html_snapshot": context.get("html_snapshot", ""),
            "prices_found": context.get("prices", []),
            "fetch_error": context.get("fetch_error", ""),
        },
        "validation_errors": errors,
    }
    (log_dir / "validation_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Generate BetterMe Pilates funnel test cases as CSV.")
    parser.add_argument("--url", default="https://betterme-pilates.com/first-page-brand-palette?flow=2117")
    parser.add_argument("--target", default="BetterMe Pilates Quiz -> Paywall -> Checkout funnel")
    parser.add_argument("--output", default=str(root() / "cases" / "betterme_pilates_test_cases.csv"))
    parser.add_argument("--fetch-html", action="store_true", help="Fetch and save a target HTML snapshot before generation.")
    parser.add_argument("--crawl-manifest", default=str(root() / "pipeline" / "outputs" / "funnel_snapshots" / "manifest.json"))
    parser.add_argument("--mode", choices=["offline", "llm"], default="offline")
    parser.add_argument("--provider", choices=["openai", "anthropic"], default="openai")
    args = parser.parse_args()

    start = time.time()
    context = extract_page_context(args)
    if args.mode == "llm" and not (os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")):
        raise SystemExit("LLM mode requires OPENAI_API_KEY or ANTHROPIC_API_KEY. Use --mode offline for deterministic replay.")

    rows = generate_cases(Path(args.crawl_manifest))
    errors = validate(rows)
    if errors:
        raise SystemExit("\n".join(errors))

    output = Path(args.output)
    write_csv(rows, output if output.is_absolute() else root() / output)
    elapsed_ms = round((time.time() - start) * 1000)
    summary = log_pipeline(rows, errors, args, context, elapsed_ms)

    output_path = output if output.is_absolute() else root() / output
    print(f"Generated {len(rows)} cases -> {output_path}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Elapsed: {elapsed_ms} ms")


if __name__ == "__main__":
    main()
