# coding=utf8
"""
课程主题分档：决定下载顺序（AI → 架构/性能/Linux → 语言与数据工具 → 其他）
"""

import re

TIER_NAMES = {
    0: 'AI / Agent',
    1: '架构 / 性能 / Linux / 系统',
    2: '编程语言 / 数据工具',
    3: '管理 / 职场 / 其他',
}

# AI 要区分大小写，避免匹配 "Bai" 之类
_AI = re.compile(
    r'(?<![A-Za-z])AI(?![a-z])|Agent|Claude|MCP|A2A|大模型|RAG|LangChain|'
    r'OpenClaw|DeepSeek|Harness|PyTorch|深度学习|机器学习|人工智能|推荐系统|'
    r'ChatGPT')

_OTHER = re.compile(
    r'管理|领导力|职场|晋升|财富|跑步|法律|访谈|产品实战|技术与商业|工作法|'
    r'进阶攻略|面试现场|面经|代码精进|研发效率|CTO|左耳听风|区块链')

_LANG_TOOL = re.compile(
    r'Rust|Python|Go\s*语言|Go语言|Go\s*并发|Go\s*语言项目|Tony Bai|Java|'
    r'JVM|C\+\+|Spark|Kafka|Redis|MySQL|SQL|大数据|数据分析|正则|Vim|'
    r'编译原理|OpenResty|Tomcat|前端|算法|数学|线性代数|大规模数据处理', re.I)


def topic_tier(title: str) -> int:
    """按标题关键词返回主题档位，数字越小越优先；未命中默认归入架构/系统档"""
    if _AI.search(title):
        return 0
    if _OTHER.search(title):
        return 3
    if '分布式' in title:
        return 1
    if _LANG_TOOL.search(title):
        return 2
    return 1
