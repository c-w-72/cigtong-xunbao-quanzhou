"""应用工厂：把配置、日志、错误处理、数据库钩子和接口蓝图组装成一个 Flask 应用。

分层位置：最外层的组装点，本身不写业务规则。
依赖方向：向下引用 config / db / errors / logging / response / api；这些模块不反向依赖本文件。
关键约束：
- 蓝图统一挂在 /api 前缀下，新增蓝图要进 app/api/__init__.py 的 BLUEPRINTS。
- 请求级连接由 db 模块的 teardown 关闭，不要在请求之间缓存 Connection。
- CORS 白名单来自 settings.cors_origins，生产环境不要放开成 *。
"""

from __future__ import annotations

from flask import Flask, send_from_directory
from flask_cors import CORS

from .api import BLUEPRINTS
from .config import settings
from .db import init_app as init_db
from .errors import register_error_handlers
from .logging import configure_logging, register_request_logging
from .response import ok


def create_app() -> Flask:
    """创建并配置 Flask 应用；run.py、wsgi.py 和测试都从这里取应用实例。

    返回：已注册日志、错误处理、数据库钩子、CORS 与全部蓝图的 Flask 对象。
    副作用：导入时读取环境变量；每次调用都会新建应用，测试里可以放心多建。
    """
    app = Flask(__name__, static_folder=str(settings.static_dir), static_url_path="/static")
    app.config.update(APP_ENV=settings.app_env, PROPAGATE_EXCEPTIONS=False)
    # 请求体上限略高于文件上限：多出来的几十 KB 留给 multipart 边界与其它字段，
    # 真正“文件是否超限”由 upload.save_image 按 UPLOAD_MAX_MB 精确判断
    app.config["MAX_CONTENT_LENGTH"] = settings.upload_max_mb * 1024 * 1024 + 64 * 1024
    # 中文直接输出，避免前端收到 \uXXXX；字段顺序按插入顺序，便于对照文档读响应
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    # 让 /api/health 与 /api/health/ 等价，减少前端拼路径时的无谓 404
    app.url_map.strict_slashes = False

    configure_logging(app)
    register_request_logging(app)
    register_error_handlers(app)
    init_db(app)

    # 除 Content-Type / Authorization 外放行 X-Device-Id，用户端后续按设备识别时会用到
    CORS(
        app,
        resources={r"/api/*": {"origins": list(settings.cors_origins)}},
        allow_headers=["Content-Type", "Authorization", "X-Device-Id", "X-Request-Id", "Accept"],
        expose_headers=["X-Request-Id"],
    )

    # 统一前缀只在挂载时加一次；蓝图内部只写 /health、/admin/login 这类相对路径
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint, url_prefix="/api")

    @app.after_request
    def security_headers(response):
        """给所有响应补基础安全头，阻止浏览器 MIME 嗅探和被其他站点内嵌。"""
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.get("/")
    def index():
        """根路径自报服务名与版本，部署后用来确认进程真的起来了。返回统一 ok 包装。"""
        return ok({"service": "haisi-tour-starter", "version": "1.0.0"})

    @app.get("/uploads/<path:filename>")
    def uploaded_file(filename: str):
        """只读发送 uploads 目录下的文件；上传保存、类型与大小校验由你实现。

        使用 send_from_directory 而不是自己拼路径，它会拒绝 ../ 这类越界访问。
        """
        response = send_from_directory(settings.upload_dir, filename)
        # 文件名通常带随机串，内容不会原地变化，可以放心让浏览器缓存一天
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response

    return app
