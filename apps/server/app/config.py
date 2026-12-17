"""环境变量与路径配置：全项目只在这里读 .env 和 os.environ。

分层位置：最底层的配置模块，被 db、auth、应用工厂和 scripts 引用。
依赖方向：只依赖标准库与 python-dotenv，不反向导入业务模块。
关键约束：
- settings 在导入时构建一次；改了 .env 要重启后端或脚本才生效。
- 相对路径（如 UPLOAD_DIR）以 apps/server 为基准，避免换个工作目录启动就写错落点。
- 生产环境会拒绝默认 JWT_SECRET；密钥只从服务端环境提供，不提交到 Git。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = SERVER_DIR.parents[1]

# 先读 apps/server/.env，再读项目根 .env 但不覆盖：局部配置优先于根目录配置
load_dotenv(SERVER_DIR / ".env")
load_dotenv(ROOT_DIR / ".env", override=False)


def _env_int(name: str, default: int) -> int:
    """读取整数环境变量；值写错时回退默认值，避免一个笔误让整个服务起不来。"""
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_path(name: str, default: str) -> Path:
    """相对路径以 apps/server 为基准，绝对路径原样使用。"""
    value = Path(os.getenv(name, default))
    return value if value.is_absolute() else (SERVER_DIR / value)


@dataclass(frozen=True)
class Settings:
    """进程内只读的配置快照，字段名与 .env 中的键一一对应。"""

    app_env: str
    host: str
    port: int
    log_level: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    db_charset: str
    jwt_secret: str
    jwt_expires_hours: int
    cors_origins: tuple[str, ...]
    static_dir: Path
    upload_dir: Path
    upload_max_mb: int
    checkin_radius_m: int
    ai_api_url: str
    ai_api_key: str
    ai_model: str
    # 科大讯飞语音能力（TTS 合成 / ASR 听写）：同样只在服务端读取
    xf_app_id: str
    xf_api_key: str
    xf_api_secret: str
    xf_tts_api_key: str
    xf_tts_api_secret: str
    xf_asr_api_key: str
    xf_asr_api_secret: str
    xf_tts_vcn: str
    xf_tts_url: str
    xf_asr_url: str

    @property
    def is_production(self) -> bool:
        """APP_ENV 是否为 production；部署相关开关（debug、默认密钥校验）看它。"""
        return self.app_env.lower() == "production"

    @classmethod
    def from_env(cls) -> Settings:
        """从环境变量构建 Settings，并为本地开发提供可直接跑通的默认值。

        返回：校验过的不可变配置。
        错误：生产环境仍使用默认 JWT_SECRET 时抛 RuntimeError，阻止带弱密钥上线。
        """
        settings = cls(
            app_env=os.getenv("APP_ENV", "development"),
            host=os.getenv("HOST", "127.0.0.1"),
            port=_env_int("PORT", 5000),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            db_host=os.getenv("DB_HOST", "127.0.0.1"),
            db_port=_env_int("DB_PORT", 3306),
            db_name=os.getenv("DB_NAME", "haisi_tour_student"),
            db_user=os.getenv("DB_USER", "haisi"),
            db_password=os.getenv("DB_PASSWORD", "haisi_change_me"),
            db_charset=os.getenv("DB_CHARSET", "utf8mb4"),
            jwt_secret=os.getenv("JWT_SECRET", "dev-only-change-me-32-bytes-minimum"),
            jwt_expires_hours=_env_int("JWT_EXPIRES_HOURS", 8),
            cors_origins=tuple(
                item.strip()
                for item in os.getenv(
                    "CORS_ORIGINS", "http://localhost:5173,http://localhost:5174"
                ).split(",")
                if item.strip()
            ),
            static_dir=SERVER_DIR / "static",
            upload_dir=_env_path("UPLOAD_DIR", "uploads"),
            upload_max_mb=_env_int("UPLOAD_MAX_MB", 5),
            checkin_radius_m=_env_int("CHECKIN_RADIUS_M", 500),
            # AI 三键只从服务端 .env 读取，绝不透给前端
            ai_api_url=os.getenv("AI_API_URL", "").strip(),
            ai_api_key=os.getenv("AI_API_KEY", "").strip(),
            ai_model=os.getenv("AI_MODEL", "").strip(),
            # 讯飞：APPID 必填；APIKey/APISecret 可按应用共用，也可按服务分别覆盖
            xf_app_id=os.getenv("XF_APP_ID", "").strip(),
            xf_api_key=os.getenv("XF_API_KEY", "").strip(),
            xf_api_secret=os.getenv("XF_API_SECRET", "").strip(),
            xf_tts_api_key=os.getenv("XF_TTS_API_KEY", "").strip(),
            xf_tts_api_secret=os.getenv("XF_TTS_API_SECRET", "").strip(),
            xf_asr_api_key=os.getenv("XF_ASR_API_KEY", "").strip(),
            xf_asr_api_secret=os.getenv("XF_ASR_API_SECRET", "").strip(),
            xf_tts_vcn=os.getenv("XF_TTS_VCN", "xiaoyan").strip() or "xiaoyan",
            xf_tts_url=os.getenv("XF_TTS_URL", "wss://tts-api.xfyun.cn/v2/tts").strip(),
            xf_asr_url=os.getenv("XF_ASR_URL", "wss://iat-api.xfyun.cn/v2/iat").strip(),
        )
        # 默认密钥只能用于本地；生产环境继续用会在启动阶段直接失败，而不是带着风险运行
        if settings.is_production and settings.jwt_secret.startswith(("dev-only", "change_me")):
            raise RuntimeError("生产环境必须设置安全的 JWT_SECRET")
        return settings


# 全项目共享同一份配置；脚本导入 config 时也会走到这里
settings = Settings.from_env()
