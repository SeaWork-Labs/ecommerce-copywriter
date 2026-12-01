#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
电商商品标题生成器
根据产品信息自动生成多个高转化率的商品标题
"""

import os
import sys
import json
from typing import List, Dict

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_copy import ALIASES, GIFT_BANNED, GIFT_HARD, GIFT_REVIEW, check  # noqa: E402

# 本脚本只为国内平台生成标题草稿；亚马逊按 references/platform-rules.md 字段结构手写
SUPPORTED = {"taobao", "pinduoduo", "douyin"}

def generate_titles(product_info: Dict) -> List[str]:
    """
    根据产品信息生成标题
    
    Args:
        product_info: 包含 product_name, selling_points, target_audience, 
                     promotion, platform 等信息的字典
    
    Returns:
        生成的标题列表
    """
    titles = []
    
    product_name = product_info.get('product_name', '产品')
    selling_points = product_info.get('selling_points', [])
    target_audience = product_info.get('target_audience', '')
    promotion = product_info.get('promotion', '')
    platform = product_info['platform']
    # 禁赠品平台：促销信息含赠品/买赠或疑似赠品表述时整体丢弃
    if platform in GIFT_BANNED and (GIFT_HARD.search(promotion) or GIFT_REVIEW.search(promotion)):
        promotion = ''
    
    # 淘宝标题模板（60 字符）
    if platform == 'taobao':
        templates = [
            f"【买 1 送 3】新款{product_name}{' '.join(selling_points[:2])} {target_audience} 限时特惠",
            f"冬季{product_name} {selling_points[0] if selling_points else ''}+ 热销{target_audience} 今天下单立减",
            f"{target_audience}必备！{product_name} {selling_points[0] if selling_points else ''} 现货速发",
            f"【{promotion}】{product_name} {' '.join(selling_points[:3])} 包邮",
        ]
    
    # 拼多多标题（简单直接）
    elif platform == 'pinduoduo':
        templates = [
            f"9.9 包邮 {product_name} {selling_points[0] if selling_points else ''} 特价",
            f"{'【' + promotion + '】' if promotion else ''}{product_name} 限时抢购 手慢无",
            f"{product_name} {selling_points[0] if selling_points else ''} {target_audience} 首选",
        ]
    
    # 抖音标题（场景化）
    elif platform == 'douyin':
        templates = [
            f"冬天怕冷？{product_name}让你暖一整天！{selling_points[0] if selling_points else ''}",
            f"还在为{target_audience}烦恼？这款{product_name}帮你解决！",
            f"用了{product_name}才知道，{selling_points[0] if selling_points else ''}这么重要！",
        ]
    
    titles.extend(" ".join(t.split()) for t in templates)
    return titles


def main():
    if len(sys.argv) < 2:
        print(json.dumps({
            "error": "请提供产品信息 JSON",
            "example": {
                "product_name": "保暖内衣",
                "selling_points": ["加绒加厚", "发热", "防静电"],
                "target_audience": "男士",
                "promotion": "买一送一",
                "platform": "taobao"
            }
        }, ensure_ascii=False))
        sys.exit(1)
    
    try:
        product_info = json.loads(sys.argv[1])
        platform = ALIASES.get(str(product_info.get('platform', 'taobao')).strip().lower())
        if platform not in SUPPORTED:
            print(json.dumps({
                "error": f"平台「{product_info.get('platform')}」无内置标题草稿模板",
                "action": ("规则库已覆盖的平台（京东/小红书/亚马逊）：按 references/platform-rules.md 手写后用 check_copy.py 校验"
                           if platform else "该平台不在规则库：不要套用其它平台口径，如实告知用户以该平台后台规则为准"),
            }, ensure_ascii=False))
            sys.exit(1)
        product_info['platform'] = platform
        titles = generate_titles(product_info)
        
        result = {
            "product_name": product_info.get('product_name', '产品'),
            "platform": product_info.get('platform', '通用'),
            "titles": titles,
            # 草稿须经校验：errors 非空必须改写；review 非空须按语义判断
            "checks": [check(platform, "title", t) for t in titles],
            "tips": [
                "标题前 10 个字最关键（移动端展示）",
                "避免使用违规词（最、第一、国家级等）",
                "包含热搜词提升搜索曝光"
            ]
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        
    except json.JSONDecodeError as e:
        print(json.dumps({"error": f"JSON 解析错误：{str(e)}"}))
        sys.exit(1)
    except Exception as e:
        print(json.dumps({"error": f"生成失败：{str(e)}"}))
        sys.exit(1)


if __name__ == "__main__":
    main()
