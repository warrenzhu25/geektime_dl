# coding=utf8
from unittest.mock import MagicMock

from geektime_dl.services.course_service import CourseService


def _service():
    svc = CourseService.__new__(CourseService)
    svc.client = MagicMock()
    svc.client.get_post_content.return_value = {'article_content': 'x'}
    svc.client.get_post_comments.return_value = [{'c': 1}]
    return svc


def test_fetch_article_without_comments():
    data, comments = _service()._fetch_article({'id': 1})
    assert data['article_content'] == 'x' and comments == []


def test_fetch_article_with_comments_and_failure():
    svc = _service()
    assert svc._fetch_article({'id': 1}, True)[1] == [{'c': 1}]
    svc.client.get_post_comments.side_effect = RuntimeError
    assert svc._fetch_article({'id': 1}, True)[1] == []


def test_rate_limiter_spaces_calls():
    import time
    from geektime_dl.services.course_service import RateLimiter
    limiter = RateLimiter(0.05)
    start = time.monotonic()
    for _ in range(4):
        limiter.wait()
    assert time.monotonic() - start >= 0.15 - 0.01
