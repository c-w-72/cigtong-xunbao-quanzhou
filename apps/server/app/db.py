"""PyMySQL 连接与查询封装：所有 SQL 都从这里进出。

分层位置：repository、api 和 scripts 共用；本模块不感知接口和业务规则。
依赖方向：config → db → repositories / scripts，不允许反向导入。
关键约束：
- 每个请求一个连接，挂在 flask.g，appcontext teardown 时关闭。
- autocommit=False；普通写操作由 execute / insert 自行提交，进入 transaction() 后提交权交给事务块。
- 建连时固定 SET time_zone='+08:00'，库里 NOW() 与接口时间都按东八区。
- SQL 与参数分开传（%s 占位），不要把用户输入拼进字符串。
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from typing import Any

import pymysql
from flask import g
from pymysql.cursors import DictCursor

from .config import settings


def connect(database: str | None = None) -> pymysql.connections.Connection:
    """新建一条数据库连接；DictCursor 让查询直接返回 dict。

    参数 database 可指定别的库（脚本建库时会用到），不传就用 settings.db_name。
    错误：连不上时由 PyMySQL 抛异常，调用方决定是提示重试还是中止。
    """
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=database or settings.db_name,
        charset=settings.db_charset,
        cursorclass=DictCursor,
        autocommit=False,
        # 会话级固定东八区，避免 NOW() 跟着 MySQL 服务器时区漂移
        init_command="SET time_zone = '+08:00'",
    )


def get_db() -> pymysql.connections.Connection:
    """取当前请求上下文里的连接，没有就新建；用 ping 探活，失效时重连。

    返回：可用的 PyMySQL Connection。
    错误：若事务进行中连接断开，抛 RuntimeError 中止事务，而不是悄悄换一条连接。
    """
    if "db" not in g:
        g.db = connect()
    connection = g.db
    try:
        # ping 只探活；断了自己重建一条，比让学生在 500 里找「MySQL 重启过」省事
        connection.ping(reconnect=False)
    except Exception as exc:
        # 事务中途换连接会让前半段写入失去原子性，必须直接中止
        if _in_transaction():
            raise RuntimeError("事务期间数据库连接断开，已中止事务") from exc
        with suppress(Exception):
            connection.close()
        g.db = connect()
        connection = g.db
    return connection


def close_db(_exc: BaseException | None = None) -> None:
    """appcontext teardown：把连接从 g 取出并关闭；关闭失败也不能影响响应。"""
    connection = g.pop("db", None)
    if connection is not None:
        with suppress(Exception):
            connection.close()


def init_app(app) -> None:
    """把 close_db 注册到 Flask 的 appcontext teardown，保证每个请求结束都归还连接。"""
    app.teardown_appcontext(close_db)


def fetch_all(sql: str, params: Iterable[Any] | None = None) -> list[dict]:
    """执行查询并返回全部行（list[dict]）；参数用 %s 占位，无参数传 None。

    只读，不提交事务。SQL 字符串由调用方保证是固定结构。
    """
    with get_db().cursor() as cursor:
        cursor.execute(sql, tuple(params or ()))
        return list(cursor.fetchall())


def fetch_one(sql: str, params: Iterable[Any] | None = None) -> dict | None:
    """执行查询并返回第一行，没有结果返回 None。只读，不提交事务。"""
    with get_db().cursor() as cursor:
        cursor.execute(sql, tuple(params or ()))
        return cursor.fetchone()


def fetch_value(sql: str, params: Iterable[Any] | None = None, default: Any = None) -> Any:
    """取第一行的第一列，常用于 SELECT COUNT(*)；无结果时返回 default。"""
    row = fetch_one(sql, params)
    if not row:
        return default
    return next(iter(row.values()))


def _in_transaction() -> bool:
    """当前请求是否正在 with transaction() 块里。

    在脚本里没有应用上下文时返回 False，不影响命令行与迁移脚本。
    """
    try:
        return getattr(g, "_tx_depth", 0) > 0
    except RuntimeError:
        return False


def execute(sql: str, params: Iterable[Any] | None = None, *, commit: bool = True) -> int:
    """执行一条写 SQL，返回受影响行数。

    commit=True 且不在 transaction() 内时立即提交；事务块内由外层统一提交。
    """
    connection = get_db()
    with connection.cursor() as cursor:
        rows = cursor.execute(sql, tuple(params or ()))
    # 事务块里不自己提交：提交点只有一个，由 transaction() 统一 commit / rollback
    if commit and not _in_transaction():
        connection.commit()
    return rows


def insert(sql: str, params: Iterable[Any] | None = None, *, commit: bool = True) -> int:
    """执行 INSERT 并返回自增主键（lastrowid）；提交规则与 execute 相同。"""
    connection = get_db()
    with connection.cursor() as cursor:
        cursor.execute(sql, tuple(params or ()))
        last_id = cursor.lastrowid
    if commit and not _in_transaction():
        connection.commit()
    return int(last_id)


def execute_many(sql: str, rows: Iterable[Iterable[Any]], *, commit: bool = True) -> int:
    """批量执行同一条 SQL，返回受影响行数；适合导入 CSV 这类成批写入。

    提交规则与 execute 相同：不在事务块里就自行提交。
    """
    connection = get_db()
    with connection.cursor() as cursor:
        affected = cursor.executemany(sql, list(rows))
    if commit and not _in_transaction():
        connection.commit()
    return int(affected)


@contextmanager
def transaction() -> Iterator[Any]:
    """多条写操作要一起成败时用它：块里全部成功才提交，任何异常整块回滚。

    使用时 `with transaction() as cursor:`，块里也可以直接用 execute / insert /
    execute_many，它们会识别事务标记而不自己提交。
    错误：重复进入 transaction() 抛 RuntimeError；事务中连接断开同样抛错并中止。
    """
    if _in_transaction():
        raise RuntimeError("transaction() 不支持嵌套，请复用外层事务")
    connection = get_db()
    # 用标记让 execute / insert / execute_many 知道提交点在外层
    g._tx_depth = 1
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except Exception:
        with suppress(Exception):
            connection.rollback()
        raise
    finally:
        g.pop("_tx_depth", None)
