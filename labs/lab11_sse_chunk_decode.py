"""动手实验 11：流式分块切碎中文 UTF-8 与 SSE 跨包切帧。

先猜一猜：
    一个 UTF-8 汉字占 3 字节。当网络按 7 字节一块把 SSE 流切开时，对每一块直接 `.decode('utf-8')` 会怎样？

怎么跑（项目根目录）：
    uv run python labs/lab11_sse_chunk_decode.py

试着改坏它：
    把 CHUNK_SIZE 改成 3、5 或 11 再跑，确认无论包怎么切，增量解码 + 行缓冲区都能完整还原。

回到项目：任务四前端流式解析（可新建 apps/client/src/utils/stream.js，使用 TextDecoder({ stream: true }) 按空行切帧，见 docs/02-开发实战指南.md 第 4.4 节）。
"""

from __future__ import annotations

import codecs
import json

RAW_STREAM = (
    'event: meta\ndata: {"conversation_id":"c-01","spot_id":1}\n\n'
    'event: delta\ndata: {"content":"洛阳桥原名万安桥，"}\n\n'
    'event: delta\ndata: {"content":"是宋代跨海石桥。"}\n\n'
    'event: done\ndata: {"log_id":12}\n\n'
).encode()

CHUNK_SIZE = 7


def main() -> None:
    chunks = [RAW_STREAM[i : i + CHUNK_SIZE] for i in range(0, len(RAW_STREAM), CHUNK_SIZE)]
    print(f"原始 SSE 共 {len(RAW_STREAM)} 字节，每块 {CHUNK_SIZE} 字节切成 {len(chunks)} 片。\n")

    print("=== 写法一（错）：每块单独 decode('utf-8') ===")
    ok = bad = 0
    for idx, chunk in enumerate(chunks, start=1):
        try:
            chunk.decode("utf-8")
            ok += 1
        except UnicodeDecodeError as exc:
            bad += 1
            if bad <= 3:
                print(f"  第 {idx:2d} 块崩溃：{exc}")
    print(f"  结果：{ok} 块侥幸成功，{bad} 块汉字被拦腰截断\n")

    print("=== 写法二（对）：增量 UTF-8 解码 + 按空行切帧 ===")
    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    events: list[tuple[str, dict]] = []
    for chunk in chunks:
        buffer += decoder.decode(chunk, final=False)
        while "\n\n" in buffer:
            raw_frame, buffer = buffer.split("\n\n", 1)
            event_name, data_str = "message", ""
            for raw_line in raw_frame.splitlines():
                line = raw_line.strip()
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                elif line.startswith("data:"):
                    data_str += line[5:].strip()
            if data_str:
                events.append((event_name, json.loads(data_str)))
    buffer += decoder.decode(b"", final=True)

    for idx, (ev, payload) in enumerate(events, start=1):
        print(f"  帧 {idx}: event={ev:<5} data={payload}")
    print(f"  还原完整回答：{''.join(p['content'] for ev, p in events if ev == 'delta')}")


if __name__ == "__main__":
    main()
