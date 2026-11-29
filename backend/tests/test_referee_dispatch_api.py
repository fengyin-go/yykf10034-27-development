"""值裁空岗候补核对 / 接管办理 HTTP 接口测试（直接调用路由函数，无需额外测试依赖）。"""
from __future__ import annotations

import pytest

from app.routers.referee_dispatch import (
    TakeoverCreatePayload,
    TakeoverSignPayload,
    get_candidates,
    get_takeover,
    get_vacancy,
    list_takeovers,
    list_vacancies,
    revoke_authorization,
    RevokePayload,
)
from app.services import service_for
from app.store import store


@pytest.fixture(autouse=True)
def _fresh_store():
    store.reset()
    yield
    store.reset()


def test_vacancy_endpoint_lists_match_12():
    payload = list_vacancies(include_filled=False)
    ids = [item["赛程id"] for item in payload["items"]]
    assert 12 in ids
    detail = get_vacancy(12)
    assert detail["entry"]["空岗岗位"] == "主裁"


def test_candidate_endpoint_defaults_to_eligible_only():
    payload = get_candidates(12, project=None, date=None, region=None,
                             include_blocked=False, keyword=None)
    names = [item["裁判姓名"] for item in payload["entry"]["items"]]
    assert names == ["李裁判"]


def test_takeover_and_revoke_endpoints():
    from app.routers.referee_dispatch import create_takeover

    created = create_takeover(TakeoverCreatePayload(schedule_id=12, referee_id=10))
    assert created["ok"] is True
    takeover_id = created["entry"]["id"]

    revoked = revoke_authorization(1, RevokePayload(reason="临时值裁资格撤销"))
    assert revoked["ok"] is True
    assert revoked["conflicts"][0]["接管单id"] == takeover_id

    detail = get_takeover(takeover_id)
    assert detail["entry"]["可完成"] is False
    assert "撤销" in detail["entry"]["未办结原因"]

    blocked = create_takeover(TakeoverCreatePayload(schedule_id=11, referee_id=10))
    assert blocked["ok"] is False
    assert "已撤销" in blocked["message"]


def test_schedule_confirmation_uses_actual_takeover_result():
    from app.routers.referee_dispatch import create_takeover, sign_takeover

    created = create_takeover(TakeoverCreatePayload(schedule_id=12, referee_id=10))
    takeover_id = created["entry"]["id"]
    schedule_service = service_for("schedule")

    entry, message = schedule_service.run_action(12, "确认赛程")
    assert entry is None and "签认" in message

    signed = sign_takeover(takeover_id, TakeoverSignPayload())
    assert signed["ok"] is True

    entry, _ = schedule_service.run_action(12, "确认赛程")
    assert entry is not None and entry["status"] == "已确认"

    listings = list_takeovers(schedule_id=12, referee=None, status=None)
    assert listings["items"][0]["status"] == "已接班"
