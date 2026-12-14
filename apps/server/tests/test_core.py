"""脚手架核心回归测试：SQL 拆分、路由存在性、健康检查、鉴权拦截。

覆盖范围：
- split_sql 不会在字符串或注释的分号处误拆；
- 脚手架自带的 5 条接口仍在（新增接口不应让这条测试变红）；
- /api/health 始终返回 200 与统一结构；
- /api/admin/me 未带 token 返回 401。

这些用例不依赖库中的业务数据；健康检查连不上数据库时允许 degraded。
"""

from __future__ import annotations

from app import create_app
from sql_utils import split_sql

# 脚手架自带的 5 条接口；学生新增接口后这里仍然保持子集关系
STARTER_API_RULES = {
    "/api/health",
    "/api/admin/login",
    "/api/admin/me",
    "/api/admin/logout",
    "/api/admin/me/password",
}


def test_split_sql():
    """守护分号拆分规则：字符串与行注释里的分号不能把语句截断。"""
    sql = "SELECT 1; -- x;y\nSELECT ';';"
    statements = split_sql(sql)
    assert len(statements) == 2
    assert statements[0] == "SELECT 1"
    assert "';'" in statements[1]


def test_app_routes():
    """守护脚手架 5 条接口不丢失；判断是子集关系，学生新增路由不会让这条失败。"""
    app = create_app()
    api_rules = {rule.rule for rule in app.url_map.iter_rules() if rule.rule.startswith("/api/")}
    assert STARTER_API_RULES <= api_rules, sorted(STARTER_API_RULES - api_rules)


def test_health():
    """守护健康检查契约：HTTP 200、code=0，status/db 只能取约定值。

    数据库不可用时允许 degraded，所以这条不要求本机一定起了 MySQL。
    """
    client = create_app().test_client()
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["code"] == 0
    assert body["data"]["status"] in {"ok", "degraded"}
    assert body["data"]["db"] in {"ok", "error"}


def test_admin_me_requires_token():
    """守护管理端鉴权边界：不带 Authorization 访问 /api/admin/me 必须 401 且带 message。"""
    client = create_app().test_client()
    response = client.get("/api/admin/me")
    assert response.status_code == 401
    body = response.get_json()
    assert body["code"] == 401
    assert body["message"]
