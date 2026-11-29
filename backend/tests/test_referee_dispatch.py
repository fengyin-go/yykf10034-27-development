"""值裁空岗候补核对与接管办理测试。

覆盖场景：
  - 从比赛反向检索值裁空岗，生成候补核对单
  - 按项目资格 / 可值裁日期 / 区域筛选候补，跨区域提交接管要拦下
  - 发起接管未签认时赛程保留空岗，候补报名不能通过确认
  - 未签认时撤销授权：失效通知与在办接管冲突，原单不可完成
  - 撤销后另一场新接管不能再选该裁判
  - 已办接管复查看到选用时级别与有效范围
"""
from __future__ import annotations

import pytest

from app.services import referee_dispatch as dispatch
from app.services import service_for
from app.store import store

LI_ID = 10
MATCH_12 = 12
LI_AUTH_ID = 1


@pytest.fixture(autouse=True)
def _fresh_store():
    store.reset()
    yield
    store.reset()


class TestVacancyLookup:
    def test_match_12_has_missing_head_referee(self):
        detail = dispatch.vacancy_detail(MATCH_12)
        assert detail is not None
        assert detail["轮次"] == "第12轮"
        assert detail["空岗岗位"] == "主裁"
        assert detail["值裁空岗"] is True
        assert detail["接班裁判"] == ""

    def test_vacancies_hide_filled_once_signed(self):
        takeover, _ = dispatch.create_takeover(MATCH_12, LI_ID)
        dispatch.sign_takeover(takeover["id"])
        ids = [item["赛程id"] for item in dispatch.list_vacancies()]
        assert MATCH_12 not in ids


class TestCandidateChecklist:
    def test_filters_by_project_and_availability_date(self):
        checklist = dispatch.candidate_checklist(MATCH_12)
        names = [item["裁判姓名"] for item in checklist["items"]]
        assert names == ["李裁判"]
        assert checklist["可接管人数"] == 1
        assert checklist["筛选条件"]["项目资格"] == "篮球"
        assert checklist["筛选条件"]["可值裁日期"] == "2026-10-20"

    def test_referee_with_wrong_project_excluded(self):
        names = [i["裁判姓名"] for i in dispatch.candidate_checklist(MATCH_12)["items"]]
        assert "孙裁判" not in names  # 擅长排球

    def test_referee_unavailable_on_match_date_excluded(self):
        names = [i["裁判姓名"] for i in dispatch.candidate_checklist(MATCH_12)["items"]]
        assert "赵裁判" not in names  # 可值裁日期 2026-10-22

    def test_cross_region_candidate_blocked(self):
        checklist = dispatch.candidate_checklist(MATCH_12, include_blocked=True)
        wang = next(i for i in checklist["items"] if i["裁判姓名"] == "王裁判")
        assert wang["是否可接管"] is False
        assert any("跨区域" in reason for reason in wang["拦截原因"])

    def test_authorization_only_valid_for_event_and_item(self):
        checklist = dispatch.candidate_checklist(MATCH_12, include_blocked=True)
        qian = next(i for i in checklist["items"] if i["裁判姓名"] == "钱裁判")
        assert qian["是否可接管"] is False
        assert any("授权赛事" in reason for reason in qian["拦截原因"])

    def test_cross_region_takeover_is_rejected(self):
        wang = store.find("referee", 11)
        entry, message = dispatch.create_takeover(MATCH_12, int(wang["id"]))
        assert entry is None
        assert "跨区域" in message


