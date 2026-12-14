# coding=utf8
from click.testing import CliRunner

from geektime_dl.cli import ebook as ebook_cmd
from geektime_dl.cli.main import cli


class FakeService:
    def __init__(self, *a, **k):
        pass

    def login(self):
        return {}


def _no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(ebook_cmd.time, "sleep", slept.append)
    return slept


def test_one_failing_course_does_not_abort_run(monkeypatch, tmp_path):
    done = []
    slept = _no_sleep(monkeypatch)

    def fake_run_once(service, course_id, *a, **k):
        if course_id == 1:
            raise RuntimeError("HTTP error: 451")
        done.append(course_id)

    monkeypatch.setattr(ebook_cmd, "CourseService", FakeService)
    monkeypatch.setattr(ebook_cmd, "_run_once", fake_run_once)
    result = CliRunner().invoke(
        cli, ["ebook", "1,2,3", "-a", "x", "-p", "y", "-o", str(tmp_path)])
    assert result.exit_code == 0
    assert done == [2, 3]
    assert "课程 1 失败" in result.output
    assert "仍失败" in result.output and "1" in result.output
    assert slept  # 451 触发冷却


def test_failed_courses_are_retried_after_cooldown(monkeypatch, tmp_path):
    slept = _no_sleep(monkeypatch)
    attempts = {1: 0}

    def fake_run_once(service, course_id, *a, **k):
        if course_id == 1:
            attempts[1] += 1
            if attempts[1] == 1:
                raise RuntimeError("HTTP error: 451")

    monkeypatch.setattr(ebook_cmd, "CourseService", FakeService)
    monkeypatch.setattr(ebook_cmd, "_run_once", fake_run_once)
    result = CliRunner().invoke(
        cli, ["ebook", "1,2", "-a", "x", "-p", "y", "-o", str(tmp_path)])
    assert result.exit_code == 0
    assert attempts[1] == 2
    assert "仍失败" not in result.output
    assert len(slept) == 2  # 失败后冷却 + 重试轮前冷却
