"""v1.5 AI 扩展：多轮对话/会话历史、个性化路线、拍照识景。

上游一律 monkeypatch，不花真实额度；覆盖字段校验、状态码、真实落库分组与隔离、
提示词结构（多轮历史、点位目录）、JSON 输出校验与失败降级。
"""

from __future__ import annotations

import base64
import importlib
import json
from uuid import uuid4

import pytest
from app import ai as ai_module
from app.db import execute, fetch_one

ai_api_module = importlib.import_module("app.api.ai")

DEVICE = "66666666-6666-4666-8666-666666666666"
OTHER_DEVICE = "66666666-6666-4666-8666-666666666667"


def _h(device: str = DEVICE) -> dict:
    return {"X-Device-Id": device}


def _sse_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        lines = block.splitlines()
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


def _cleanup_users(device: str) -> None:
    row = fetch_one("SELECT id FROM `user` WHERE device_id = %s", (device,))
    if not row:
        return
    user_id = row["id"]
    execute("DELETE FROM chat_log WHERE user_id = %s", (user_id,))
    execute("DELETE FROM checkin WHERE user_id = %s", (user_id,))
    execute("DELETE FROM favorite WHERE user_id = %s", (user_id,))
    execute("DELETE FROM `user` WHERE id = %s", (user_id,))


@pytest.fixture()
def ai_device(app):
    for device in (DEVICE, OTHER_DEVICE):
        ai_module.reset_rate_limit(device)
        with app.app_context():
            _cleanup_users(device)
    yield DEVICE
    for device in (DEVICE, OTHER_DEVICE):
        ai_module.reset_rate_limit(device)
        with app.app_context():
            _cleanup_users(device)


def test_build_messages_with_history():
    """多轮 history 只取最近 4 轮并截断；question/answer 截断长度受控；无 history 兼容单轮。"""
    spot = {
        "name": "测试桥",
        "district": "测试区",
        "category": "桥梁",
        "summary": "简介",
        "description": "详细",
        "open_time": "全天",
        "ticket": "免费",
    }
    guides = [{"title": "讲解一", "content": "内容一"}, {"title": "讲解二", "content": "内容二"}]
    single = ai_module.build_messages("第一问", spot, guides)
    assert [m["role"] for m in single] == ["system", "user"]
    assert single[-1]["content"] == "第一问"

    history = [
        {"question": f"历史问{i}" + "甲" * 500, "answer": f"历史答{i}" + "乙" * 900} for i in range(6)
    ]
    messages = ai_module.build_messages("它们有什么不同？", spot, guides, history=history)
    assert messages[0]["role"] == "system"
    assert messages[-1] == {"role": "user", "content": "它们有什么不同？"}
    assert len(messages) == 1 + ai_module.HISTORY_TURNS * 2 + 1
    # 只保留最近 4 轮：最早的“历史问0/1”不应出现
    joined = "\n".join(str(m["content"]) for m in messages)
    assert "历史问0" not in joined and "历史问1" not in joined
    assert "历史问2" in joined and "历史问5" in joined
    for m in messages[1:-1]:
        if m["role"] == "user":
            assert len(m["content"]) <= ai_module.HISTORY_QUESTION_CHARS
        else:
            assert len(m["content"]) <= ai_module.HISTORY_ANSWER_CHARS
    # 空历史/不完整历史不产生空消息
    assert len(ai_module.build_messages("问", spot, guides, history=[])) == 2
    assert len(ai_module.build_messages("问", spot, guides, history=[{"question": "q"}]) ) == 2