class TestTakeoverFlow:
    def test_pending_takeover_keeps_vacancy(self):
        takeover, message = dispatch.create_takeover(MATCH_12, LI_ID)
        assert takeover is not None
        assert takeover["status"] == dispatch.TAKEOVER_PENDING
        assert "签认" in message
        assert dispatch.vacancy_detail(MATCH_12)["值裁空岗"] is True
        assert dispatch.vacancy_filled(store.find("schedule", MATCH_12)) is False

    def test_candidate_registration_alone_cannot_confirm_schedule(self):
        dispatch.create_takeover(MATCH_12, LI_ID)
        schedule_service = service_for("schedule")
        entry, message = schedule_service.run_action(MATCH_12, "确认赛程")
        assert entry is None
        assert "空岗" in message and "签认" in message

    def test_signed_takeover_fills_vacancy_and_allows_confirmation(self):
        takeover, _ = dispatch.create_takeover(MATCH_12, LI_ID)
        signed, message = dispatch.sign_takeover(takeover["id"])
        assert signed is not None
        assert signed["status"] == dispatch.TAKEOVER_SIGNED
        assert "补齐" in message
        assert dispatch.vacancy_detail(MATCH_12)["值裁空岗"] is False

        entry, _ = service_for("schedule").run_action(MATCH_12, "确认赛程")
        assert entry is not None
        assert entry["status"] == "已确认"
        assert entry["裁判人员"] == "李裁判"

    def test_takeover_snapshot_keeps_level_and_scope(self):
        takeover, _ = dispatch.create_takeover(MATCH_12, LI_ID)
        detail = dispatch.takeover_detail(takeover["id"])
        assert detail["选用级别"] == "国际级"
        assert detail["有效范围"] == "2026全国篮球锦标赛/篮球（临时值裁）"
        assert detail["选用时快照"]["选用时区域"] == "华东赛区"

        # 授权撤销后，复查仍是选用当时的快照
        dispatch.revoke_authorization(LI_AUTH_ID, reason="临时值裁资格撤销")
        after = dispatch.takeover_detail(takeover["id"])
        assert after["选用级别"] == "国际级"
        assert after["有效范围"] == "2026全国篮球锦标赛/篮球（临时值裁）"


class TestRevokeConflictsWithInflight:
    def test_revoke_marks_pending_takeover_invalid(self):
        takeover, _ = dispatch.create_takeover(MATCH_12, LI_ID)
        auth, message, conflicts = dispatch.revoke_authorization(
            LI_AUTH_ID, reason="临时值裁资格撤销")
        assert auth is not None
        assert auth["授权状态"] == "已撤销"
        assert conflicts and conflicts[0]["接管单id"] == takeover["id"]
        assert "失效通知" in conflicts[0]

        detail = dispatch.takeover_detail(takeover["id"])
        assert detail["status"] == dispatch.TAKEOVER_INVALID
        assert detail["可完成"] is False
        assert "临时值裁资格被撤销" in detail["未办结原因"]

    def test_invalid_takeover_cannot_be_signed_and_vacancy_remains(self):
        takeover, _ = dispatch.create_takeover(MATCH_12, LI_ID)
        dispatch.revoke_authorization(LI_AUTH_ID)
        signed, message = dispatch.sign_takeover(takeover["id"])
        assert signed is None
        assert "失效" in message
        assert dispatch.vacancy_detail(MATCH_12)["值裁空岗"] is True

    def test_schedule_still_blocked_after_revoke(self):
        dispatch.create_takeover(MATCH_12, LI_ID)
        dispatch.revoke_authorization(LI_AUTH_ID)
        entry, message = service_for("schedule").run_action(MATCH_12, "确认赛程")
        assert entry is None
        assert "空岗" in message

    def test_revoked_referee_cannot_take_new_takeover_elsewhere(self):
        dispatch.create_takeover(MATCH_12, LI_ID)
        dispatch.revoke_authorization(LI_AUTH_ID)
        # 另一场同样缺主裁，李仍在名册且当日可值裁，但授权已撤销
        entry, message = dispatch.create_takeover(11, LI_ID)
        assert entry is None
        assert "已撤销" in message

    def test_other_event_authorization_untouched(self):
        dispatch.revoke_authorization(LI_AUTH_ID)
        remaining = dispatch.list_authorizations(referee="李裁判", status="有效")
        assert [row["赛事"] for row in remaining] == ["2026乒乓球超级联赛"]

    def test_referee_with_no_remaining_candidate_can_requery(self):
        dispatch.create_takeover(MATCH_12, LI_ID)
        dispatch.revoke_authorization(LI_AUTH_ID)
        checklist = dispatch.candidate_checklist(MATCH_12)
        assert checklist["可接管人数"] == 0

        blocked = dispatch.candidate_checklist(MATCH_12, include_blocked=True)
        li = next(i for i in blocked["items"] if i["裁判姓名"] == "李裁判")
        assert li["是否可接管"] is False
        assert any("已撤销" in reason for reason in li["拦截原因"])

        vacancy = dispatch.vacancy_detail(MATCH_12)
        reasons = [row["未办结原因"] for row in vacancy["接管单"]]
        assert any("临时值裁资格被撤销" in reason for reason in reasons)
