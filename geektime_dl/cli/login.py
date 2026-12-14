# coding=utf8
"""
login 命令 - 验证账号密码
"""

import click

from geektime_dl import credentials
from geektime_dl.api import GeektimeClient, AuthenticationError
from .main import cli, common_options


@cli.command()
@common_options
@click.option('--no-save', is_flag=True, help='不保存凭据到钥匙串')
def login(account, password, area, no_save):
    """
    验证账号密码

    验证成功后，账号密码会加密保存到 macOS 钥匙串，
    之后其他命令无需再提供 -a/-p。使用 --no-save 可不保存。

    示例:
      geektime login -a myaccount -p mypassword
      geektime login  # 会提示输入账号密码
    """

    # 如果没有提供参数，提示输入
    if not account:
        account = click.prompt('请输入账号手机号')

    if not password:
        password = click.prompt('请输入密码', hide_input=True)

    if not area:
        area = click.prompt('请输入国家代码', default='86')

    click.echo(f"正在验证账号: +{area} {account}")

    try:
        client = GeektimeClient(account, password, area)
        client.login()
        click.secho('验证成功！', fg='green')
        if not no_save:
            try:
                credentials.save_credentials(account, password, area)
                click.echo('凭据已加密保存到钥匙串，之后无需再次登录')
            except credentials.CredentialsError as e:
                click.secho(f'凭据保存失败: {e}', fg='yellow', err=True)
    except AuthenticationError as e:
        click.secho(f'验证失败: {e}', fg='red', err=True)
        raise click.Abort()


@cli.command()
def logout():
    """清除钥匙串中保存的账号密码"""
    if credentials.delete_credentials():
        click.secho('已清除保存的凭据', fg='green')
    else:
        click.echo('没有已保存的凭据')