def test_chat_multi_turn_and_sessions(client, ai_device, monkeypatch, sample_spots, app):
    """第二轮会把第一轮 user/assistant 注入 messages；会话列表/详情可读，其他设备 404。"""
    ai_module.reset_rate_limit(ai_device)
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    captured: list[list[dict]] = []

    def fake_stream(messages):
        captured.append([dict(item) for item in messages])
        return iter(["洛阳桥是一座宋代跨海石桥。"])

    monkeypatch.setattr(ai_module, "stream_upstream", fake_stream)
    spot_id = sample_spots["published"]["id"]
    headers = _h()
    first = client.post(
        "/api/ai/chat",
        json={"question": "洛阳桥是什么桥？", "spot_id": spot_id},
        headers=headers,
    )
    assert first.status_code == 200
    first_events = _sse_events(first.get_data(as_text=True))
    cid = first_events[0][1]["conversation_id"]
    assert first_events[-1][1]["conversation_id"] == cid
    assert len(captured[0]) == 2  # 第一轮只有 system + question

    second = client.post(
        "/api/ai/chat",
        json={"question": "它最特别的地方？", "spot_id": spot_id, "conversation_id": cid},
        headers=headers,
    )
    assert second.status_code == 200
    second_events = _sse_events(second.get_data(as_text=True))
    assert second_events[0][1]["conversation_id"] == cid
    roles = [m["role"] for m in captured[1]]
    assert roles == ["system", "user", "assistant", "user"]
    assert "洛阳桥是什么桥？" in captured[1][1]["content"]
    assert "宋代跨海石桥" in captured[1][2]["content"]
    assert captured[1][-1]["content"] == "它最特别的地方？"

    listed = client.get("/api/ai/conversations", headers=headers)
    assert listed.status_code == 200
    data = listed.get_json()["data"]
    assert data["total"] == 1
    item = data["list"][0]
    assert item["conversation_id"] == cid and item["title"] == "洛阳桥是什么桥？"
    assert item["turns"] == 2 and item["spot_id"] == spot_id and item["spot_name"]
    assert item["last_time"] >= item["first_time"]

    detail = client.get(f"/api/ai/conversations/{cid}", headers=headers)
    assert detail.status_code == 200
    session = detail.get_json()["data"]
    assert session["turns"] == 2 and len(session["messages"]) == 2
    assert session["messages"][0]["question"] == "洛阳桥是什么桥？"
    assert session["messages"][0]["answer"] == "洛阳桥是一座宋代跨海石桥。"
    assert isinstance(session["messages"][0]["boundary"], list)
    assert session["messages"][0]["citations"]  # 有讲解词时带引用标题

    # 另一个设备看不到这个会话
    assert client.get("/api/ai/conversations", headers=_h(OTHER_DEVICE)).get_json()["data"]["total"] == 0
    assert client.get(f"/api/ai/conversations/{cid}", headers=_h(OTHER_DEVICE)).status_code == 404
    assert client.get(f"/api/ai/conversations/{uuid4()}", headers=headers).status_code == 404
    assert client.get("/api/ai/conversations/not-a-uuid", headers=headers).status_code == 400
    # 分页参数校验沿用统一口径
    assert client.get("/api/ai/conversations?page=0", headers=headers).status_code == 400
    with app.app_context():
        assert (fetch_one("SELECT COUNT(*) AS c FROM chat_log WHERE conversation_id=%s", (cid,))["c"]) == 2
        # 先删测试问答：sample_spots 的清理先于 ai_device 执行，不能留下引用测试点位的外键
        execute("DELETE FROM chat_log WHERE conversation_id = %s", (cid,))


