"""AI 小导游接口：欢迎语与流式问答。

分层位置：api 层；提示词/上游/限流在 ai.py，记录在 repositories.chat_logs。
依赖方向：api → auth / ai / repositories / utils / response。
关键约束（全部在**开流之前**完成，否则状态码改不了）：
缺设备头 400 → 停用 403 → 空问题/超长 400 → 景点下架 404 → 未配三键 503 → 超频 429。
开流后：meta → delta（多帧）→（先落库）done；上游故障发 error 帧并落脱敏摘要；
客户端断开（GeneratorExit）也要把已生成文本落库。
"""

from __future__ import annotations

import json
import logging
from uuid import UUID, uuid4

from flask import Blueprint, Response, request, stream_with_context

from .. import ai
from ..auth import current_user, device_required
from ..errors import BizError
from ..geo import valid_lat, valid_lng  # noqa: F401 - 保留给后续按坐标推荐点位
from ..repositories import chat_logs
from ..repositories import spots as spot_repo
from ..response import ok
from ..utils import json_body

ai_bp = Blueprint("ai", __name__)
logger = logging.getLogger(__name__)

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
    if conversation_raw:
        try:
            conversation_id = str(UUID(conversation_raw))
        except ValueError as exc:
            raise BizError(
                400, "参数错误", errors=[{"field": "conversation_id", "message": "必须是 UUID"}]
            ) from exc
    else:
        conversation_id = str(uuid4())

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

    messages = ai.build_messages(question, spot, guides)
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


def _dump(payload: dict) -> str:
    """调试用：把 payload 转成 JSON 字符串（保持中文可读）。"""
    return json.dumps(payload, ensure_ascii=False)
