# coding=utf8
"""测试 EPUB 生成：样式与字体内嵌"""

import zipfile

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from geektime_dl import ebook
from geektime_dl.ebook import STYLE_CSS, build_epub
from geektime_dl.ebook import fonts as fonts_mod


def _make_font(path):
    chars = {ord(c): f"g{ord(c)}" for c in "abc中文 "}
    names = [".notdef"] + list(chars.values())
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap(chars)
    pen = TTGlyphPen(None)
    glyph = pen.glyph()
    fb.setupGlyf({n: glyph for n in names})
    fb.setupHorizontalMetrics({n: (500, 0) for n in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "T", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.save(str(path))


@pytest.fixture
def fake_fonts(tmp_path, monkeypatch):
    p = tmp_path / "f.ttf"
    _make_font(p)
    monkeypatch.setattr(ebook, "ensure_font", lambda weight: p)
    return p


COURSE = {"column_title": "测试", "author_name": "作者"}
ARTICLES = [{
    "article_title": "标题",
    "article_content": "<p>中文abc</p><pre><code>abc\n  文</code></pre>",
}]


def test_css_has_no_code_decoration():
    for prop in ("background: none", "box-shadow: none", "border: none"):
        assert prop in STYLE_CSS
    assert "monospace" in STYLE_CSS


def test_build_epub_embeds_subset_fonts(tmp_path, fake_fonts):
    out = tmp_path / "b.epub"
    build_epub(COURSE, ARTICLES, str(out))
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert "EPUB/fonts/regular.otf" in names
        assert "EPUB/fonts/bold.otf" in names
        assert "GeekMono" in z.read("EPUB/style/style.css").decode()
        assert "style/style.css" in z.read("EPUB/chapter_2.xhtml").decode()


def test_build_epub_without_fonts(tmp_path):
    out = tmp_path / "b.epub"
    build_epub(COURSE, ARTICLES, str(out), embed_fonts=False)
    with zipfile.ZipFile(out) as z:
        assert not any(n.startswith("EPUB/fonts/") for n in z.namelist())
        assert "EPUB/style/style.css" in z.namelist()


def test_subset_font_keeps_requested_chars(fake_fonts):
    from fontTools.ttLib import TTFont
    import io
    data = fonts_mod.subset_font(fake_fonts, {"中"})
    cmap = TTFont(io.BytesIO(data)).getBestCmap()
    assert ord("中") in cmap and ord("a") in cmap
    assert ord("文") not in cmap


def test_images_downloaded_and_replaced(monkeypatch):
    monkeypatch.setattr(ebook, "_download_image", lambda url: b"x")
    monkeypatch.setattr(ebook, "_resize_image", lambda data, **k: data)
    builder = ebook.EpubBuilder("t", embed_fonts=False)
    html = ('<img src="http://a/b/1.png"/><img src="http://a/c/1.png"/>'
            '<img src="http://a/b/1.png"/>')
    out = ebook._process_content(html, builder)
    assert "http://" not in out
    # 同名文件、不同 URL 不能互相覆盖
    assert len(set(ebook._format_url_path(u) for u in
                   ["http://a/b/1.png", "http://a/c/1.png"])) == 2


def test_format_file_name_keeps_letter_s():
    assert ebook.format_file_name("Redis 核心: 技术/实战") == "Redis 核心 技术实战"
    assert ebook.format_file_name("DeepSeek Harness") == "DeepSeek Harness"


def test_same_image_in_several_chapters_added_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(ebook, "_download_image",
                        lambda url: calls.append(url) or b"x")
    monkeypatch.setattr(ebook, "_resize_image", lambda data, **k: data)
    builder = ebook.EpubBuilder("t", embed_fonts=False)
    html = '<img src="http://a/b/1.png"/>'
    first = ebook._process_content(html, builder)
    second = ebook._process_content(html, builder)
    assert first == second
    assert len(calls) == 1
    assert len([i for i in builder._book.items
                if i.file_name.startswith("images/")]) == 1


def test_hung_image_download_does_not_block(monkeypatch):
    import time

    def slow(url):
        if url.endswith("slow.png"):
            time.sleep(3)
        return b"x"

    monkeypatch.setattr(ebook, "_download_image", slow)
    monkeypatch.setattr(ebook, "_resize_image", lambda data, **k: data)
    monkeypatch.setattr(ebook, "_IMAGE_BATCH_TIMEOUT", 0.3)
    builder = ebook.EpubBuilder("t", embed_fonts=False)
    start = time.monotonic()
    out = ebook._process_content(
        '<img src="http://a/ok.png"/><img src="http://a/slow.png"/>', builder)
    assert time.monotonic() - start < 2
    assert "http://a/ok.png" not in out
    assert "slow.png" not in out  # 超时的图片被去掉，不留远程链接
