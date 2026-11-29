"""值裁空岗候补核对与接管接口。

固定前缀 `/api/referee-dispatch`，避免和通用资源路由 `/api/{module}/{entry_id}`
的动态路径冲突。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import referee_dispatch as dispatch

router = APIRouter(prefix="/api/referee-dispatch", tags=["值裁空岗与候补接管"])


class TakeoverCreatePayload(BaseModel):
    schedule_id: int
    referee_id: int
    operator: str = "赛程经理"
    remark: str | None = None


class TakeoverSignPayload(BaseModel):
    signer: str | None = None


class TakeoverCancelPayload(BaseModel):
    operator: str = "赛程经理"
    reason: str | None = None


class RevokePayload(BaseModel):
    operator: str = "裁判组"
    reason: str | None = None


def _require_schedule(schedule_id: int) -> dict[str, Any]:
    detail = dispatch.vacancy_detail(schedule_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"赛程 {schedule_id} 没有登记值裁空岗")
    return detail


@router.get("/vacancies")
def list_vacancies(include_filled: bool = Query(default=False)) -> dict[str, Any]:
    """从比赛反向检索值裁空岗，供裁判管理生成候补核对单。"""
    items = dispatch.list_vacancies(include_filled=include_filled)
    return {"ok": True, "items": items, "total": len(items)}


@router.get("/vacancies/{schedule_id}")
def get_vacancy(schedule_id: int) -> dict[str, Any]:
    return {"ok": True, "entry": _require_schedule(schedule_id)}


@router.get("/vacancies/{schedule_id}/candidates")
def get_candidates(
    schedule_id: int,
    project: str | None = Query(default=None),
    date: str | None = Query(default=None),
    region: str | None = Query(default=None),
    include_blocked: bool = Query(default=False),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    """按项目资格与可值裁日期筛选候补，返回候补核对单。"""
    _require_schedule(schedule_id)
    checklist = dispatch.candidate_checklist(
        schedule_id,
        project=project,
        date=date,
        region=region,
        include_blocked=include_blocked,
        keyword=keyword,
    )
    return {"ok": True, "entry": checklist}


@router.get("/takeovers")
def list_takeovers(
    schedule_id: int | None = Query(default=None),
    referee: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict[str, Any]:
    items = dispatch.list_takeovers(schedule_id=schedule_id, referee=referee, status=status)
    return {"ok": True, "items": items, "total": len(items)}


@router.get("/takeovers/{takeover_id}")
def get_takeover(takeover_id: int) -> dict[str, Any]:
    entry = dispatch.takeover_detail(takeover_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"值裁接管单 {takeover_id} 不存在")
    return {"ok": True, "entry": entry}


@router.post("/takeovers")
def create_takeover(payload: TakeoverCreatePayload) -> dict[str, Any]:
    entry, message = dispatch.create_takeover(
        payload.schedule_id,
        payload.referee_id,
        operator=payload.operator,
        remark=payload.remark,
    )
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.post("/takeovers/{takeover_id}/sign")
def sign_takeover(takeover_id: int, payload: TakeoverSignPayload | None = None) -> dict[str, Any]:
    entry, message = dispatch.sign_takeover(
        takeover_id, signer=payload.signer if payload else None)
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.post("/takeovers/{takeover_id}/cancel")
def cancel_takeover(takeover_id: int, payload: TakeoverCancelPayload | None = None) -> dict[str, Any]:
    entry, message = dispatch.cancel_takeover(
        takeover_id,
        operator=payload.operator if payload else "赛程经理",
        reason=payload.reason if payload else None,
    )
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.get("/authorizations")
def list_authorizations(
    referee: str | None = Query(default=None),
    event: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict[str, Any]:
    items = dispatch.list_authorizations(referee=referee, event=event, status=status)
    return {"ok": True, "items": items, "total": len(items)}


@router.post("/authorizations/{authorization_id}/revoke")
def revoke_authorization(authorization_id: int, payload: RevokePayload | None = None) -> dict[str, Any]:
    entry, message, conflicts = dispatch.revoke_authorization(
        authorization_id,
        operator=payload.operator if payload else "裁判组",
        reason=payload.reason if payload else None,
    )
    return {
        "ok": entry is not None,
        "message": message,
        "entry": entry,
        "conflicts": conflicts,
    }
