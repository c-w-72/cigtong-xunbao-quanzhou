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
import re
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
_LAST_USAGE_TOKENS = 0

SITE_NAME = "刺桐寻宝 · 泉州世遗研学"
MAX_QUESTION_LEN = 500
PROVIDER_NAME = "openai-compatible"
# 单条回答累计上限（字符）：防止上游失控把 MEDIUMTEXT 写爆，也避免前端一次性渲染巨量文本
MAX_ANSWER_CHARS = 20000
# 请求上游时限制输出 token，提示词要求 2—5 句话，600 足够
MAX_OUTPUT_TOKENS = 600
# 研学小测：每次 3 道单选，题型/字段由提示词限定，出题走非流式一次返回
QUIZ_COUNT = 3
QUIZ_MAX_TOKENS = 900
# 多轮：只把最近 4 轮成功问答带入上下文，且截断防止上下文膨胀
HISTORY_TURNS = 4
HISTORY_QUESTION_CHARS = 300
HISTORY_ANSWER_CHARS = 600
# AI 个性化路线：2—6 站，输出 JSON
ROUTE_MIN_STOPS = 2
ROUTE_MAX_STOPS = 6
ROUTE_MAX_TOKENS = 900
ROUTE_MAX_INTEREST_LEN = 120
# AI 拍照识景：从 16 个上架点位中匹配；不确定时明确 matched=false
VISION_MAX_TOKENS = 600
VISION_MIN_CONFIDENCE = 0.55
REPORT_MAX_TOKENS = 1100

SYSTEM_PROMPT = """你是「刺桐寻宝」研学项目的 AI 小导游，面向中学生讲解泉州世界遗产。
规则：
1. 只回答与泉州世遗、本景点、研学路线相关的问题；与泉州无关的问题礼貌拒答，并引导回研学任务。
2. 每次回答 2—5 句，用中学生能听懂的话；先给结论，再补一两个关键事实。
3. 鼓励学生到现场观察、数一数、找一找，把讲解变成可完成的小任务。
4. 票价、开放时间、天气、客流等实时信息一律回答“以景区公告为准”，不编造。
5. 不提供订票、订餐、订房、包车等交易或行程代办；不推荐具体商户。
6. 不确定就说“这个我不确定”，不要编造年代、数字与人物。
7. 若提供了多轮对话记录，只用于理解代词与承接上文；事实仍只以当前点位资料为准，不因历史回答而编造。
"""

QUIZ_SYSTEM_PROMPT = """你是「刺桐寻宝」研学项目的出题老师，面向中学生。
请只依据下面提供的点位资料出 3 道单项选择题（研学小测），帮助学生检验对点位历史、背景与现场观察的理解。
要求：
1. 每题 4 个选项，只有一个正确答案；题干简洁明确，干扰项合理但不与资料矛盾。
2. 不出实时信息题（天气/客流/票价/开放时间），不编造资料里没有的年代、数字与人物。
3. 解析用 1—2 句话说明依据，语气友好。
4. 只输出一个 JSON 对象，不要 markdown 代码块，不要任何解释文字。格式：
{"questions":[{"q":"题干","options":["选项A","选项B","选项C","选项D"],"answer":0,"explain":"解析"}]}
其中 answer 是正确选项的下标（0 到 3 的整数）。"""

# 回答中的“守住边界”信号：只做展示标记，不改写、不拦截回答正文
BOUNDARY_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "不代办预订 / 不推荐商户",
        re.compile(
            r"(不|无法|不能)[^。；]{0,14}(订票|订餐|订房|预订|代订|酒店|午餐|商户|餐厅)"
            r"|不在我的服务范围"
        ),
    ),
    ("不确定不编造", re.compile(r"我不确定|这个我不确定")),
]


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


def build_upstream_payload(
    messages: list[dict], *, stream: bool = True, max_tokens: int = MAX_OUTPUT_TOKENS
) -> dict:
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
        "stream": stream,
    }
    if is_spark_maas():
        payload["max_completion_tokens"] = max_tokens
        payload["thinking"] = {"type": "disabled"}
    else:
        payload["max_tokens"] = max_tokens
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


