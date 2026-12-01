#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交付前文案校验：按目标平台检查字段长度与内容驳回红线。

用法：
  python3 check_copy.py <platform> <field> "<文本>" ["<文本2>" ...]
    platform: taobao | pinduoduo | douyin | jd | xiaohongshu | amazon（支持中文名与常见别名，大小写/首尾空格不敏感）
    field:    国内平台 title | body；亚马逊 item_name | highlight | body
              （body = 详情页/促销正文，只查红线不查长度）

退出码：
  0 = 通过
  1 = 平台或字段不在内置规则库 / 参数错误 —— 不得改用其它平台口径重跑，须如实告知用户
  2 = 硬性问题（超长 / 命中硬红线）—— 必须改写后重跑
  3 = 无硬性问题，但有待复核项（review）—— 逐条按语义判断并在交付中说明结论

词表是 references/platform-rules.md「内容驳回红线」的唯一实现来源；修改任一处须同步另一处。
"""

import json
import re
import sys

sys.dont_write_bytecode = True

ALIASES = {
    "taobao": "taobao", "淘宝": "taobao", "tmall": "taobao", "天猫": "taobao",
    "pinduoduo": "pinduoduo", "pdd": "pinduoduo", "拼多多": "pinduoduo",
    "douyin": "douyin", "抖音": "douyin", "抖店": "douyin", "抖音小店": "douyin",
    "jd": "jd", "jingdong": "jd", "京东": "jd",
    "xiaohongshu": "xiaohongshu", "xhs": "xiaohongshu", "小红书": "xiaohongshu",
    "amazon": "amazon", "亚马逊": "amazon",
}

# 字段长度上限：(上限, 计数方式)。gbk = 汉字/全角计 2、半角计 1；char = 按字符数。
# None 表示该字段合法但不校验长度（如 body）。
FIELDS = {
    "taobao": {"title": (60, "gbk"), "body": None},
    "pinduoduo": {"title": (60, "gbk"), "body": None},
    "douyin": {"title": (60, "gbk"), "body": None},
    "jd": {"title": (60, "gbk"), "body": None},
    "xiaohongshu": {"title": (20, "char"), "body": None},
    "amazon": {"item_name": (75, "char"), "highlight": (125, "char"), "body": None},
}

CN_PLATFORMS = {"taobao", "pinduoduo", "douyin", "jd", "xiaohongshu"}

# ---- 广告法用语（国内平台通用）----
ABS_HARD = re.compile(
    r"最好|最佳|最强|最优|最低价|最便宜|最高级|最先进|最受欢迎|"
    r"全网第一|销量第一|排名第一|行业第一|第一品牌|[Nn][Oo]\.?\s*1|"
    r"顶级|极品|国家级|世界级|宇宙级|销量冠军|"
    r"治愈|疗效|根治|100%\s*有效|永不"
)
# 含“最/第一/独家”但语义需判断的组合（排除常见非绝对化搭配）
ABS_REVIEW = re.compile(
    r"最(?!近|新|后|初|早|晚|终)[\u4e00-\u9fa5]|"
    r"第一(?!次|时间|代|手|天|步骤|批次)[\u4e00-\u9fa5]?|"
    r"独家"
)

# ---- 拼多多：赠品 / 买赠类营销信息 ----
GIFT_SERVICE = r"(?:运费险|退货险|安装|上门|到家|货)"
GIFT_HARD = re.compile(
    r"赠品|附赠|加赠|满赠|买赠|(?:下单|购买|拍下|关注|收藏|进店|即|就)有礼|赠送(?!" + GIFT_SERVICE + r")|"
    r"买\s*[一二两三四五六七八九十\d]+\s*送|"
    r"满\s*\d+\s*[送赠](?!" + GIFT_SERVICE + r")|"
    r"(?:下单|拍下|购买|加|再|即|就)\s*[送赠](?!" + GIFT_SERVICE + r")|"
    r"[送赠]\s*[一二两三四五六七八九十\d]+\s*[件个只把条瓶包盒套份双袋]|"
    r"前\s*\d+\s*[名单位].{0,6}?(?:[送赠]|有礼)"
)
GIFT_REVIEW = re.compile(r"[送赠][\u4e00-\u9fa5]{1,6}|礼品|礼盒|福利")
GIFT_BANNED = {"pinduoduo"}

# ---- 亚马逊：促销 / 主观夸大 / 特殊符号 ----
AMZ_HARD = re.compile(
    r"free\s+shipping|best\s*seller|top\s*rated|hot\s+sale|on\s+sale|for\s+sale|sale\s+price|"
    r"\bsale\b|\bdeals?\b|\d+\s*%\s*off|limited\s+time|clearance|discount|cheapest|"
    r"#\s*1\b|no\.?\s*1\b|100\s*%\s*guarantee",
    re.I,
)
# 单词本身可能是品牌/属性/用途（Hot Pink、Hot Dogs、Garage Sale、Best Choice 品牌），只作待复核
AMZ_REVIEW = re.compile(r"\b(?:best|hot|sales|cheap|bargain|perfect|amazing|guarantee[sd]?)\b", re.I)
AMZ_SYMBOL_HARD = re.compile(r"[!$?{}^~#<>*]")


def gbk_len(text: str) -> int:
    return sum(1 if ord(c) < 128 else 2 for c in text)


def check(platform: str, field: str, text: str) -> dict:
    res = {"text": text, "errors": [], "review": []}
    spec = FIELDS[platform][field]
    if spec:
        limit, unit = spec
        n = gbk_len(text) if unit == "gbk" else len(text)
        res.update(length=n, limit=limit, unit="字符(汉字计2)" if unit == "gbk" else "字符")
        if n > limit:
            res["errors"].append(f"超长：{n}/{limit} {res['unit']}")

    if platform in CN_PLATFORMS:
        hard = [m.group() for m in ABS_HARD.finditer(text)]
        res["errors"] += [f"广告法违规用语：{w}" for w in hard]
        for m in ABS_REVIEW.finditer(text):
            if not any(m.group() in h or h in m.group() for h in hard):
                res["review"].append(f"疑似绝对化用语，按语义判断：{m.group()}")

    if platform in GIFT_BANNED:
        hard = [m.group() for m in GIFT_HARD.finditer(text)]
        res["errors"] += [f"拼多多赠品/买赠红线：{w}" for w in hard]
        for m in GIFT_REVIEW.finditer(text):
            if not any(m.group() in h or h in m.group() for h in hard):
                res["review"].append(f"疑似赠品表述（赠品须删，服务/对象类可留）：{m.group()}")

    if platform == "amazon":
        res["errors"] += [f"亚马逊促销/夸大用语：{m.group()}" for m in AMZ_HARD.finditer(text)]
        res["review"] += [f"可能为主观夸大/促销词，若非品牌/属性/用途须删：{m.group()}"
                          for m in AMZ_REVIEW.finditer(text)]
        sym = AMZ_SYMBOL_HARD.findall(text)
        if sym:
            if field == "item_name":
                res["errors"].append(f"Item Name 禁用特殊符号：{''.join(sorted(set(sym)))}")
            else:
                res["review"].append(f"含特殊符号，确认是否必要：{''.join(sorted(set(sym)))}")
        if re.search(r"[\u4e00-\u9fa5]", text):
            res["review"].append("含中文字符，确认目标站点语言")
    return res


def fail(msg: str, action: str) -> None:
    print(json.dumps({"error": msg, "action": action}, ensure_ascii=False))
    sys.exit(1)


def main():
    if len(sys.argv) < 4:
        fail("参数不足", "用法：check_copy.py <platform> <field> <text...>")
    platform = ALIASES.get(sys.argv[1].strip().lower())
    if not platform:
        fail(f"平台「{sys.argv[1]}」不在内置规则库，不支持自动校验",
             "不要套用其它平台口径重跑；告知用户需按该平台卖家后台实时规则核对，或请用户提供字数/禁用要求")
    field = sys.argv[2].strip().lower()
    if field not in FIELDS[platform]:
        fail(f"{platform} 不支持字段「{sys.argv[2]}」",
             f"可用字段：{', '.join(FIELDS[platform])}；改用正确字段重跑")
    results = [check(platform, field, t) for t in sys.argv[3:]]
    print(json.dumps({"platform": platform, "field": field, "results": results}, ensure_ascii=False, indent=2))
    if any(r["errors"] for r in results):
        sys.exit(2)
    sys.exit(3 if any(r["review"] for r in results) else 0)


if __name__ == "__main__":
    main()
