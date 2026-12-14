"""验证事务提交和回滚；需要可连接且允许建表的 MySQL。

覆盖范围：
- transaction() 内异常时，块里 execute 的写入整体回滚；
- transaction() 正常退出时整块提交；
- 不在事务里的 execute 立即提交；
- 嵌套 transaction() 被拒绝，外层写入也回滚；
- 事务中连接断开时报错中止，不偷偷换连接继续写。

每个用例创建独立的临时测试表，结束时只删除自己成功创建的表。
连不上数据库时整个模块跳过，所以没起 MySQL 也能跑其他测试。
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from app import create_app
from app.db import execute, fetch_value, get_db, transaction


def _db_ready() -> bool:
    """探测数据库是否可用；导入时调用一次，避免每个用例都重复尝试。"""
    try:
        app = create_app()
        with app.app_context():
            fetch_value("SELECT 1")
        return True
    except Exception:  # noqa: BLE001 - 连不上数据库就跳过
        return False


pytestmark = pytest.mark.skipif(not _db_ready(), reason="需要可用的 MySQL")


@pytest.fixture()
def table():
    """为单个用例建一张随机名临时表，结束后只删自己建的表。"""
    app = create_app()
    table_name = f"tx_test_{uuid4().hex}"
    with app.app_context():
        # 不使用 IF NOT EXISTS：如果名字碰撞，创建失败且不会删除既有表。
        execute(f"CREATE TABLE `{table_name}` (id INT PRIMARY KEY AUTO_INCREMENT, name VARCHAR(32))")
        try:
            yield app, table_name
        finally:
            execute(f"DROP TABLE `{table_name}`")


def test_rollback_covers_execute_inside_transaction(table):
    """守护事务回滚：块内 execute 不会提前提交，抛异常后整块写入消失。"""
    app, table_name = table
    with app.app_context():
        with pytest.raises(RuntimeError):
            with transaction():
                execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("第一条",))
                raise RuntimeError("模拟第二条写失败")
        assert fetch_value(f"SELECT COUNT(*) FROM `{table_name}`") == 0


def test_commit_on_success(table):
    """守护成功提交：transaction() 正常退出后，块内多条写入都可见。"""
    app, table_name = table
    with app.app_context():
        with transaction():
            execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("第一条",))
            execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("第二条",))
        assert fetch_value(f"SELECT COUNT(*) FROM `{table_name}`") == 2


def test_execute_outside_transaction_commits(table):
    """守护默认行为：没有 transaction() 时 execute 自己提交。"""
    app, table_name = table
    with app.app_context():
        execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("单独一条",))
        assert fetch_value(f"SELECT COUNT(*) FROM `{table_name}`") == 1


def test_nested_transaction_is_rejected_and_outer_write_rolls_back(table):
    """守护嵌套边界：transaction() 不允许嵌套，内层报错会让外层整块回滚。"""
    app, table_name = table
    with app.app_context():
        with pytest.raises(RuntimeError, match="不支持嵌套"):
            with transaction():
                execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("未提交",))
                with transaction():
                    pass
        assert fetch_value(f"SELECT COUNT(*) FROM `{table_name}`") == 0


def test_disconnect_in_transaction_aborts_instead_of_reconnecting(table):
    """守护连接失效处理：事务中连接断开必须报错中止，不能换条连接继续写。"""
    app, table_name = table
    with app.app_context():
        with pytest.raises(RuntimeError, match="事务期间数据库连接断开"):
            with transaction():
                execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("未提交",))
                # 模拟事务中途断开；下一次 get_db 若重连成功，事务原子性就断了
                get_db().close()
                execute(f"INSERT INTO `{table_name}` (name) VALUES (%s)", ("不能继续",))
        assert fetch_value(f"SELECT COUNT(*) FROM `{table_name}`") == 0