def record_metric(
    kind: str,
    ok: bool,
    started: float,
    *,
    tokens: int | None = None,
    note: str = "",
) -> None:
    """记录一次 AI 调用（失败绝不反向影响业务）。"""
    try:
        from .repositories import ai_metrics

        ai_metrics.record(
            kind=kind,
            ok=ok,
            latency_ms=int((time.perf_counter() - started) * 1000),
            tokens=_LAST_USAGE_TOKENS if tokens is None else tokens,
            provider=PROVIDER_NAME,
            model=model_name(),
            note=note,
        )
    except Exception:  # noqa: BLE001 - 可观测性不允许影响主流程
        pass


def build_messages(
    question: str,
    spot: dict | None,
    guides: list[dict],
    history: list[dict] | None = None,
) -> list[dict]:
    """拼 messages：system 固定人设 + 景点资料（按预算裁剪）+ 可选多轮历史 + 用户问题。

    资料只取该景点的简介与前 3 条讲解词，且每条截断到 200 字，
    避免把整库塞进上下文既费钱又稀释重点。
    多轮时传入 history（时间正序的 {question, answer}），只保留最近 HISTORY_TURNS 轮并截断；
    兼容旧调用：不传 history 时输出与原单轮结构完全一致。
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

    messages: list[dict] = [{"role": "system", "content": system}]
    for turn in (history or [])[-HISTORY_TURNS:]:
        prev_q = str(turn.get("question") or "").strip()
        prev_a = str(turn.get("answer") or "").strip()
        if not prev_q or not prev_a:
            continue
        messages.append({"role": "user", "content": prev_q[:HISTORY_QUESTION_CHARS]})
        messages.append({"role": "assistant", "content": prev_a[:HISTORY_ANSWER_CHARS]})
    messages.append({"role": "user", "content": question})
    return messages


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


def _post_upstream(messages: list[dict], *, stream: bool, max_tokens: int) -> urllib.request.Request:
    """构造上游请求对象（流式与非流式共用鉴权与地址）。"""
    payload = json.dumps(
        build_upstream_payload(messages, stream=stream, max_tokens=max_tokens), ensure_ascii=False
    ).encode("utf-8")
    return urllib.request.Request(
        settings.ai_api_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.ai_api_key}",
            "Accept": "text/event-stream" if stream else "application/json",
        },
        method="POST",
    )


def build_quiz_messages(spot: dict, guides: list[dict]) -> list[dict]:
    """拼出题 messages：只给当前点位简介 + 前 5 条讲解词（每条截 220 字）。"""
    parts = [
        f"【当前景点】{spot['name']}（{spot['district']}·{spot['category']}）\n"
        f"简介：{spot['summary']}"
    ]
    if spot.get("description"):
        parts.append(f"详细介绍：{str(spot['description'])[:300]}")
    for guide in guides[:5]:
        parts.append(f"【讲解词·{guide['title']}】{str(guide['content'])[:220]}")
    system = f"{QUIZ_SYSTEM_PROMPT}\n资料：\n" + "\n".join(parts)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": f"请为「{spot['name']}」出 {QUIZ_COUNT} 道研学小测单选题，只输出 JSON。"},
    ]


def complete_upstream(messages: list[dict], max_tokens: int = QUIZ_MAX_TOKENS) -> str:
    """非流式调用上游，返回 choices[0].message.content；异常信息由调用方脱敏。"""
    request = _post_upstream(messages, stream=False, max_tokens=max_tokens)
    # 出题需要完整 JSON，连接/读取超时都略放宽（60 秒）
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
    obj = json.loads(raw.decode("utf-8", errors="replace"))
    global _LAST_USAGE_TOKENS
    usage = obj.get("usage") if isinstance(obj, dict) else None
    if isinstance(usage, dict):
        try:
            _LAST_USAGE_TOKENS = int(usage.get("total_tokens") or 0)
        except (TypeError, ValueError):
            _LAST_USAGE_TOKENS = 0
    else:
        _LAST_USAGE_TOKENS = 0
    choices = obj.get("choices") or []
    if not choices:
        raise RuntimeError("quiz upstream returned no choices")
    content = ((choices[0].get("message") or {}).get("content")) or ""
    if not str(content).strip():
        raise RuntimeError("quiz upstream returned empty content")
    return str(content)


def _extract_json_object(text: str) -> dict:
    """从模型输出里截出首个 JSON 对象，容忍 markdown 代码围栏和前后说明文字。"""
    cleaned = str(text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型输出里没有 JSON 对象")
    return json.loads(cleaned[start : end + 1])


def parse_quiz(raw: str) -> list[dict]:
    """校验并规范化模型输出的 3 道单选题；任一题字段不合法就整体判失败。"""
    data = _extract_json_object(raw)
    items = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(items, list) or len(items) < QUIZ_COUNT:
        raise ValueError(f"questions 必须至少 {QUIZ_COUNT} 道")
    result: list[dict] = []
    for item in items[:QUIZ_COUNT]:
        if not isinstance(item, dict):
            raise ValueError("每道题必须是对象")
        q = str(item.get("q") or "").strip()
        raw_options = item.get("options")
        raw_answer = item.get("answer")
        explain = str(item.get("explain") or "").strip()
        if not q:
            raise ValueError("题干不能为空")
        if not isinstance(raw_options, list) or len(raw_options) != 4:
            raise ValueError("options 必须是 4 项")
        options = [str(option).strip() for option in raw_options]
        if any(not option for option in options) or len(set(options)) != 4:
            raise ValueError("options 不能为空且不能重复")
        if isinstance(raw_answer, str) and raw_answer.strip().isdigit():
            raw_answer = int(raw_answer.strip())
        if isinstance(raw_answer, bool) or not isinstance(raw_answer, int) or not 0 <= raw_answer < 4:
            raise ValueError("answer 必须是 0—3 的整数")
        if not explain:
            raise ValueError("explain 不能为空")
        result.append(
            {
                "q": q[:160],
                "options": [option[:80] for option in options],
                "answer": raw_answer,
                "explain": explain[:160],
            }
        )
    return result


def generate_quiz(spot: dict, guides: list[dict]) -> list[dict]:
    """出题入口：调用上游并校验；一次解析失败会再试一次，仍失败则抛出（api 层转 502）。"""
    messages = build_quiz_messages(spot, guides)
    last_exc: Exception | None = None
    started = time.perf_counter()
    for _ in range(2):
        try:
            result = parse_quiz(complete_upstream(messages))
            record_metric("quiz", True, started)
            return result
        except Exception as exc:  # noqa: BLE001 - 上游输出异常/网络异常都重试一次
            last_exc = exc
    record_metric("quiz", False, started, note=sanitize_error(last_exc) if last_exc else "unknown")
    raise RuntimeError(f"quiz generation failed: {sanitize_error(last_exc) if last_exc else 'unknown'}")


ROUTE_SYSTEM_PROMPT = """你是「刺桐寻宝」研学项目的路线规划老师，面向中学生设计泉州世遗研学路线。
请根据学生的兴趣与可支配时长，只从提供的候选点位中选择并排序，输出一个 JSON 对象，不要 markdown 代码块或任何解释文字。
规则：
1. spot_id 只能使用候选清单里的 id，绝不能编造点位；同一 id 只能出现一次。
2. 选 2—6 个点位：时长不超过 2 小时建议 2—3 个，3—4 小时 3—4 个，5 小时以上 4—5 个；不要超过可支配时长能走完的数量。
3. 按实际地理位置尽量顺路（同区县或相邻区域优先）安排顺序，避免来回折返；兼顾兴趣与点位类别多样性。
4. 每个点位给一句贴合学生兴趣的推荐理由（1—2 句，不超过 60 字）和建议停留分钟（20—120 的整数）。
5. 不编造门票、开放时间、年代；不要提供订票、订餐、住宿等交易代办。
输出格式：
{"title":"路线标题","summary":"整体安排与理由（不超过100字）","stops":[{"spot_id":83,"reason":"推荐理由","stay_minutes":45}]}"""

VISION_SYSTEM_PROMPT = """你是「刺桐寻宝」泉州世遗研学项目的 AI 识景助手。
请观察图片，判断照片拍的是候选点位中的哪一个，只输出一个 JSON 对象，不要 markdown 或额外文字。
候选点位（id|名称|区县·类别|简介）：
{catalog}
规则：
1. 只能从候选点位里选择；不确定、图片模糊、是无关图片或文字截图时，必须输出 {"matched":false,"reason":"原因"}。
2. 无法确认是候选点位之一时不要硬猜；置信度 confidence 取 0—1。
3. evidence 写图片里能支持判断的具体线索（建筑形态、材质、文字等，不超过 80 字）。
4. intro 写 1—2 句面向中学生的现场介绍（不超过 120 字），事实不确定就不写。
5. 匹配成功时输出：{"matched":true,"spot_id":83,"confidence":0.86,"evidence":"……","intro":"……"}。
"""


def _spot_catalog_lines(spots: list[dict]) -> str:
    """把候选点位压成提示词目录：id|名称|区县·类别|简介（每条截断）。"""
    lines = []
    for spot in spots:
        summary = str(spot.get("summary") or "").replace("\n", " ")[:90]
        lines.append(
            f"[{spot['id']}] {spot['name']}|{spot.get('district', '')}·{spot.get('category', '')}|{summary}"
        )
    return "\n".join(lines)


def build_route_messages(interest: str, hours: float, spots: list[dict]) -> list[dict]:
    """拼个性化路线 messages：候选点位目录 + 学生兴趣和可支配时间。"""
    system = (
        f"{ROUTE_SYSTEM_PROMPT}\n候选点位（共 {len(spots)} 个，只能从中选择）：\n"
        + _spot_catalog_lines(spots)
    )
    user = f"我的兴趣：{interest}\n可支配时长：{hours:g} 小时\n请为我规划一条顺路的研学路线。"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_route_plan(raw: str, spots_by_id: dict[int, dict]) -> dict:
    """校验模型给出的路线：2—6 个真实存在的点位、不重复、理由/停留时间合法。"""
    data = _extract_json_object(raw)
    if not isinstance(data, dict):
        raise ValueError("路线结果必须是 JSON 对象")
    raw_stops = data.get("stops")
    if not isinstance(raw_stops, list):
        raise ValueError("stops 必须是数组")
    if not ROUTE_MIN_STOPS <= len(raw_stops) <= ROUTE_MAX_STOPS:
        raise ValueError(f"stops 数量必须在 {ROUTE_MIN_STOPS}—{ROUTE_MAX_STOPS} 之间")
    stops: list[dict] = []
    seen: set[int] = set()
    for item in raw_stops:
        if not isinstance(item, dict):
            raise ValueError("每个 stop 必须是对象")
        raw_id = item.get("spot_id", item.get("id"))
        if isinstance(raw_id, bool):
            raise ValueError("spot_id 不合法")
        try:
            spot_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("spot_id 必须是整数") from exc
        if spot_id not in spots_by_id:
            raise ValueError(f"点位不存在：{spot_id}")
        if spot_id in seen:
            raise ValueError("点位重复")
        seen.add(spot_id)
        reason = str(item.get("reason") or "").strip()
        if not reason:
            raise ValueError("reason 不能为空")
        raw_minutes = item.get("stay_minutes")
        if isinstance(raw_minutes, bool):
            raise ValueError("stay_minutes 必须是整数")
        try:
            minutes = int(raw_minutes)
        except (TypeError, ValueError) as exc:
            raise ValueError("stay_minutes 必须是整数") from exc
        if not 10 <= minutes <= 240:
            raise ValueError("stay_minutes 超出范围")
        stops.append(
            {
                "spot_id": spot_id,
                "spot_name": spots_by_id[spot_id]["name"],
                "reason": reason[:90],
                "stay_minutes": minutes,
            }
        )
    title = str(data.get("title") or "").strip()[:50] or "为你定制的研学路线"
    summary = str(data.get("summary") or "").strip()[:160]
    return {
        "title": title,
        "summary": summary,
        "stops": stops,
        "total_stay_minutes": sum(stop["stay_minutes"] for stop in stops),
    }


def generate_route_plan(interest: str, hours: float, spots: list[dict]) -> dict:
    """个性化路线入口：调用上游并校验，失败重试一次；异常由 api 层转 502。"""
    by_id = {int(spot["id"]): spot for spot in spots}
    messages = build_route_messages(interest, hours, spots)
    last_exc: Exception | None = None
    started = time.perf_counter()
    for _ in range(2):
        try:
            result = parse_route_plan(
                complete_upstream(messages, max_tokens=ROUTE_MAX_TOKENS), by_id
            )
            record_metric("route", True, started)
            return result
        except Exception as exc:  # noqa: BLE001 - 上游/格式异常都重试一次
            last_exc = exc
    record_metric("route", False, started, note=sanitize_error(last_exc) if last_exc else "unknown")
    raise RuntimeError(f"route generation failed: {sanitize_error(last_exc) if last_exc else 'unknown'}")


def build_vision_messages(image_data_url: str, spots: list[dict]) -> list[dict]:
    """拼视觉识景 messages：候选点位目录放在 system，图片 + 任务放 user（OpenAI 多模态格式）。"""
    system = VISION_SYSTEM_PROMPT.replace("{catalog}", _spot_catalog_lines(spots))
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "请识别这张照片拍的是哪个候选点位，按要求只输出 JSON。"},
                {
                    "type": "image_url",
                    "image_url": {"url": image_data_url, "detail": "low"},
                },
            ],
        },
    ]


def parse_vision_result(raw: str, spots_by_id: dict[int, dict]) -> dict:
    """校验视觉识别 JSON：matched 布尔；匹配时必须是目录内真实点位且置信度达标。"""
    data = _extract_json_object(raw)
    if not isinstance(data, dict):
        raise ValueError("识景结果必须是 JSON 对象")
    matched = data.get("matched")
    if matched is False or str(matched).lower() == "false":
        return {"matched": False, "reason": str(data.get("reason") or "").strip()[:120]}
    if matched is not True and str(matched).lower() != "true":
        raise ValueError("matched 必须是布尔值")
    raw_id = data.get("spot_id")
    spot = None
    if not isinstance(raw_id, bool):
        try:
            spot = spots_by_id.get(int(raw_id))
        except (TypeError, ValueError):
            spot = None
    if spot is None:
        name = str(data.get("spot_name") or "").strip()
        spot = next((item for item in spots_by_id.values() if item["name"] == name), None)
    if spot is None:
        raise ValueError("spot_id/spot_name 不在候选目录内")
    try:
        confidence = float(data.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))
    if confidence < VISION_MIN_CONFIDENCE:
        return {"matched": False, "reason": "识别置信度不足，换个角度再拍一张试试"}
    evidence = str(data.get("evidence") or "").strip()[:140] or "图片特征与该点位资料相符"
    intro = str(data.get("intro") or "").strip()[:180] or str(spot.get("summary") or "")[:180]
    return {
        "matched": True,
        "spot_id": int(spot["id"]),
        "spot_name": spot["name"],
        "confidence": round(confidence, 2),
        "evidence": evidence,
        "intro": intro,
    }


def generate_vision_result(image_data_url: str, spots: list[dict]) -> dict:
    """拍照识景入口：调用多模态上游并校验，失败重试一次；异常由 api 层转 502。"""
    by_id = {int(spot["id"]): spot for spot in spots}
    messages = build_vision_messages(image_data_url, spots)
    last_exc: Exception | None = None
    started = time.perf_counter()
    for _ in range(2):
        try:
            result = parse_vision_result(
                complete_upstream(messages, max_tokens=VISION_MAX_TOKENS), by_id
            )
            record_metric("vision", True, started)
            return result
        except Exception as exc:  # noqa: BLE001 - 上游/格式异常重试一次
            last_exc = exc
    record_metric("vision", False, started, note=sanitize_error(last_exc) if last_exc else "unknown")
    raise RuntimeError(f"vision recognition failed: {sanitize_error(last_exc) if last_exc else 'unknown'}")


REPORT_SYSTEM_PROMPT = """你是「刺桐寻宝」泉州世遗研学项目的成长报告老师，面向中学生和带队教师。
请只依据用户消息里的“统计事实”撰写研学报告，不得编造未给出的点位、次数、时间、成绩或人物。
要求：
1. 语言温暖、具体、面向中学生；先肯定真实进展，再给可执行的下一步建议。
2. 不提供订票、订餐、订房、包车等交易或行程代办，不推荐具体商户；不编造实时天气/票价/开放时间。
3. summary 为 120—240 字的报告正文；highlights 2—4 条（每条≤50字）；suggestions 2—4 条（每条≤60字）。
4. 只输出一个 JSON 对象，不要 markdown 代码块或任何解释文字。格式：
{"title":"报告标题","summary":"……","highlights":["……"],"suggestions":["……"]}"""


def build_report_messages(kind: str, facts: dict) -> list[dict]:
    """拼研学报告 messages：统计事实放 user，kind 决定小组/个人视角。"""
    kind_label = "小组研学报告" if kind == "group" else "个人研学成长报告"
    user = (
        f"报告类型：{kind_label}\n统计事实（JSON）：\n"
        + json.dumps(facts, ensure_ascii=False, indent=2)
        + "\n请根据以上事实生成报告，并严格返回约定的 JSON。"
    )
    return [
        {"role": "system", "content": REPORT_SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def parse_report(raw: str) -> dict:
    """校验模型返回的报告结构；不合法直接判失败，由 API 层回退规则模板。"""
    data = _extract_json_object(raw)
    if not isinstance(data, dict):
        raise ValueError("报告结果必须是 JSON 对象")
    title = str(data.get("title") or "").strip()
    summary = str(data.get("summary") or "").strip()
    if not title or not summary:
        raise ValueError("title/summary 不能为空")

    def _texts(key: str, minimum: int) -> list[str]:
        raw_items = data.get(key)
        if not isinstance(raw_items, list):
            raise ValueError(f"{key} 必须是数组")
        result = [str(item).strip() for item in raw_items if str(item or "").strip()]
        if len(result) < minimum:
            raise ValueError(f"{key} 至少 {minimum} 条")
        return result[:4]

    highlights = _texts("highlights", 2)
    suggestions = _texts("suggestions", 2)
    return {
        "title": title[:80],
        "summary": summary[:600],
        "highlights": [item[:90] for item in highlights],
        "suggestions": [item[:100] for item in suggestions],
    }


def generate_report(kind: str, facts: dict) -> dict:
    """研学报告入口：AI 调用并校验，失败重试一次；异常由 API 层回退规则模板。"""
    messages = build_report_messages(kind, facts)
    last_exc: Exception | None = None
    started = time.perf_counter()
    for _ in range(2):
        try:
            result = parse_report(complete_upstream(messages, max_tokens=REPORT_MAX_TOKENS))
            record_metric("report", True, started)
            return result
        except Exception as exc:  # noqa: BLE001 - 上游/格式异常都重试一次
            last_exc = exc
    record_metric("report", False, started, note=sanitize_error(last_exc) if last_exc else "unknown")
    raise RuntimeError(
        f"report generation failed: {sanitize_error(last_exc) if last_exc else 'unknown'}"
    )


def detect_boundary(answer: str) -> list[str]:
    """根据回答文本标记命中了的边界信号（只作前端徽标展示，不改正文）。"""
    text = str(answer or "")
    return [label for label, pattern in BOUNDARY_RULES if pattern.search(text)]


def sanitize_error(exc: BaseException) -> str:
    """把异常压成 200 字以内的脱敏摘要，绝不带出密钥。"""
    text = f"{type(exc).__name__}: {exc}"
    if settings.ai_api_key:
        text = text.replace(settings.ai_api_key, "***")
    return text[:200]
