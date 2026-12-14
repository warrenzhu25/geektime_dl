# coding=utf8
import pytest

from geektime_dl.topics import topic_tier


@pytest.mark.parametrize("title,tier", [
    ("Claude Code 工程化实战", 0),
    ("AI 大模型实战高手课", 0),
    ("MCP & A2A 前沿实战", 0),
    ("Tony Bai · Go语言第一课", 2),
    ("Linux性能优化实战", 1),
    ("分布式协议与算法实战", 1),
    ("从0开始学架构", 1),
    ("陈天 · Rust 编程第一课", 2),
    ("Kafka核心技术与实战", 2),
    ("Spark性能调优实战", 2),
    ("Java核心技术面试精讲", 2),
    ("技术管理实战36讲", 3),
    ("后端工程师的高阶面经", 3),
])
def test_topic_tier(title, tier):
    assert topic_tier(title) == tier
