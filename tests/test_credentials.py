# coding=utf8
import json
import subprocess

from click.testing import CliRunner

from geektime_dl import credentials
from geektime_dl.cli.main import cli


class FakeKeychain:
    def __init__(self):
        self.store = None

    def __call__(self, *args):
        if args[0] == 'add-generic-password':
            self.store = args[args.index('-w') + 1]
            return subprocess.CompletedProcess(args, 0, '', '')
        if args[0] == 'find-generic-password':
            if self.store is None:
                return subprocess.CompletedProcess(args, 44, '', 'nf')
            return subprocess.CompletedProcess(args, 0, self.store + '\n', '')
        if args[0] == 'delete-generic-password':
            ok = self.store is not None
            self.store = None
            return subprocess.CompletedProcess(args, 0 if ok else 44, '', '')


def test_roundtrip(monkeypatch):
    kc = FakeKeychain()
    monkeypatch.setattr(credentials, '_security', kc)
    monkeypatch.setattr(credentials, 'is_supported', lambda: True)
    assert credentials.load_credentials() is None
    credentials.save_credentials('13800000000', 'pw', '86')
    assert json.loads(kc.store)['password'] == 'pw'
    assert credentials.load_credentials()['account'] == '13800000000'
    assert credentials.delete_credentials() is True
    assert credentials.load_credentials() is None


def test_saved_credentials_used_by_commands(monkeypatch):
    monkeypatch.setattr(
        'geektime_dl.credentials.load_credentials',
        lambda: {'account': 'a1', 'password': 'p1', 'area': '86'})
    seen = {}

    class FakeClient:
        def __init__(self, account, password, area):
            seen.update(account=account, password=password)

        def login(self):
            return {}

    monkeypatch.setattr('geektime_dl.cli.login.GeektimeClient', FakeClient)
    result = CliRunner().invoke(cli, ['login', '--no-save'])
    assert result.exit_code == 0
    assert seen == {'account': 'a1', 'password': 'p1'}
