"""开发环境启动入口。

用法（项目根目录）：uv run python apps/server/run.py
依赖方向：run → app.create_app / app.config，不包含业务逻辑。
关键约束：debug 只在非生产环境开启；use_reloader=False 避免改代码时起两个进程、重复连库。
生产环境请用 wsgi.py 交给真正的 WSGI 服务器，不要拿这个入口对外。
"""

from __future__ import annotations

from app import create_app
from app.config import settings

app = create_app()

if __name__ == "__main__":
    app.run(
        host=settings.host,
        port=settings.port,
        debug=not settings.is_production,
        use_reloader=False,
    )
