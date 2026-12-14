# coding=utf8
"""
课程服务 - 业务逻辑层
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Dict, Any
from tqdm import tqdm

from geektime_dl.api import (
    GeektimeClient,
    CourseNotFoundError,
)
from geektime_dl.data import Course, Article, init_db

_FETCH_WORKERS = 2
# 极客时间对文章接口限流（HTTP 451），全局限速约 1.2 次/秒
_FETCH_INTERVAL = 0.8


class RateLimiter:
    """线程安全的最小间隔限速器：任意两次放行至少间隔 min_interval 秒"""

    def __init__(self, min_interval: float):
        self._interval = min_interval
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self):
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            self._next = start + self._interval
        delay = start - now
        if delay > 0:
            time.sleep(delay)


_fetch_limiter = RateLimiter(_FETCH_INTERVAL)


class CourseService:
    """课程服务，协调 API 和数据层"""

    def __init__(self, account: str, password: str, area: str = '86'):
        self.account = account
        self.password = password
        self.area = area
        self.client = GeektimeClient(account, password, area)

        # 初始化数据库
        init_db()

    def login(self) -> Dict[str, str]:
        """
        登录并返回 cookies

        Returns:
            cookies 字典

        Raises:
            AuthenticationError: 认证失败
        """
        return self.client.login()

    def get_course_list(self) -> Dict[str, Any]:
        """
        获取课程列表，总是从 API 获取

        Returns:
            课程列表字典
        """
        return self.client.get_course_list()

    def get_course(self, course_id: int, force_refresh: bool = False) -> Optional[Course]:
        """
        获取课程，支持缓存

        Args:
            course_id: 课程 ID
            force_refresh: 是否强制刷新

        Returns:
            Course 对象，如果课程不存在返回 None
        """
        # 先查缓存
        if not force_refresh:
            course = Course.get_or_none(Course.course_id == course_id)
            if course:
                return course

        # 从 API 获取
        try:
            data = self.client.get_course_intro(course_id)
            articles = self.client.get_post_list_of(course_id)
            data['articles'] = articles
            return self._save_course(data)
        except CourseNotFoundError:
            return None

    def download_course(self, course_id: int, force_refresh: bool = False,
                         with_comments: bool = False) -> Optional[Course]:
        """
        下载完整课程（包括所有文章）

        Args:
            course_id: 课程 ID
            force_refresh: 是否强制刷新（即使已缓存）
            with_comments: 是否下载评论

        Returns:
            Course 对象，如果课程不存在返回 None
        """
        # 获取课程基本信息
        course = self.get_course(course_id, force_refresh=force_refresh)
        if not course:
            return None

        # 并发抓取尚未缓存的文章（仅网络请求），写库仍在主线程
        todo = [
            a for a in course.articles
            if force_refresh or not Article.get_or_none(
                Article.article_id == a['id'])
        ]
        todo.reverse()  # 先抓最新的文章
        if todo:
            with ThreadPoolExecutor(max_workers=_FETCH_WORKERS) as pool:
                futures = [
                    pool.submit(self._fetch_article, a, with_comments)
                    for a in todo
                ]
                for article_info, fut in tqdm(
                        list(zip(todo, futures)),
                        desc=f"下载文章: {course.title[:15]}"):
                    full_data, comments = fut.result()
                    self._save_article(
                        article_info, course, full_data, comments)

        return course

    def _save_course(self, data: Dict[str, Any]) -> Course:
        """保存课程数据到数据库"""
        course_id = data['id']

        # 查找或创建课程
        course, created = Course.get_or_create(
            course_id=course_id,
            defaults={
                'title': data['column_title'],
                'author': data['author_name'],
                'intro': data['column_intro'],
                'cover_url': data['column_cover'],
                'column_type': data.get('column_type', 1),
                'update_frequency': data.get('update_frequency', ''),
                'is_finished': data.get('is_finish', False) or data.get('update_frequency') in ['全集', '已完结'],
                'had_sub': data.get('had_sub', False),
                'articles': data.get('articles', []),
            }
        )

        # 如果已存在，更新信息
        if not created:
            course.title = data['column_title']
            course.author = data['author_name']
            course.intro = data['column_intro']
            course.cover_url = data['column_cover']
            course.column_type = data.get('column_type', 1)
            course.update_frequency = data.get('update_frequency', '')
            course.is_finished = data.get('is_finish', False) or data.get('update_frequency') in ['全集', '已完结']
            course.had_sub = data.get('had_sub', False)
            course.articles = data.get('articles', [])
            course.save()

        return course

    def _fetch_article(self, article_info: Dict[str, Any],
                       with_comments: bool = False):
        """抓取单篇文章内容与评论（纯网络请求，可并发）"""
        article_id = article_info['id']
        _fetch_limiter.wait()
        full_data = self.client.get_post_content(article_id)
        comments = []
        if with_comments:
            try:
                comments = self.client.get_post_comments(article_id)
            except Exception:
                comments = []
        return full_data, comments

    def _save_article(self, article_info: Dict[str, Any], course: Course,
                      full_data: Dict[str, Any], comments: list) -> Article:
        """保存文章到数据库"""
        article_id = article_info['id']

        article, created = Article.get_or_create(
            article_id=article_id,
            course=course,
            defaults={
                'title': full_data.get('article_title', article_info.get('article_title', '')),
                'cover_url': full_data.get('article_cover', ''),
                'content': full_data.get('article_content', ''),
                'audio_url': full_data.get('audio_download_url', ''),
                'comments': comments,
            }
        )

        if not created:
            article.title = full_data.get('article_title', article_info.get('article_title', ''))
            article.cover_url = full_data.get('article_cover', '')
            article.content = full_data.get('article_content', '')
            article.audio_url = full_data.get('audio_download_url', '')
            article.comments = comments
            article.save()

        return article
