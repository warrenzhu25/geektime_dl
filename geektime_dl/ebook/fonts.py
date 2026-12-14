# coding=utf8
"""
EPUB 字体处理：下载等宽 CJK 字体，并按书中用到的字符做子集化后内嵌
"""

import io
from pathlib import Path
from typing import Dict, Optional, Set

import requests
from fontTools import subset
from fontTools.ttLib import TTFont

from geektime_dl.utils import get_working_folder

_BASE_URL = (
    "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/Mono/"
)

# Noto Sans Mono CJK SC：中文字符宽度恰好是英文的两倍，真正的等宽
FONT_FILES: Dict[str, str] = {
    'regular': 'NotoSansMonoCJKsc-Regular.otf',
    'bold': 'NotoSansMonoCJKsc-Bold.otf',
}

_ASCII = {chr(c) for c in range(0x20, 0x7f)}


def fonts_folder() -> Path:
    folder = get_working_folder() / 'fonts'
    folder.mkdir(exist_ok=True)
    return folder


def ensure_font(weight: str, folder: Optional[Path] = None) -> Path:
    """确保字体文件已缓存在本地，没有则下载"""
    folder = folder or fonts_folder()
    name = FONT_FILES[weight]
    path = folder / name
    if path.exists() and path.stat().st_size > 0:
        return path

    tmp = path.with_suffix('.part')
    with requests.get(_BASE_URL + name, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(tmp, 'wb') as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(path)
    return path


def subset_font(font_path: Path, chars: Set[str]) -> bytes:
    """只保留 chars（以及 ASCII）里的字形，返回 OTF/TTF 字节"""
    options = subset.Options()
    options.layout_features = []
    options.name_IDs = [1, 2, 3, 4, 6]
    options.notdef_outline = True
    options.hinting = False
    font = TTFont(str(font_path))
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=''.join(sorted(chars | _ASCII)))
    subsetter.subset(font)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()
