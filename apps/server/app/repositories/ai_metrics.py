"""AI 可观测性（ai_call_metric）：非流式调用耗时/成功/失败/回退/Token。"""

from __future__ import annotations

from ..db import fetch_all, fetch_one, insert
from ..utils import fmt_time


def record(
    *,
    kind: str,
    ok: bool,
    latency_ms: int,
    fallback: bool = False,
    tokens: int = 0,
    provider: str = "",
    model: str = "",
    note: str = "",
) -> None:
    """写指标失败绝不影响业务（调用方仍会包一层 try）。"""
    insert(
        "INSERT INTO ai_call_metric (kind, ok, fallback, latency_ms, tokens, provider, model, note) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            kind[:24],
            1 if ok else 0,
            1 if fallback else 0,
            max(0, min(3600000, int(latency_ms))),
            max(0, min(100000000, int(tokens))),
            provider[:32],
            model[:64],
            note[:200],
        ),
    )


def summary(days: int = 7) -> dict:
    days = max(1, min(90, int(days)))
    where = f"create_time >= DATE_SUB(NOW(), INTERVAL {days} DAY)"
    overall = fetch_one(
        f"SELECT COUNT(*) AS calls, COALESCE(SUM(ok),0) AS ok_count, "
        f"       COALESCE(SUM(fallback),0) AS fallback_count, "
        f"       COALESCE(SUM(tokens),0) AS tokens, "
        f"       COALESCE(ROUND(AVG(latency_ms)),0) AS avg_latency_ms "
        f"FROM ai_call_metric WHERE {where}"
    ) or {}
    calls = int(overall.get("calls") or 0)
    ok_count = int(overall.get("ok_count") or 0)
    by_kind_rows = fetch_all(
        f"SELECT kind, COUNT(*) AS calls, COALESCE(SUM(ok),0) AS ok_count, "
        f"       COALESCE(SUM(fallback),0) AS fallback_count, "
        f"       COALESCE(ROUND(AVG(latency_ms)),0) AS avg_latency_ms, "
        f"       COALESCE(SUM(tokens),0) AS tokens "
        f"FROM ai_call_metric WHERE {where} GROUP BY kind ORDER BY calls DESC"
    )
    daily_rows = fetch_all(
        f"SELECT DATE_FORMAT(create_time, '%%m-%%d') AS day, COUNT(*) AS calls, "
        f"       COALESCE(SUM(ok),0) AS ok_count, COALESCE(SUM(fallback),0) AS fallback_count, "
        f"       COALESCE(ROUND(AVG(latency_ms)),0) AS avg_latency_ms, "
        f"       COALESCE(SUM(tokens),0) AS tokens "
        f"FROM ai_call_metric WHERE {where} "
        f"GROUP BY DATE_FORMAT(create_time, '%%m-%%d') ORDER BY MIN(create_time)"
    )
    recent = fetch_all(
        "SELECT kind, ok, fallback, latency_ms, tokens, provider, model, note, create_time "
        "FROM ai_call_metric ORDER BY id DESC LIMIT 12"
    )
    return {
        "days": days,
        "overall": {
            "calls": calls,
            "ok_count": ok_count,
            "failed_count": calls - ok_count,
            "fallback_count": int(overall.get("fallback_count") or 0),
            "success_rate": round(ok_count / calls * 100) if calls else 0,
            "avg_latency_ms": int(overall.get("avg_latency_ms") or 0),
            "tokens": int(overall.get("tokens") or 0),
        },
        "by_kind": [
            {
                "kind": row["kind"],
                "calls": int(row["calls"] or 0),
                "ok_count": int(row["ok_count"] or 0),
                "failed_count": int(row["calls"] or 0) - int(row["ok_count"] or 0),
                "fallback_count": int(row["fallback_count"] or 0),
                "avg_latency_ms": int(row["avg_latency_ms"] or 0),
                "tokens": int(row["tokens"] or 0),
            }
            for row in by_kind_rows
        ],
        "daily": [
            {
                "day": row["day"],
                "calls": int(row["calls"] or 0),
                "ok_count": int(row["ok_count"] or 0),
                "fallback_count": int(row["fallback_count"] or 0),
                "avg_latency_ms": int(row["avg_latency_ms"] or 0),
                "tokens": int(row["tokens"] or 0),
            }
            for row in daily_rows
        ],
        "recent": [
            {
                "kind": row["kind"],
                "ok": bool(row["ok"]),
                "fallback": bool(row["fallback"]),
                "latency_ms": int(row["latency_ms"] or 0),
                "tokens": int(row["tokens"] or 0),
                "provider": row["provider"],
                "model": row["model"],
                "note": row["note"],
                "create_time": fmt_time(row["create_time"]),
            }
            for row in recent
        ],
    }
