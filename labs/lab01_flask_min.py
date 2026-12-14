"""动手实验 01：Flask 最小应用——路由、视图、HTTP 状态码与中文 JSON。

先猜一猜：
    不设 app.json.ensure_ascii = False 时，返回的中文在 curl 里长什么样？
    把 /api/reject 返回值末尾的 `, 400` 去掉，响应体还写着 code=400，HTTP 状态码会是多少？

怎么跑（项目根目录）：
    uv run python labs/lab01_flask_min.py
    另开一个终端：
    curl.exe -s http://127.0.0.1:5099/
    curl.exe -s http://127.0.0.1:5099/api/hello
    curl.exe -s -i http://127.0.0.1:5099/api/reject
    curl.exe -s -i http://127.0.0.1:5099/api/nothing

试着改坏它：
    1. 去掉下面 `app.json.ensure_ascii = False` 的注释再重启，看中文不再变成 \\u4f60。
    2. 去掉 /api/reject 末尾的 `, 400`，观察为什么本项目强制让 HTTP 状态码与业务 code 保持一致。

回到项目：apps/server/app/__init__.py 与 apps/server/app/response.py（见 docs/02-开发实战指南.md 第 1 节）。
"""

from flask import Flask, jsonify, request

app = Flask(__name__)
# 去掉下面这行注释，curl 里的 \u4f60 就变回原样汉字
# app.json.ensure_ascii = False


@app.get("/")
def index():
    return "ok"


@app.get("/api/hello")
def hello():
    name = (request.args.get("name") or "同学").strip()
    return jsonify({"code": 0, "message": "ok", "data": {"greeting": f"你好，{name}"}})


@app.get("/api/reject")
def reject():
    # 第二个返回值决定真正的 HTTP 状态码；不写默认 200
    return jsonify({"code": 400, "message": "参数错误", "data": None}), 400


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5099, debug=True, use_reloader=False)
