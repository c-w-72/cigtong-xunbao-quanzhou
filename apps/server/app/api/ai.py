"""AI 小导游接口：欢迎语与流式问答。

分层位置：api 层；提示词/上游/限流在 ai.py，记录在 repositories.chat_logs。
依赖方向：api → auth / ai / repositories / utils / response。
关键约束（全部在**开流之前**完成，否则状态码改不了）：
缺设备头 400 → 停用 403 → 空问题/超长 400 → 景点下架 404 → 未配三键 503 → 超频 429。
开流后：meta → delta（多帧）→（先落库）done；上游故障发 error 帧并落脱敏摘要；
客户端断开（GeneratorExit）也要把已生成文本落库。
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import time
from uuid import UUID, uuid4

from flask import Blueprint, Response, request, stream_with_context

from .. import ai
from ..auth import current_user, device_required
from ..errors import BizError
from ..geo import valid_lat, valid_lng  # noqa: F401 - 保留给后续按坐标推荐点位
from ..repositories import chat_logs
from ..repositories import spots as spot_repo
from ..response import ok, page_data
from ..utils import json_body, page_args

ai_bp = Blueprint("ai", __name__)
logger = logging.getLogger(__name__)

VISION_DATA_URL_RE = re.compile(r"^data:image/(jpeg|jpg|png|webp);base64,(.+)$", re.S | re.I)
VISION_MAX_BYTES = 3 * 1024 * 1024
ROUTE_MIN_HOURS = 1
ROUTE_MAX_HOURS = 8

GENERIC_SUGGESTIONS = [
    "这个点位为什么会被列入世界遗产？",
    "现场有哪一处细节最值得我停下来观察？",
    "用一句话向同学介绍这里，你会怎么说？",
]


def _spot_context(spot_id: int | None) -> tuple[dict | None, list[dict]]:
    """取景点与讲解词；spot_id 给了但景点下架/不存在就 404。"""
    if spot_id is None:
        return None, []
    spot = spot_repo.get_published(spot_id)
    if not spot:
        raise BizError(404, "景点不存在或已下架")
    return spot, spot_repo.list_guides_all(spot_id)


def _parse_conversation_id(raw: str) -> str:
    """校验 UUID 格式的会话 id；不合法抛 400。"""
    try:
        return str(UUID(str(raw).strip()))
    except (ValueError, AttributeError, TypeError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "conversation_id", "message": "必须是 UUID"}]
        ) from exc


def _citations_for_spot(spot_id: int | None) -> list[str]:
    """给历史回答补引用标题（与当前 meta.citations 口径一致：前 3 条讲解词标题）。"""
    if not spot_id:
        return []
    try:
        return [guide["title"] for guide in spot_repo.list_guides_all(spot_id)[:3]]
    except Exception:  # noqa: BLE001 - 历史展示失败不影响主流程
        return []


def _public_spot_fields(spot: dict) -> dict:
    """路线/识景响应里内嵌的点位摘要（够前端展示与地图跳转即可）。"""
    return {
        "id": int(spot["id"]),
        "name": spot["name"],
        "district": spot["district"],
        "category": spot["category"],
        "lat": float(spot["lat"]),
        "lng": float(spot["lng"]),
        "image": spot.get("image") or "",
        "summary": spot.get("summary") or "",
    }


@ai_bp.get("/ai/welcome")
@device_required()
def welcome():
    """GET /api/ai/welcome?spot_id=：返回欢迎语与建议问题（不调用大模型）。"""
    raw = request.args.get("spot_id", "").strip()
    spot_id: int | None = None
    if raw != "":
        try:
            spot_id = int(raw)
        except (TypeError, ValueError) as exc:
            raise BizError(
                400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
            ) from exc

    spot, _guides = _spot_context(spot_id)
    if spot:
        text = (
            f"我是刺桐寻宝的 AI 小导游。现在带你逛「{spot['name']}」，"
            f"可以问我它的来历、看点或怎么观察，我不会帮你订票订餐。"
        )
        suggestions = [
            f"{spot['name']}最值得看的一处细节是什么？",
            f"{spot['name']}和泉州海丝有什么关系？",
            "在这里我能完成什么研学小任务？",
        ]
    else:
        text = "我是刺桐寻宝的 AI 小导游，可以问泉州世遗点位的来历、看点和研学任务。"
        suggestions = list(GENERIC_SUGGESTIONS)

    return ok(
        {
            "site_name": ai.SITE_NAME,
            "welcome_text": text,
            "spot_id": spot["id"] if spot else None,
            "spot_name": spot["name"] if spot else None,
            "suggested_questions": suggestions,
        }
    )


@ai_bp.post("/ai/chat")
@device_required(write=True)
def chat():
    """POST /api/ai/chat：SSE 流式问答。"""
    data = json_body()

    question = str(data.get("question") or "").strip()
    if not question:
        raise BizError(400, "参数错误", errors=[{"field": "question", "message": "不能为空"}])
    if len(question) > ai.MAX_QUESTION_LEN:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "question", "message": f"不能超过 {ai.MAX_QUESTION_LEN} 个字符"}],
        )

    conversation_raw = str(data.get("conversation_id") or "").strip()
    conversation_id = _parse_conversation_id(conversation_raw) if conversation_raw else str(uuid4())

    spot_id: int | None = None
    if data.get("spot_id") not in (None, ""):
        try:
            spot_id = int(data["spot_id"])
        except (TypeError, ValueError) as exc:
            raise BizError(
                400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
            ) from exc

    spot, guides = _spot_context(spot_id)

    if not ai.configured():
        raise BizError(503, "AI 服务未配置，请联系管理员补充模型密钥")

    user = current_user()
    ai.check_rate_limit(user["device_id"])

    # 多轮：同一 conversation_id 下取本设备最近 4 轮成功问答作为上下文；无历史时与单轮等价
    history = (
        chat_logs.recent_history(user["id"], conversation_id, limit=ai.HISTORY_TURNS)
        if conversation_raw
        else []
    )
    messages = ai.build_messages(question, spot, guides, history=history)
    provider = ai.PROVIDER_NAME
    model = ai.model_name()
    user_id = user["id"]
    # 回答溯源：与注入提示词的资料保持一致（前 3 条讲解词标题 + 点位名）
    citations = [guide["title"] for guide in guides[:3]]
    spot_name = spot["name"] if spot else None

    def generate():
        yield ai.sse_frame(
            "meta",
            {
                "conversation_id": conversation_id,
                "provider": provider,
                "model": model,
                "spot_id": spot_id,
                "spot_name": spot_name,
                "citations": citations,
            },
        )

        chunks: list[str] = []
        total_chars = 0
        started = time.perf_counter()
        try:
            for piece in ai.stream_upstream(messages):
                # 硬上限：上游即使失控，也只保留前 MAX_ANSWER_CHARS 个字符
                room = ai.MAX_ANSWER_CHARS - total_chars
                if room <= 0:
                    break
                if len(piece) > room:
                    piece = piece[:room]
                chunks.append(piece)
                total_chars += len(piece)
                yield ai.sse_frame("delta", {"content": piece})

            # 先落库再发 done：客户端拿到 log_id 时记录一定已经存在
            log_id = chat_logs.create_log(
                user_id=user_id,
                spot_id=spot_id,
                conversation_id=conversation_id,
                question=question,
                answer="".join(chunks),
                provider=provider,
                model=model,
            )
            ai.record_metric("chat", True, started)
            yield ai.sse_frame(
                "done",
                {
                    "log_id": log_id,
                    "conversation_id": conversation_id,
                    "provider": provider,
                    "model": model,
                    "boundary": ai.detect_boundary("".join(chunks)),
                },
            )
        except GeneratorExit:
            # 学生点了「停止」：已生成的部分照样入库，便于教师复盘
            ai.record_metric("chat", False, started, note="client disconnected")
            chat_logs.create_log(
                user_id=user_id,
                spot_id=spot_id,
                conversation_id=conversation_id,
                question=question,
                answer="".join(chunks),
                provider=provider,
                model=model,
                error_msg="client disconnected",
            )
            raise
        except Exception as exc:  # noqa: BLE001 - 上游任何异常都要转成 error 帧
            ai.record_metric("chat", False, started, note=ai.sanitize_error(exc))
            chat_logs.create_log(
                user_id=user_id,
                spot_id=spot_id,
                conversation_id=conversation_id,
                question=question,
                answer="".join(chunks),
                provider=provider,
                model=model,
                error_msg=ai.sanitize_error(exc),
            )
            yield ai.sse_frame("error", {"code": 503, "message": "大模型服务暂时不可用"})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            # 关掉 Nginx 缓冲，否则 delta 会被攒成一坨再吐
            "X-Accel-Buffering": "no",
        },
    )


@ai_bp.post("/ai/quiz")
@device_required(write=True)
def quiz():
    """POST /api/ai/quiz：按点位讲解词让大模型出 3 道研学小测单选题。

    开流前校验顺序：设备头 400 → 停用 403 → spot_id 缺失/非法 400 → 景点下架 404
    → 未配置 503 → 限流 429（与 /api/ai/chat 共用每设备 10 次/分钟额度）；
    上游异常或输出格式不合法时重试一次，仍失败返回 502。
    """
    data = json_body()
    raw_spot = data.get("spot_id")
    if raw_spot in (None, ""):
        raise BizError(400, "参数错误", errors=[{"field": "spot_id", "message": "不能为空"}])
    try:
        spot_id = int(raw_spot)
    except (TypeError, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "spot_id", "message": "必须是整数"}]
        ) from exc

    spot, guides = _spot_context(spot_id)
    if not ai.configured():
        raise BizError(503, "AI 服务未配置，请联系管理员补充模型密钥")

    user = current_user()
    ai.check_rate_limit(user["device_id"])
    try:
        questions = ai.generate_quiz(spot, guides)
    except Exception as exc:
        logger.warning("ai quiz failed: %s", ai.sanitize_error(exc))
        raise BizError(502, "小测生成暂时不可用，请稍后再试") from exc

    return ok(
        {
            "spot_id": spot["id"],
            "spot_name": spot["name"],
            "questions": questions,
        }
    )


@ai_bp.get("/ai/conversations")
@device_required()
def list_conversations():
    """GET /api/ai/conversations：本设备的会话历史列表（按最后消息时间倒序）。"""
    page, page_size = page_args(20)
    user = current_user()
    items, total = chat_logs.list_sessions(user["id"], page, page_size)
    return ok(page_data(items, page, page_size, total))


@ai_bp.get("/ai/conversations/<conversation_id>")
@device_required()
def get_conversation(conversation_id: str):
    """GET /api/ai/conversations/{conversation_id}：会话详情（仅本人设备；不存在 404）。"""
    cid = _parse_conversation_id(conversation_id)
    user = current_user()
    session = chat_logs.get_session(user["id"], cid)
    if not session:
        raise BizError(404, "会话不存在或已过期")
    citations = _citations_for_spot(session.get("spot_id"))
    for message in session["messages"]:
        message["boundary"] = ai.detect_boundary(message.get("answer") or "")
        message["citations"] = citations
    return ok(session)


@ai_bp.post("/ai/route")
@device_required(write=True)
def personalized_route():
    """POST /api/ai/route：按兴趣与可支配时长生成个性化研学路线（不落库）。

    校验顺序：设备头 400 → 停用 403 → 参数 400 → 未配置 503 → 限流 429（与 chat/quiz 共用）；
    上游异常/JSON 不合法重试一次后 502。响应里回的每个 stop 都带后端补全的点位摘要。
    """
    data = json_body()
    interest = str(data.get("interest") or "").strip()
    errors: list[dict] = []
    if not interest:
        errors.append({"field": "interest", "message": "说说你的兴趣，例如古桥、拍照、寺庙"})
    elif len(interest) > ai.ROUTE_MAX_INTEREST_LEN:
        errors.append({"field": "interest", "message": f"不能超过 {ai.ROUTE_MAX_INTEREST_LEN} 个字符"})
    raw_hours = data.get("hours", None)
    hours: float | None = None
    if raw_hours is None or isinstance(raw_hours, bool):
        errors.append({"field": "hours", "message": "请选择 1—8 小时的可支配时长"})
    else:
        try:
            hours = float(raw_hours)
        except (TypeError, ValueError):
            errors.append({"field": "hours", "message": "必须是 1—8 的数字"})
        else:
            if not ROUTE_MIN_HOURS <= hours <= ROUTE_MAX_HOURS:
                errors.append({"field": "hours", "message": "只能在 1—8 小时之间"})
    excluded_ids: list[int] = []
    raw_excluded = data.get("exclude_spot_ids") or []
    if not isinstance(raw_excluded, list):
        errors.append({"field": "exclude_spot_ids", "message": "必须是点位 id 数组"})
    else:
        for item in raw_excluded:
            if isinstance(item, bool):
                errors.append({"field": "exclude_spot_ids", "message": "点位 id 必须是正整数"})
                break
            try:
                number = int(item)
            except (TypeError, ValueError):
                errors.append({"field": "exclude_spot_ids", "message": "点位 id 必须是正整数"})
                break
            if number <= 0 or number in excluded_ids:
                if number <= 0:
                    errors.append({"field": "exclude_spot_ids", "message": "点位 id 必须是正整数"})
                    break
                continue
            excluded_ids.append(number)
        if len(excluded_ids) > 50:
            errors.append({"field": "exclude_spot_ids", "message": "最多排除 50 个点位"})
    if errors:
        raise BizError(400, "参数错误", errors=errors)
    if not ai.configured():
        raise BizError(503, "AI 服务未配置，请联系管理员补充模型密钥")

    user = current_user()
    ai.check_rate_limit(user["device_id"])
    spots, _total = spot_repo.list_published(1, 100)
    if len(spots) < ai.ROUTE_MIN_STOPS:
        raise BizError(503, "当前可用的研学点位不足，暂时不能规划路线")
    if excluded_ids:
        spots = [spot for spot in spots if int(spot["id"]) not in excluded_ids]
        if len(spots) < ai.ROUTE_MIN_STOPS:
            raise BizError(400, "已避开已点亮站点后，未打卡点位不足 2 个；可以换条路线或查看通关证书")
    try:
        plan = ai.generate_route_plan(interest, hours, spots)
    except Exception as exc:  # 上游/格式异常统一转 502
        logger.warning("ai route failed: %s", ai.sanitize_error(exc))
        raise BizError(502, "路线规划暂时不可用，请稍后再试") from exc
    by_id = {int(spot["id"]): spot for spot in spots}
    stops = []
    for stop in plan["stops"]:
        spot = by_id.get(stop["spot_id"])
        if not spot:
            continue
        stops.append(
            {
                "spot_id": stop["spot_id"],
                "spot_name": stop["spot_name"],
                "reason": stop["reason"],
                "stay_minutes": stop["stay_minutes"],
                "spot": _public_spot_fields(spot),
            }
        )
    return ok(
        {
            "title": plan["title"],
            "summary": plan["summary"],
            "interest": interest,
            "hours": hours,
            "total_stay_minutes": plan["total_stay_minutes"],
            "stops": stops,
            "provider": ai.PROVIDER_NAME,
            "model": ai.model_name(),
            "replanned": bool(excluded_ids),
            "excluded_count": len(excluded_ids),
        }
    )


@ai_bp.post("/ai/vision")
@device_required(write=True)
def recognize_photo():
    """POST /api/ai/vision：上传压缩后的照片 data URL，AI 识别是哪一个候选点位。

    请求体 {image: "data:image/jpeg;base64,..."}；校验图片类型/大小 → 未配置 503 → 限流 429 →
    上游识别；匹配成功返回 spot_id、spot 摘要、置信度、线索与介绍；未匹配返回 matched=false。
    """
    data = json_body()
    image_raw = data.get("image")
    if not isinstance(image_raw, str) or not image_raw.strip():
        raise BizError(400, "参数错误", errors=[{"field": "image", "message": "请选择/拍摄一张照片"}])
    match = VISION_DATA_URL_RE.match(image_raw.strip())
    if not match:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "image", "message": "只支持 JPEG/PNG/WebP 的 base64 data URL"}],
        )
    try:
        decoded = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BizError(
            400, "参数错误", errors=[{"field": "image", "message": "图片 base64 无效"}]
        ) from exc
    if not decoded:
        raise BizError(400, "参数错误", errors=[{"field": "image", "message": "图片内容为空"}])
    if len(decoded) > VISION_MAX_BYTES:
        raise BizError(413, "图片太大，请压缩到 3MB 以内后再试")
    if not ai.configured():
        raise BizError(503, "AI 服务未配置，请联系管理员补充模型密钥")

    user = current_user()
    ai.check_rate_limit(user["device_id"])
    spots, _total = spot_repo.list_published(1, 100)
    if not spots:
        raise BizError(503, "当前没有上架点位，暂时不能识景")
    try:
        result = ai.generate_vision_result(image_raw.strip(), spots)
    except Exception as exc:  # 上游/格式异常统一转 502
        logger.warning("ai vision failed: %s", ai.sanitize_error(exc))
        raise BizError(502, "识景服务暂时不可用，请稍后再试") from exc
    if not result.get("matched"):
        return ok(
            {
                "matched": False,
                "message": result.get("reason")
                or "没有认出这是哪个研学点，换个角度或更清晰的照片再试试",
            }
        )
    by_id = {int(spot["id"]): spot for spot in spots}
    spot = by_id[result["spot_id"]]
    return ok(
        {
            "matched": True,
            "spot_id": result["spot_id"],
            "spot_name": result["spot_name"],
            "confidence": result["confidence"],
            "evidence": result["evidence"],
            "intro": result["intro"],
            "spot": _public_spot_fields(spot),
            "provider": ai.PROVIDER_NAME,
            "model": ai.model_name(),
        }
    )


def _dump(payload: dict) -> str:
    """调试用：把 payload 转成 JSON 字符串（保持中文可读）。"""
    return json.dumps(payload, ensure_ascii=False)
