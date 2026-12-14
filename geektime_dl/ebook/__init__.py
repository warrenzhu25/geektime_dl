# coding=utf8
"""
Ebook 模块 - 使用 EbookLib 生成 EPUB
"""

import re
import hashlib
import io
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Optional, List
from urllib.parse import urlparse
from pathlib import Path

import requests
from PIL import Image
from ebooklib import epub
from tqdm import tqdm

from .sanitize import sanitize_html
from .fonts import FONT_FILES, ensure_font, subset_font

FONT_FAMILY = 'GeekMono'
_IMAGE_WORKERS = 16
_IMAGE_BATCH_TIMEOUT = 90  # 单章全部图片的总时限（秒），超时的图片放弃

# Kindle 友好的样式：全局等宽字体，代码块无背景/边框/阴影
STYLE_CSS = """\
@font-face {
    font-family: "%(family)s";
    font-weight: normal;
    font-style: normal;
    src: url("../fonts/regular.otf");
}
@font-face {
    font-family: "%(family)s";
    font-weight: bold;
    font-style: normal;
    src: url("../fonts/bold.otf");
}
html, body, p, li, h1, h2, h3, h4, h5, h6, blockquote, a, span, div,
td, th, em, strong, code, pre {
    font-family: "%(family)s", monospace;
}
body { line-height: 1.6; margin: 0; padding: 0; }
h1, h2, h3, h4, h5, h6 { font-weight: bold; }
em { font-style: normal; text-decoration: underline; }
p { margin: 0.6em 0; text-align: left; }
img { max-width: 100%%; height: auto; }
blockquote { margin: 0.6em 0 0.6em 1em; padding: 0; border: none; }
pre, code {
    background: none;
    background-color: transparent;
    border: none;
    box-shadow: none;
    text-shadow: none;
    color: inherit;
    padding: 0;
    margin: 0;
    font-size: 0.85em;
    font-weight: normal;
}
pre {
    margin: 0.8em 0;
    white-space: pre-wrap;
    word-wrap: break-word;
    word-break: break-all;
    line-height: 1.4;
    text-align: left;
}
pre code { font-size: 1em; white-space: inherit; }
""" % {'family': FONT_FAMILY}


def _chars_of(html: str) -> set:
    """提取 HTML 中出现过的字符（粗略去标签即可）"""
    return set(re.sub(r'<[^>]*>', '', html))


def format_file_name(path: str) -> str:
    """移除文件名中的非法字符"""
    return re.sub(r'[/\\?%*:|\'"<>.,;=]+', '', path)


def _render_html(title: str, content: str) -> str:
    """渲染文章 HTML"""
    return f"""<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
    <title>{title}</title>
    <meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/>
</head>
<body>
<h1>{title}</h1>

{content}

</body>
</html>"""


class EpubBuilder:
    """EPUB 构建器"""

    def __init__(self, title: str, author: str = "", embed_fonts: bool = True):
        self._embed_fonts = embed_fonts
        self._book = epub.EpubBook()
        self._book.set_title(title)
        self._book.add_author(author or "geektime-dl")
        self._book.set_language('zh')

        self._chapters: List[epub.EpubHtml] = []
        self._images: dict = {}  # 文件名 -> EPUB 内部路径，避免重复添加

    def set_cover(self, image_data: bytes):
        """设置封面"""
        self._book.set_cover("cover.jpg", image_data)

    def add_image(self, filename: str, image_data: bytes) -> str:
        """添加图片资源，返回 EPUB 内部路径（同名图片只添加一次）"""
        if filename in self._images:
            return self._images[filename]
        img_item = epub.EpubImage()
        img_item.file_name = f"images/{filename}"
        img_item.content = image_data
        self._book.add_item(img_item)
        self._images[filename] = img_item.file_name
        return img_item.file_name

    def image_path(self, filename: str) -> Optional[str]:
        """已添加过的图片返回其内部路径，否则 None"""
        return self._images.get(filename)

    def add_chapter(self, title: str, html_content: str):
        """添加章节"""
        file_name = f"chapter_{len(self._chapters) + 1}.xhtml"
        chapter = epub.EpubHtml(
            title=title,
            file_name=file_name,
            lang='zh'
        )
        chapter.content = html_content
        chapter.add_link(
            href='style/style.css', rel='stylesheet', type='text/css')
        self._book.add_item(chapter)
        self._chapters.append(chapter)

    def _add_style_and_fonts(self):
        css = epub.EpubItem(
            uid='style', file_name='style/style.css',
            media_type='text/css', content=STYLE_CSS)
        self._book.add_item(css)
        if not self._embed_fonts:
            return
        chars = set()
        for ch in self._chapters:
            chars |= _chars_of(ch.content if isinstance(ch.content, str)
                               else ch.content.decode('utf8'))
        for weight in FONT_FILES:
            data = subset_font(ensure_font(weight), chars)
            self._book.add_item(epub.EpubItem(
                uid=f'font_{weight}', file_name=f'fonts/{weight}.otf',
                media_type='application/vnd.ms-opentype', content=data))

    def save(self, output_path: str):
        """保存 EPUB 文件"""
        self._add_style_and_fonts()
        # 设置目录
        self._book.toc = self._chapters
        self._book.add_item(epub.EpubNcx())
        self._book.add_item(epub.EpubNav())

        # 设置书脊
        self._book.spine = ['nav'] + self._chapters

        epub.write_epub(output_path, self._book, {})


