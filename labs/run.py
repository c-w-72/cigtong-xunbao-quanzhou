"""动手小实验统一运行器（零依赖，不需要 MySQL 或外网）。

用法（项目根目录）：
    uv run python labs/run.py          # 列出全部 12 个小实验
    uv run python labs/run.py 02       # 运行第 2 号实验（支持编号或关键字，如 haversine）
    uv run python labs/run.py --all    # 一次性跑完 9 个命令行实验并验证 3 个服务端实验路由
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LABS_DIR = Path(__file__).resolve().parent

LABS: list[tuple[str, str, str, str, bool]] = [
    ("01", "lab01_flask_min.py", "任务一/二", "Flask 路由、状态码与中文 JSON", True),
    ("02", "lab02_haversine.py", "任务三", "球面距离公式、经纬度写反与半径判定", False),
    ("03", "lab03_csv_bom.py", "任务一/三", "CSV 的 UTF-8 BOM 与公式注入防御", False),
    ("04", "lab04_transaction.py", "任务一/二", "事务 commit / rollback 原子性", False),
    ("05", "lab05_jwt.py", "任务二/三", "JWT 三段明文编码与篡改/过期 401", False),
    ("06", "lab06_sse.py", "任务四", "服务端 SSE 逐段推送与空行分帧", True),
    ("07", "lab07_sqli.py", "任务二", "SQL 字符串拼接注入 vs %s 参数化", False),
    ("08", "lab08_password_hash.py", "任务二/五", "Werkzeug 随机盐密码哈希对照 MD5", False),
    ("09", "lab09_cors.py", "任务二/五", "浏览器跨域拦截与 OPTIONS 预检", True),
    ("10", "lab10_upload_security.py", "任务二", "上传四道关：扩展名、魔数、大小与路径穿越", False),
    ("11", "lab11_sse_chunk_decode.py", "任务四", "UTF-8 汉字跨包切碎与 SSE 跨包切帧", False),
    ("12", "lab12_prompt_context.py", "任务四", "AI 提示词组装、预算裁剪顺序与角色隔离", False),
]


def _print_list() -> None:
    print("海丝智游·泉州  12 个零依赖动手小实验")
    print("-" * 74)
    print(f"{'编号':<4} {'类型':<6} {'阶段':<8} {'文件':<26} 说明")
    print("-" * 74)
    for num, filename, stage, summary, is_server in LABS:
        kind = "服务端" if is_server else "命令行"
        print(f"{num:<4} {kind:<6} {stage:<8} {filename:<26} {summary}")
    print("-" * 74)
    print("示例：uv run python labs/run.py 02   或   uv run python labs/run.py --all")


def _find_labs(query: str) -> list[tuple[str, str, str, str, bool]]:
    q = query.strip().lower()
    if not q:
        return []
    if q.isdigit():
        num_q = q.zfill(2)
        exact = [item for item in LABS if item[0] == num_q]
        if exact:
            return exact
    return [
        item
        for item in LABS
        if q == item[0] or q in item[1].lower() or q in item[3].lower()
    ]


def _run_one(filename: str) -> int:
    script = LABS_DIR / filename
    return subprocess.call([sys.executable, "-B", str(script)], cwd=LABS_DIR.parent)


def _probe_server_lab(filename: str) -> tuple[bool, str]:
    path = LABS_DIR / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        return False, "无法加载模块"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    if filename == "lab01_flask_min.py":
        c = mod.app.test_client()
        ok = c.get("/api/hello").status_code == 200 and c.get("/api/reject").status_code == 400
        return ok, "GET /api/hello -> 200, GET /api/reject -> 400"
    if filename == "lab06_sse.py":
        c = mod.app.test_client()
        ok = c.get("/").status_code == 200 and any(
            r.rule == "/api/stream" for r in mod.app.url_map.iter_rules()
        )
        return ok, "GET / -> 200, 已注册 SSE 路由 /api/stream"
    if filename == "lab09_cors.py":
        origin = f"http://127.0.0.1:{mod.PAGE_PORT}"
        c = mod.api.test_client()
        plain = c.get("/plain/data", headers={"Origin": origin})
        cors = c.get("/cors/data", headers={"Origin": origin})
        ok = (
            mod.page.test_client().get("/").status_code == 200
            and plain.headers.get("Access-Control-Allow-Origin") is None
            and cors.headers.get("Access-Control-Allow-Origin") == origin
        )
        return ok, "对照 /plain/data（无 CORS 头）与 /cors/data（放行源）"
    return True, "加载正常"


def _run_all() -> int:
    failed = 0
    # 03_csv_bom.py 会在临时目录写样例文件；集中到独立临时目录并在退出时自动清理
    with tempfile.TemporaryDirectory(prefix="haisi-labs-") as tmp:
        env = {
            **os.environ,
            "TEMP": tmp,
            "TMP": tmp,
            "TMPDIR": tmp,
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        for num, filename, _stage, summary, is_server in LABS:
            if is_server:
                try:
                    ok, detail = _probe_server_lab(filename)
                except Exception as exc:  # noqa: BLE001
                    ok, detail = False, str(exc)
                tag = "OK  " if ok else "FAIL"
                print(f"[{tag}] {num} {filename:<26} (路由探针) {detail}")
                if not ok:
                    failed += 1
            else:
                proc = subprocess.run(
                    [sys.executable, "-B", str(LABS_DIR / filename)],
                    cwd=LABS_DIR.parent,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                ok = proc.returncode == 0
                tag = "OK  " if ok else "FAIL"
                print(f"[{tag}] {num} {filename:<26} {summary}")
                if not ok:
                    failed += 1
                    if proc.stderr.strip():
                        print("       ", proc.stderr.strip().splitlines()[-1])
    print("-" * 74)
    print(f"实验全量检查完成：通过 {len(LABS) - failed}/{len(LABS)}，失败 {failed}。")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    parser = argparse.ArgumentParser(description="海丝智游·泉州 动手小实验运行器")
    parser.add_argument("target", nargs="?", help="实验编号（如 02）或关键词（如 haversine）")
    parser.add_argument("--all", action="store_true", help="一次性验证全部 12 个实验")
    args = parser.parse_args(argv)

    if args.all:
        return _run_all()
    if not args.target:
        _print_list()
        return 0

    matches = _find_labs(args.target)
    if not matches:
        print(f"未找到实验：{args.target}。运行 `uv run python labs/run.py` 查看全部编号。")
        return 1
    if len(matches) > 1:
        print(f"关键字「{args.target}」匹配到多个实验，请改用精确编号：")
        for num, filename, _stage, summary, _is_server in matches:
            print(f"  {num}  {filename:<26} {summary}")
        return 1
    _num, filename, _stage, _summary, _is_server = matches[0]
    return _run_one(filename)


if __name__ == "__main__":
    raise SystemExit(main())
