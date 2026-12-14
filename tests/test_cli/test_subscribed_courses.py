# coding=utf8
from unittest.mock import MagicMock

from geektime_dl.cli.ebook import get_subscribed_courses


def test_real_subs_only_newest_first():
    service = MagicMock()
    service.get_course_list.return_value = {"1": {"list": [
        {"id": 1, "had_sub": True, "is_real_sub": True, "column_begin_time": 100},
        {"id": 2, "had_sub": True, "is_real_sub": False, "column_begin_time": 999},
        {"id": 3, "had_sub": True, "is_real_sub": True, "column_begin_time": 300},
        {"id": 4, "had_sub": False, "is_real_sub": False, "column_begin_time": 500},
        {"id": 5, "had_sub": True, "is_real_sub": True, "column_begin_time": 200},
    ]}}
    assert get_subscribed_courses(service) == [3, 5, 1]
