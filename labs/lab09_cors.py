"""动手实验 09：浏览器跨域（CORS）与 OPTIONS 预检。

先猜一猜：
    点“不允许跨域的 GET”时，后端终端到底有没有收到请求？
    点“不允许跨域的 JSON POST”时，后端收到的是 POST 还是 OPTIONS？

怎么跑（项目根目录）：
    uv run python labs/lab09_cors.py
    然后浏览器打开 http://127.0.0.1:5097/，同时盯着 F12 Network/Console 与当前终端输出。

回到项目：apps/server/app/__init__.py 的 CORS 配置与 vite.config.js 的 /api 代理（见 docs/03-排错与自测.md 第 2 节）。
"""

from flask import Flask, jsonify, request
from flask_cors import CORS

API_PORT = 5096
PAGE_PORT = 5097

api = Flask("cors-lab-api")
CORS(api, resources={r"/cors/*": {"origins": [f"http://127.0.0.1:{PAGE_PORT}"]}})


@api.before_request
def show_arrival():
    print(f"[后端收到] {request.method} {request.path}", flush=True)


@api.get("/plain/data")
def plain_data():
    return jsonify({"code": 0, "data": {"from": "没有 CORS 头"}})


@api.get("/cors/data")
def cors_data():
    return jsonify({"code": 0, "data": {"from": "有 CORS 头"}})


@api.post("/plain/echo")
def plain_echo():
    return jsonify({"code": 0, "data": request.get_json(silent=True)})


@api.post("/cors/echo")
def cors_echo():
    return jsonify({"code": 0, "data": request.get_json(silent=True)})


page = Flask("cors-lab-page")
PAGE_HTML = f"""<!doctype html><meta charset="utf-8"><title>CORS 跨域与预检实验</title>
<h3>先按 F12 打开 Network 与 Console，同时盯住运行本脚本的终端</h3>
<p><button onclick="go('/plain/data')">1. 不允许跨域的 GET</button></p>
<p><button onclick="go('/cors/data')">2. 允许跨域的 GET</button></p>
<p><button onclick="post('/plain/echo')">3. 不允许跨域的 JSON POST</button></p>
<p><button onclick="post('/cors/echo')">4. 允许跨域的 JSON POST</button></p>
<pre id="log">等待点击…</pre>
<script>
const BASE = 'http://127.0.0.1:{API_PORT}'
const log = document.getElementById('log')
async function go(path) {{
  log.textContent = 'GET ' + BASE + path
  try {{
    const res = await fetch(BASE + path)
    log.textContent += '\\n成功读到：' + JSON.stringify(await res.json())
  }} catch (err) {{
    log.textContent += '\\n浏览器拦下了响应（看终端后端其实收到了 GET）：' + err
  }}
}}
async function post(path) {{
  log.textContent = 'POST ' + BASE + path
  try {{
    const res = await fetch(BASE + path, {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ spot_id: 1 }})
    }})
    log.textContent += '\\n成功读到：' + JSON.stringify(await res.json())
  }} catch (err) {{
    log.textContent += '\\nOPTIONS 预检失败，浏览器根本没发 POST：' + err
  }}
}}
</script>
"""


@page.get("/")
def index():
    return PAGE_HTML


if __name__ == "__main__":
    import threading

    threading.Thread(
        target=lambda: api.run(host="127.0.0.1", port=API_PORT, debug=False, use_reloader=False),
        daemon=True,
    ).start()
    print(f"后端服务 http://127.0.0.1:{API_PORT}")
    print(f"页面服务 http://127.0.0.1:{PAGE_PORT}  ← 用浏览器打开这个")
    page.run(host="127.0.0.1", port=PAGE_PORT, debug=False, use_reloader=False)
