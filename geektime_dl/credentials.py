# coding=utf8
"""
凭据存储：使用 macOS 钥匙串（Keychain）加密保存账号密码，登录一次即可复用
"""

import json
import subprocess
import sys
from typing import Optional

_SERVICE = 'geektime-dl'
_ACCOUNT = 'default'


class CredentialsError(Exception):
    pass


def _security(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ['security', *args], capture_output=True, text=True)


def is_supported() -> bool:
    return sys.platform == 'darwin'


def save_credentials(account: str, password: str, area: str = '86'):
    """保存到钥匙串（已存在则覆盖）"""
    if not is_supported():
        raise CredentialsError('当前系统不支持钥匙串存储')
    payload = json.dumps(
        {'account': account, 'password': password, 'area': area})
    r = _security('add-generic-password', '-U', '-s', _SERVICE,
                  '-a', _ACCOUNT, '-w', payload)
    if r.returncode != 0:
        raise CredentialsError(r.stderr.strip() or '写入钥匙串失败')


def load_credentials() -> Optional[dict]:
    """读取已保存的凭据，没有则返回 None"""
    if not is_supported():
        return None
    r = _security('find-generic-password', '-s', _SERVICE,
                  '-a', _ACCOUNT, '-w')
    if r.returncode != 0:
        return None
    try:
        data = json.loads(r.stdout.strip())
    except ValueError:
        return None
    if not data.get('account') or not data.get('password'):
        return None
    return data


def delete_credentials() -> bool:
    """删除已保存的凭据，返回是否删除了内容"""
    if not is_supported():
        return False
    return _security('delete-generic-password', '-s', _SERVICE,
                     '-a', _ACCOUNT).returncode == 0
