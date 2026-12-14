"""生产 WSGI 入口：给 gunicorn / uWSGI 等服务器导入 app 对象。

分层位置：进程入口，只复用 create_app()，不写业务。
关键约束：worker 数量由 WSGI 服务器配置；每个请求仍由 db 模块单独取连接、请求结束关闭。
"""

from __future__ import annotations

from app import create_app

app = create_app()
