"""接口蓝图注册表。

新增接口时：在本目录建蓝图 → 在这里导入 → 把蓝图加进 BLUEPRINTS。
应用工厂会统一加上 /api 前缀；本文件不写任何路由逻辑。
依赖方向：app/__init__.py → 本文件 → 各蓝图模块。
"""

from .admin_ai_logs import admin_ai_logs_bp
from .admin_ai_metrics import admin_ai_metrics_bp
from .admin_audit import admin_audit_bp
from .admin_auth import admin_auth_bp
from .admin_checkins import admin_checkins_bp
from .admin_dashboard import admin_dashboard_bp
from .admin_guides import admin_guides_bp
from .admin_spots import admin_spots_bp
from .admin_users import admin_users_bp
from .ai import ai_bp
from .checkins import checkins_bp
from .favorites import favorites_bp
from .learning import learning_bp
from .me import me_bp
from .notes import notes_bp
from .public import public_bp
from .reports import reports_bp
from .spots import spots_bp
from .tasks import study_tasks_bp
from .voice import voice_bp

# 列表顺序不影响路由匹配；新增蓝图时记得同时补 import
BLUEPRINTS = [
    public_bp,
    admin_auth_bp,
    spots_bp,
    admin_spots_bp,
    admin_guides_bp,
    me_bp,
    favorites_bp,
    checkins_bp,
    admin_users_bp,
    admin_checkins_bp,
    admin_dashboard_bp,
    ai_bp,
    admin_ai_logs_bp,
    voice_bp,
    study_tasks_bp,
    reports_bp,
    learning_bp,
    admin_ai_metrics_bp,
    admin_audit_bp,
    notes_bp,
]