def _download_image(url: str) -> Optional[bytes]:
    """下载图片"""
    try:
        r = requests.get(url, timeout=(5, 20))
        r.raise_for_status()
        return r.content
    except Exception:
        return None


def _resize_image(
    image_data: bytes,
    min_width: int = None,
    min_height: int = None,
    ratio: float = None
) -> bytes:
    """调整图片尺寸"""
    min_width = min_width or 500
    min_height = min_height or 500
    ratio = ratio or 0.5

    img = Image.open(io.BytesIO(image_data))
    w, h = img.size

    if w <= min_width or h <= min_height:
        return image_data

    rw, rh = int(w * ratio), int(h * ratio)
    if rw < min_width:
        # 保持宽高比
        rw, rh = min_width, int(h * min_width / w)
    if rh < min_height:
        # 保持宽高比
        rw, rh = int(w * min_height / h), min_height

    img.thumbnail((rw, rh))
    output = io.BytesIO()
    img.save(output, format=img.format or 'JPEG')
    return output.getvalue()


def _format_url_path(url: str) -> str:
    """从 URL 生成本地文件名"""
    o = urlparse(url)
    u = Path(o.path)
    stem, suffix = u.stem, u.suffix or '.jpg'
    digest = hashlib.md5(url.encode('utf8')).hexdigest()[:8]
    return f'{stem}-{digest}{suffix}'


def _process_content(
    content: str,
    builder: EpubBuilder,
    **kwargs
) -> str:
    """处理文章内容：清洗 HTML，下载图片，替换 URL"""
    content = sanitize_html(content)

    # 移除 img 标签中的 style 属性
    p = r'img (.{1,15}=".*?") src=".*?"'
    styles = re.findall(p, content)
    for style in styles:
        content = content.replace(style, '')

    # 移除空的 img 标签
    p = r'</?img>'
    empty_imgs = re.findall(p, content)
    for empty_img in empty_imgs:
        content = content.replace(empty_img, '')

    # 下载图片
    p = r'img\s+src="(.*?)"'
    img_url_list = re.findall(p, content)

    unique_urls = []
    for url in dict.fromkeys(img_url_list):
        existing = builder.image_path(_format_url_path(url))
        if existing:  # 之前章节已下载过，直接复用
            content = content.replace(url, existing)
        else:
            unique_urls.append(url)

    def fetch(url):
        try:
            img_data = _download_image(url)
            if img_data is None:
                return None
            return _resize_image(
                img_data,
                min_width=kwargs.get('image_min_width'),
                min_height=kwargs.get('image_min_height'),
                ratio=kwargs.get('image_ratio')
            )
        except Exception:
            return None

    pool = ThreadPoolExecutor(max_workers=_IMAGE_WORKERS)
    try:
        futures = [pool.submit(fetch, url) for url in unique_urls]
        wait(futures, timeout=_IMAGE_BATCH_TIMEOUT)
        results = [f.result() if f.done() else None for f in futures]
    finally:
        # 不等待卡住的下载线程，直接放弃
        pool.shutdown(wait=False, cancel_futures=True)

    for url, img_data in zip(unique_urls, results):
        if img_data is None:
            continue
        epub_path = builder.add_image(_format_url_path(url), img_data)
        content = content.replace(url, epub_path)

    # 没能下载的图片：远程链接在 Kindle 上显示不了且不合规，直接去掉
    content = re.sub(r'<img\b[^>]*\bsrc="https?://[^"]*"[^>]*/?>', '', content)

    return content


def build_epub(
    course_intro: dict,
    articles: list,
    output_path: str,
    embed_fonts: bool = True,
    **kwargs
):
    """
    构建 EPUB 电子书

    Args:
        course_intro: 课程信息字典
        articles: 文章列表
        output_path: 输出文件路径
        **kwargs: 图片处理参数
    """
    title = course_intro['column_title']
    author = course_intro.get('author_name', '')

    builder = EpubBuilder(title, author, embed_fonts=embed_fonts)

    # 封面
    cover_url = course_intro.get('column_cover')
    if cover_url:
        cover_data = _download_image(cover_url)
        if cover_data:
            builder.set_cover(cover_data)

    # 简介
    intro_content = _process_content(
        course_intro.get('column_intro', ''), builder, **kwargs)
    intro_html = _render_html('简介', intro_content)
    builder.add_chapter('简介', intro_html)

    # 文章
    for article in tqdm(articles, desc='生成 EPUB 章节'):
        article_title = article['article_title']
        article_content = article['article_content']

        # 处理图片
        processed_content = _process_content(article_content, builder, **kwargs)

        # 渲染 HTML
        html = _render_html(article_title, processed_content)
        builder.add_chapter(article_title, html)

    # 保存
    builder.save(output_path)