def test_route_endpoint_validation_and_success(client, ai_device, monkeypatch, sample_spots):
    """个性化路线：权限/参数/未配置 503；成功响应带真实 spot 摘要；上游失败 502。"""
    headers = _h()
    assert client.post("/api/ai/route", json={"interest": "古桥", "hours": 2}).status_code == 400
    assert (
        client.post("/api/ai/route", json={"interest": " ", "hours": 2}, headers=headers).status_code
        == 400
    )
    assert (
        client.post("/api/ai/route", json={"interest": "古桥", "hours": 0}, headers=headers).status_code
        == 400
    )
    assert (
        client.post("/api/ai/route", json={"interest": "古桥", "hours": 9}, headers=headers).status_code
        == 400
    )
    assert (
        client.post("/api/ai/route", json={"interest": "古桥", "hours": "abc"}, headers=headers).status_code
        == 400
    )
    assert (
        client.post("/api/ai/route", json={"interest": "甲" * 121, "hours": 2}, headers=headers).status_code
        == 400
    )
    ai_module.reset_rate_limit(ai_device)
    monkeypatch.setattr(ai_module, "configured", lambda: False)
    assert (
        client.post("/api/ai/route", json={"interest": "古桥", "hours": 2}, headers=headers).status_code
        == 503
    )
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    pub = sample_spots["published"]["id"]
    empty = sample_spots["empty"]["id"]
    plan = {
        "title": "古桥两小时",
        "summary": "先看桥再看码头",
        "stops": [
            {"spot_id": pub, "spot_name": "已上架", "reason": "看筏形基础", "stay_minutes": 45},
            {"spot_id": empty, "spot_name": "无讲解词", "reason": "散步拍照", "stay_minutes": 30},
        ],
        "total_stay_minutes": 75,
    }
    seen = {}
    monkeypatch.setattr(
        ai_module,
        "generate_route_plan",
        lambda interest, hours, spots: (seen.update(interest=interest, hours=hours, n=len(spots)) or plan),
    )
    ok = client.post("/api/ai/route", json={"interest": "古桥和拍照", "hours": 2}, headers=headers)
    assert ok.status_code == 200, ok.get_json()
    data = ok.get_json()["data"]
    assert data["title"] == "古桥两小时" and data["total_stay_minutes"] == 75
    assert [s["spot_id"] for s in data["stops"]] == [pub, empty]
    assert data["stops"][0]["spot"]["name"] and data["stops"][0]["spot"]["lat"] is not None
    assert data["stops"][0]["reason"] == "看筏形基础" and data["stops"][0]["stay_minutes"] == 45
    assert seen["interest"] == "古桥和拍照" and seen["hours"] == 2.0 and seen["n"] >= 2
    assert data["model"] == ai_module.model_name()

    def boom(interest, hours, spots):
        raise RuntimeError("route upstream down")

    monkeypatch.setattr(ai_module, "generate_route_plan", boom)
    bad = client.post("/api/ai/route", json={"interest": "古桥", "hours": 2}, headers=headers)
    assert bad.status_code == 502


def test_parse_route_plan_rules():
    """路线 JSON：容忍围栏；少于2站/未知点位/重复/缺理由/时间越界都判失败。"""
    spots = {83: {"id": 83, "name": "洛阳桥"}, 2: {"id": 2, "name": "六胜塔"}}
    raw = {
        "title": "桥与塔",
        "summary": "顺路",
        "stops": [
            {"spot_id": 83, "reason": "看桥", "stay_minutes": 60},
            {"spot_id": "2", "reason": "看塔", "stay_minutes": 30},
        ],
    }
    parsed = ai_module.parse_route_plan("```json\n" + json.dumps(raw) + "\n```", spots)
    assert parsed["title"] == "桥与塔" and parsed["total_stay_minutes"] == 90
    assert [s["spot_id"] for s in parsed["stops"]] == [83, 2]
    assert parsed["stops"][0]["spot_name"] == "洛阳桥"

    def bad(mutator):
        broken = json.loads(json.dumps(raw))
        mutator(broken)
        with pytest.raises(ValueError):
            ai_module.parse_route_plan(json.dumps(broken), spots)

    bad(lambda d: d["stops"].pop())
    bad(lambda d: d["stops"][1].update(spot_id=999))
    bad(lambda d: d["stops"][1].update(spot_id=83))
    bad(lambda d: d["stops"][0].update(reason=" "))
    bad(lambda d: d["stops"][0].update(stay_minutes=5))
    bad(lambda d: d["stops"][0].update(stay_minutes="abc"))
    bad(lambda d: d["stops"].extend([{"spot_id": 83, "reason": "x", "stay_minutes": 30}]))
    with pytest.raises(ValueError):
        ai_module.parse_route_plan("no json", spots)


def _image_data_url() -> str:
    return "data:image/jpeg;base64," + base64.b64encode(b"fake-jpeg-bytes-for-validation").decode()


