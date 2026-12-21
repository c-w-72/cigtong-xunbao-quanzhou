"""AI 小导游：提示词、上游流式调用、SSE 帧与限流。

分层位置：基础设施层（网关），被 api/ai 调用；不直接接触 Flask 请求对象。
依赖方向：ai → config；api → ai / repositories.chat_logs。
关键约束：
- 三键只从 settings 读（服务端 .env），代码里不出现任何密钥；
- 上游按 SSE `data:` 行解析，用增量 UTF-8 解码，避免中文被切块切坏；
- 出错只把脱敏摘要写进日志，绝不把密钥或上游原文回给前端；
- 限流在进程内存里，够单机答辩用；多进程部署需换 Redis，这一点写进注释。
"""

from __future__ import annotations

import codecs
import json
import threading
import time
import urllib.request
from collections import defaultdict, deque
from collections.abc import Iterator
from typing import Any

from .config import settings
from .errors import BizError

# 单设备 60 秒内最多 10 次提问（docs/01 第五节）
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)

SITE_NAME = "刺桐寻宝 · 泉州世遗研学"
MAX_QUESTION_LEN = 500
PROVIDER_NAME = "openai-compatible"
# 单条回答累计上限（字符）：防止上游失控把 MEDIUMTEXT 写爆，也避免前端一次性渲染巨量文本
MAX_ANSWER_CHARS = 20000
# 请求上游时限制输出 token，提示词要求 2—5 句话，600 足够
MAX_OUTPUT_TOKENS = 600

SYSTEM_PROMPT = """你是「刺桐寻宝」研学项目的 AI 小导游，面向中学生讲解泉州世界遗产。
规则：
1. 只回答与泉州世遗、本景点、研学路线相关的问题；与泉州无关的问题礼貌拒答，并引导回研学任务。
2. 每次回答 2—5 句，用中学生能听懂的话；先给结论，再补一两个关键事实。
3. 鼓励学生到现场观察、数一数、找一找，把讲解变成可完成的小任务。
4. 票价、开放时间、天气、客流等实时信息一律回答“以景区公告为准”，不编造。
5. 不提供订票、订餐、订房、包车等交易或行程代办；不推荐具体商户。
6. 不确定就说“这个我不确定”，不要编造年代、数字与人物。
"""


def configured() -> bool:
    """三键是否齐全；缺任意一个就不开流，直接 503。"""
    return bool(settings.ai_api_url and settings.ai_api_key and settings.ai_model)


def model_name() -> str:
    """当前模型名；未配置时给占位值，避免 chat_log.model 出现空串难以排查。"""
    return settings.ai_model or "unset"


def is_spark_maas() -> bool:
    """是否讯飞星辰 MaaS 的 Spark 模型（需要关思考、用 max_completion_tokens）。"""
    url = settings.ai_api_url.lower()
    return "xf-yun.com" in url or "spark" in settings.ai_model.lower()


def build_upstream_payload(messages: list[dict]) -> dict:
    """拼上游请求体；对 Spark-X2.6-4B 做适配，避免只返回 reasoning_content。

    讯飞星辰 MaaS 的 Spark-X2.6-4B 口径（见课程《讯飞免费额度领取》）：
    - 模型名 spark-x2.6-4b，地址 https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions；
    - token 上限字段是 max_completion_tokens；
    - 默认会先输出思考过程 reasoning_content，必须 thinking={"type":"disabled"} 才会
      把答案直接放在 delta.content。若以后换成不认 thinking 的模型，请换地址/模型或改这里。
    """
    payload: dict[str, Any] = {
        "model": settings.ai_model,
        "messages": messages,
        "stream": True,
    }
    if is_spark_maas():
        payload["max_completion_tokens"] = MAX_OUTPUT_TOKENS
        payload["thinking"] = {"type": "disabled"}
    else:
        payload["max_tokens"] = MAX_OUTPUT_TOKENS
    return payload


def sse_frame(event: str, payload: dict[str, Any]) -> str:
    """拼一帧 SSE；末尾必须是空行，否则客户端不会触发。"""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def check_rate_limit(device_id: str) -> None:
    """滑动窗口限流：超过 10 次/分钟抛 BizError(429)。

    必须在开流之前调用，否则客户端已经拿到 200，改不了状态码。
    """
    now = time.monotonic()
    with _lock:
        bucket = _hits[device_id]
        while bucket and now - bucket[0] > RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT:
            raise BizError(429, "提问太频繁了，休息一下再问")
        bucket.append(now)


def reset_rate_limit(device_id: str | None = None) -> None:
    """清空限流计数（测试与本地调试用）。"""
    with _lock:
        if device_id is None:
            _hits.clear()
        else:
            _hits.pop(device_id, None)


def build_messages(question: str, spot: dict | None, guides: list[dict]) -> list[dict]:
    """拼 messages：system 固定人设 + 景点资料（按预算裁剪）+ 用户问题。

    资料只取该景点的简介与前 3 条讲解词，且每条截断到 200 字，
    避免把整库塞进上下文既费钱又稀释重点。
    """
    context_parts: list[str] = []
    if spot:
        context_parts.append(
            f"【当前景点】{spot['name']}（{spot['district']}·{spot['category']}）\n"
            f"简介：{spot['summary']}\n"
            f"开放时间：{spot['open_time']}；门票：{spot['ticket']}"
        )
        if spot.get("description"):
            context_parts.append(f"详细介绍：{str(spot['description'])[:300]}")

    for guide in guides[:3]:
        context_parts.append(f"【讲解词·{guide['title']}】{str(guide['content'])[:200]}")

    system = SYSTEM_PROMPT
    if context_parts:
        system = f"{SYSTEM_PROMPT}\n可用资料（只依据这些事实回答）：\n" + "\n".join(context_parts)

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]


def stream_upstream(messages: list[dict]) -> Iterator[str]:
    """调用上游大模型并逐段产出文本。

    错误：连不上、非 200、超时都抛异常，由 api 层转成 error 帧并落库脱敏摘要。
    """
    payload = json.dumps(build_upstream_payload(messages), ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        settings.ai_api_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.ai_api_key}",
            "Accept": "text/event-stream",
        },
        method="POST",
    )

    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""

    def parse_lines(text: str) -> Iterator[str]:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if not data_str:
                continue
            if data_str == "[DONE]":
                return
            try:
                obj = json.loads(data_str)
            except ValueError:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            piece = (choices[0].get("delta") or {}).get("content") or ""
            if piece:
                yield piece

    # 60 秒连接超时够模型吐首字；读超时放宽，长回答不会中途断
    with urllib.request.urlopen(request, timeout=60) as response:
        while True:
            raw = response.read1(512)
            if not raw:
                buffer += decoder.decode(b"", final=True)
                yield from parse_lines(buffer)
                break
            buffer += decoder.decode(raw, final=False)
            if "\n" not in buffer:
                continue
            head, buffer = buffer.rsplit("\n", 1)
            yield from parse_lines(head)


def sanitize_error(exc: BaseException) -> str:
    """把异常压成 200 字以内的脱敏摘要，绝不带出密钥。"""
    text = f"{type(exc).__name__}: {exc}"
    if settings.ai_api_key:
        text = text.replace(settings.ai_api_key, "***")
    return text[:200]
