"""动手实验 06：SSE 逐段推送——一帧 event + data + 空行如何边生成边到达前端。

先猜一猜：
    如果把 sse() 结尾的 `\\n\\n` 少写一个 `\\n`，curl 和页面还能逐段看到输出吗？

怎么跑（项目根目录）：
    uv run python labs/lab06_sse.py
    另开一个终端：
    curl.exe -s -N http://127.0.0.1:5098/api/stream
    （注意 -N 关闭 curl 自身缓冲；也可以直接浏览器打开 http://127.0.0.1:5098/）

试着改坏它：
    把 `\\n\\n` 改成 `\\n` 重启，观察帧边界消失后前端一直收不到事件的现象。

回到项目：任务四 POST /api/ai/chat（见 docs/02-开发实战指南.md 第 4.4 节；UniApp 用 enableChunked + onChunkReceived 读同一帧格式）。
"""

import json
import time

from flask import Flask, Response, stream_with_context

app = Flask(__name__)

PAGE = """<!doctype html><meta charset="utf-8"><title>SSE 逐段推送实验</title>
<h3>服务端每 0.4 秒推一帧</h3><pre id="out"></pre>
<script>
const out = document.getElementById('out')
const source = new EventSource('/api/stream')
source.addEventListener('delta', (event) => {
  const payload = JSON.parse(event.data)
  out.textContent += payload.content
})
source.addEventListener('done', () => { out.textContent += '\\n[done: 生成结束]'; source.close() })
</script>
"""


def sse(event: str, payload: dict) -> str:
    """一帧标准 SSE：event 行 + data 行 + 一个空行（两个 \\n）。"""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.get("/")
def index():
    return PAGE


@app.get("/api/stream")
def stream():
    def generate():
        words = ["洛阳桥", "始建于", "北宋", "皇祐五年", "，", "是中国现存", "最早的", "跨海", "梁式石桥", "。"]
        yield sse("meta", {"spot_id": 1})
        for word in words:
            yield sse("delta", {"content": word})
            time.sleep(0.4)
        yield sse("done", {"chunks": len(words)})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5098, debug=True, threaded=True, use_reloader=False)