def test_vision_endpoint_validation_and_results(client, ai_device, monkeypatch, sample_spots):
    """AI 识景：设备头/空图/格式/过小图片上限 413/未配置 503；匹配成功/未匹配/上游故障。"""
    headers = _h()
    assert client.post("/api/ai/vision", json={"image": _image_data_url()}).status_code == 400
    assert client.post("/api/ai/vision", json={}, headers=headers).status_code == 400
    assert (
        client.post("/api/ai/vision", json={"image": "data:text/plain;base64,AAAA"}, headers=headers).status_code
        == 400
    )
    assert (
        client.post("/api/ai/vision", json={"image": "data:image/jpeg;base64,@@@@"}, headers=headers).status_code
        == 400
    )
    monkeypatch.setattr(ai_api_module, "VISION_MAX_BYTES", 5)
    assert (
        client.post("/api/ai/vision", json={"image": _image_data_url()}, headers=headers).status_code == 413
    )
    monkeypatch.undo()
    ai_module.reset_rate_limit(ai_device)
    monkeypatch.setattr(ai_module, "configured", lambda: False)
    assert (
        client.post("/api/ai/vision", json={"image": _image_data_url()}, headers=headers).status_code == 503
    )
    monkeypatch.setattr(ai_module, "configured", lambda: True)
    monkeypatch.setattr(ai_module, "reset_rate_limit", ai_module.reset_rate_limit)  # 保持引用方便撤销
    pub = sample_spots["published"]
    result = {
        "matched": True,
        "spot_id": pub["id"],
        "spot_name": pub["name"],
        "confidence": 0.86,
        "evidence": "图片里可见石梁桥墩",
        "intro": "这是一座宋代跨海石桥。",
    }
    monkeypatch.setattr(ai_module, "generate_vision_result", lambda image, spots: result)
    ok = client.post("/api/ai/vision", json={"image": _image_data_url()}, headers=headers)
    assert ok.status_code == 200, ok.get_json()
    data = ok.get_json()["data"]
    assert data["matched"] is True and data["spot_id"] == pub["id"] and data["spot_name"] == pub["name"]
    assert data["confidence"] == 0.86 and data["spot"]["name"] == pub["name"]
    assert data["evidence"] and data["intro"] and data["model"]
    ai_module.reset_rate_limit(ai_device)

    monkeypatch.setattr(
        ai_module, "generate_vision_result", lambda image, spots: {"matched": False, "reason": "照片不是候选点位"}
    )
    unmatched = client.post("/api/ai/vision", json={"image": _image_data_url()}, headers=headers)
    assert unmatched.status_code == 200
    assert unmatched.get_json()["data"]["matched"] is False
    assert "照片" in unmatched.get_json()["data"]["message"]
    ai_module.reset_rate_limit(ai_device)

    def boom(image, spots):
        raise RuntimeError("vision upstream down")

    monkeypatch.setattr(ai_module, "generate_vision_result", boom)
    assert (
        client.post("/api/ai/vision", json={"image": _image_data_url()}, headers=headers).status_code == 502
    )


def test_vision_prompt_and_parser():
    """视觉消息是 system 文本 + user 的 text/image_url 块；解析校验 matched/id/confidence。"""
    spots = {
        83: {"id": 83, "name": "洛阳桥", "district": "洛江区", "category": "桥梁", "summary": "宋代跨海石桥"},
        2: {"id": 2, "name": "六胜塔", "district": "石狮市", "category": "航标", "summary": "石塔"},
    }
    messages = ai_module.build_vision_messages("data:image/jpeg;base64,AAAA", list(spots.values()))
    assert messages[0]["role"] == "system" and "洛阳桥" in messages[0]["content"]
    parts = messages[1]["content"]
    assert parts[0]["type"] == "text" and parts[1]["type"] == "image_url"
    assert parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    matched = ai_module.parse_vision_result(
        '```json\n{"matched":true,"spot_id":83,"confidence":0.9,"evidence":"石梁","intro":"介绍"}\n```',
        spots,
    )
    assert matched["matched"] is True and matched["spot_id"] == 83 and matched["confidence"] == 0.9
    # spot_id 不在目录，但名称匹配目录时可按名称兜底
    by_name = ai_module.parse_vision_result(
        json.dumps({"matched": True, "spot_name": "六胜塔", "confidence": "0.8"}), spots
    )
    assert by_name["matched"] is True and by_name["spot_id"] == 2
    low = ai_module.parse_vision_result(
        json.dumps({"matched": True, "spot_id": 83, "confidence": 0.2}), spots
    )
    assert low["matched"] is False
    assert ai_module.parse_vision_result('{"matched":false,"reason":"无关照片"}', spots)["matched"] is False
    for raw in (
        '{"matched":true,"spot_id":999,"confidence":0.9}',
        '{"matched":true,"spot_id":999,"spot_name":"不存在","confidence":0.9}',
        '{"matched":"maybe"}',
        "not json",
    ):
        with pytest.raises(ValueError):
            ai_module.parse_vision_result(raw, spots)
