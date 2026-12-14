# coding=utf8
from lxml import etree

from geektime_dl.ebook.sanitize import sanitize_html


def _wellformed(fragment: str):
    etree.fromstring(f'<div>{fragment}</div>')  # 必须是合法 XML


def test_generics_in_code_are_preserved():
    src = ('<pre><code>const w = when as Record<string, unknown>\n'
           'let m: Map<string, string[]> = {}</code></pre>')
    out = sanitize_html(src)
    _wellformed(out)
    text = ''.join(etree.fromstring(f'<d>{out}</d>').itertext())
    assert 'Record<string, unknown>' in text
    assert 'Map<string, string[]>' in text


def test_inline_code_generics():
    out = sanitize_html('<p>用 <code>List<String></code> 表示</p>')
    _wellformed(out)
    assert 'List&lt;String&gt;' in out


def test_real_tags_in_code_are_kept():
    out = sanitize_html('<pre><code><span>a</span>\nb<br/>c</code></pre>')
    assert '<span>a</span>' in out


def test_pre_nbsp_and_tabs_become_spaces():
    out = sanitize_html('<pre><code>a&nbsp;&nbsp;b c\n\td</code></pre>')
    assert ' ' not in out and '\t' not in out
    assert 'a  b c' in out and '    d' in out


def test_nbsp_outside_pre_untouched():
    assert ' ' in sanitize_html('<p>a&nbsp;b</p>')


def test_inline_styles_removed():
    out = sanitize_html('<div style="color:red"><p style="x:y">t</p></div>')
    assert 'style' not in out


def test_invalid_structures_cleaned():
    src = ('<ul><li>a</li><br/><li>b</li></ul>'
           '<video src="v.mp4"><source src="v.mp4"/></video>'
           '<center>c</center><line>l</line>'
           '<a href="file:///logs/a.log">f</a><a href="http:/x.com/p">g</a>')
    out = sanitize_html(src)
    _wellformed(out)
    for bad in ('<br', 'video', 'source', 'center', '<line', 'file:'):
        assert bad not in out
    assert 'href="http://x.com/p"' in out
    assert 'c' in out and 'l' in out and 'f' in out


def test_invisible_chars_and_symbols():
    out = sanitize_html('<p>a​b ✅ ❌ ok️</p>')
    assert out == '<p>ab ✓ × ok</p>'


def test_empty_content():
    assert sanitize_html('') == ''
    assert sanitize_html('   ') == ''


def test_images_kept():
    out = sanitize_html('<p><img src="http://a/b.png" alt=""/></p>')
    assert 'src="http://a/b.png"' in out


def test_emoji_removed_but_font_supported_symbols_kept():
    out = sanitize_html('<p>🚀起飞 📊数据 ⏳等待 ✓ → ┤ © ™ 中文abc</p>')
    assert out == '<p>起飞 数据 等待 ✓ → ┤ © ™ 中文abc</p>'


def test_check_marks_mapped_before_emoji_removal():
    assert sanitize_html('<p>✅ 好 ❌ 差</p>') == '<p>✓ 好 × 差</p>'
