# coding=utf8
from click.testing import CliRunner

from geektime_dl.cli import ebook as ebook_cmd
from geektime_dl.cli.main import cli


class FakeService:
    def __init__(self, *a, **k):
        pass

    def login(self):
        return {}


def test_one_failing_course_does_not_abort_run(monkeypatch, tmp_path):
    done = []

    def fake_run_once(service, course_id, *a, **k):
        if course_id == 1:
            raise RuntimeError("451")
        done.append(course_id)

    monkeypatch.setattr(ebook_cmd, "CourseService", FakeService)
    monkeypatch.setattr(ebook_cmd, "_run_once", fake_run_once)
    result = CliRunner().invoke(
        cli, ["ebook", "1,2,3", "-a", "x", "-p", "y", "-o", str(tmp_path)])
    assert result.exit_code == 0
    assert done == [2, 3]
    assert "课程 1 失败" in result.output
    assert "可重新运行续传: 1" in result.output
