# coding=utf8
"""
文章 HTML 清洗：修复原文里未转义的代码泛型、统一代码缩进、去掉 Kindle 不友好或不合规的结构
"""

import re
from typing import Dict

from lxml import etree, html as lhtml

# 代码块里允许保留的真实标签，其余形如 <string, unknown> 的内容都是代码文本
_CODE_TAGS = {'pre', 'code', 'span', 'br', 'a', 'strong', 'b', 'em', 'i'}

# 正文允许的标签，未知标签（center、line 等）只保留内容
_ALLOWED_TAGS = {
    'a', 'abbr', 'b', 'blockquote', 'br', 'caption', 'cite', 'code', 'col',
    'colgroup', 'dd', 'del', 'div', 'dl', 'dt', 'em', 'figcaption', 'figure',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'i', 'img', 'ins', 'li', 'mark',
    'ol', 'p', 'pre', 'q', 's', 'small', 'span', 'strong', 'sub', 'sup',
    'table', 'tbody', 'td', 'tfoot', 'th', 'thead', 'tr', 'u', 'ul',
}

# 整个删除的标签（视频等无法在 Kindle 里播放，脚本无意义）
_DROP_TAGS = {'video', 'audio', 'source', 'script', 'style', 'iframe',
              'object', 'embed', 'noscript', 'svg'}

_INVISIBLE = re.compile('[​‌‍⁠﻿︎️]')

# 字体里没有的 emoji / 图形符号，直接删除（保留 ✓ U+2713 等字体里有的字符）
_EMOJI = re.compile(
    '[\U0001F000-\U0001FAFF'   # 各类 emoji、旗帜、扩展符号
    '\u2600-\u26FF'            # 杂项符号 ☔ ⚡ ⭐
    '\u2700-\u2712\u2714-\u27BF'  # 装饰符号（保留 ✓ U+2713）
    '\u2B00-\u2BFF'            # 杂项箭头与星形
    '\u23E9-\u23FF'            # ⏳ ⏰ 等
    '\u20E3\u2049\u203C]')

# 字体里没有的常见符号，换成字体里有的近似字符
_SYMBOLS: Dict[str, str] = {
    '✅': '✓', '✔': '✓', '❌': '×', '✗': '×', '✘': '×', '⚠': '!',
}

_TAG_IN_CODE = re.compile(r'<(/?)([A-Za-z][\w:.-]*)([^<>]*)>')
_CODE_BLOCK = re.compile(r'<pre\b.*?</pre>|<code\b.*?</code>', re.S | re.I)
_PRE_BLOCK = re.compile(r'<pre\b.*?</pre>', re.S | re.I)


def _escape_generics(block: str) -> str:
    """代码块里不是 HTML 标签的 <xxx> 转义成文本"""
    def fix(m):
        if m.group(2).lower() in _CODE_TAGS:
            return m.group(0)
        return m.group(0).replace('<', '&lt;').replace('>', '&gt;')
    return _TAG_IN_CODE.sub(fix, block)


def _normalize_pre_whitespace(block: str) -> str:
    """pre 里的不间断空格换成普通空格，Tab 展开，保证等宽缩进对齐"""
    return (block.replace('&nbsp;', ' ').replace(' ', ' ')
            .replace('\t', '    '))


def _fix_code(content: str) -> str:
    content = _CODE_BLOCK.sub(lambda m: _escape_generics(m.group(0)), content)
    return _PRE_BLOCK.sub(
        lambda m: _normalize_pre_whitespace(m.group(0)), content)


def _fix_text(content: str) -> str:
    content = _INVISIBLE.sub('', content)
    for k, v in _SYMBOLS.items():
        content = content.replace(k, v)
    return _EMOJI.sub('', content)


def _fix_tree(frag) -> None:
    for el in list(frag.iter()):
        if not isinstance(el.tag, str):  # 注释、处理指令
            el.drop_tree()
    for el in list(frag.iter()):
        if el is frag or el.getparent() is None:
            continue
        tag = el.tag
        if tag in _DROP_TAGS:
            el.drop_tree()
            continue
        if tag not in _ALLOWED_TAGS:
            el.drop_tag()
            continue
        el.attrib.pop('style', None)
        if tag == 'br' and el.getparent().tag in ('ul', 'ol'):
            el.drop_tree()
        elif tag == 'img' and not el.get('src'):
            el.drop_tree()
        elif tag == 'a':
            href = el.get('href', '')
            if re.match(r'https?:/[^/]', href):
                el.set('href', href.replace(':/', '://', 1))
            elif href and not re.match(r'(https?://|mailto:|#)', href):
                el.drop_tag()


def sanitize_html(content: str) -> str:
    """清洗文章 HTML，返回可直接放进 XHTML 章节的片段"""
    if not content or not content.strip():
        return ''
    content = _fix_text(_fix_code(content))
    frag = lhtml.fragment_fromstring(content, create_parent='div')
    _fix_tree(frag)
    out = etree.tostring(frag, encoding='unicode', method='xml')
    # 去掉外层 <div>…</div>
    return re.sub(r'^<div>|</div>$|^<div/>$', '', out)
