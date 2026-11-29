"""值裁空岗候补核对与接管办理。

业务背景
--------
比赛出现值裁空岗（如第 12 场篮球比赛缺主裁）时，场务不再逐个问裁判，
而是在裁判管理里从比赛反向检索「候补核对单」，按比赛项目资格和可值裁日期
筛出候补，由赛程经理选择裁判并发起「值裁接管单」。

关键约束
--------
1. 候补资格只对授权赛事、授权比赛项目有效，并且必须同区域；跨区域提交接管要拦下。
2. 发起接管只是把接管单交给裁判，须裁判签认「已接班」才算补齐；未接班前
   赛程单必须保留值裁空岗，候补报名本身不能通过「确认赛程」。
3. 接管单在选用时固化裁判级别与有效范围，后续复查按当时快照显示。
4. 裁判尚未签认时授权被撤销，撤销产生的失效通知会与在办接管冲突：
   接管单立即失效、不可再签认，赛程继续保留空岗并记录未办结原因。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.store import store

AUTH_MODULE = "referee_authorization"
TAKEOVER_MODULE = "referee_takeover"

TAKEOVER_PENDING = "待签认"
TAKEOVER_SIGNED = "已接班"
TAKEOVER_INVALID = "已失效"
TAKEOVER_CANCELLED = "已撤回"

AUTH_VALID = "有效"
AUTH_REVOKED = "已撤销"

VACANCY_FILLED_MESSAGE = (
    "该场次值裁空岗已由接管单补齐，不能再发起接管"
)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _text(value: Any) -> str:
    return str(value if value is not None else "").strip()


def _is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return _text(value).casefold() in {"true", "1", "是", "yes", "y"}


def _split_multi(value: Any) -> list[str]:
    return [item.strip() for item in re.split(r"[,，、;；/\s]+", _text(value)) if item.strip()]


def _date_available(value: Any, match_date: str) -> bool:
    """可值裁日期允许单日、多日以及 `起始~结束` / `起始 至 结束` 区间。"""
    if not match_date:
        return True
    raw = _text(value)
    if not raw:
        return False
    for token in re.split(r"[,，、;；\n]+", raw):
        token = token.strip()
        if not token:
            continue
        if token == match_date:
            return True
        if "~" in token or "至" in token:
            parts = re.split(r"~|至", token)
            if len(parts) == 2 and parts[0].strip() <= match_date <= parts[1].strip():
                return True
    return False


def _project_matches(referee: dict[str, Any], item: str) -> bool:
    if not item:
        return True
    skills = _split_multi(referee.get("擅长项目"))
    return any(skill == item or item.casefold() in skill.casefold() for skill in skills)


def _same_region(referee: dict[str, Any], schedule: dict[str, Any]) -> bool:
    region = _text(schedule.get("所属区域"))
    if not region:
        return True
    return _text(referee.get("所属区域")) == region


def _schedule_label(schedule: dict[str, Any]) -> str:
    return (
        f"{schedule.get('关联赛事', '')} {schedule.get('轮次', '')}"
        f"（{schedule.get('比赛日期', '')}）"
    ).strip()


def _find_schedule(schedule_id: int) -> dict[str, Any] | None:
    return store.find("schedule", schedule_id)


def _find_referee(referee_id: int) -> dict[str, Any] | None:
    return store.find("referee", referee_id)


def _find_referee_by_name(name: str) -> dict[str, Any] | None:
    for row in store.rows("referee"):
        if _text(row.get("裁判姓名")) == name:
            return row
    return None


def _takeovers() -> list[dict[str, Any]]:
    return store.rows(TAKEOVER_MODULE)


def _authorizations() -> list[dict[str, Any]]:
    return store.rows(AUTH_MODULE)


def is_vacancy(schedule: dict[str, Any]) -> bool:
    """赛程单是否登记了值裁空岗。"""
    return bool(_text(schedule.get("空岗岗位"))) or _is_true(schedule.get("值裁空岗"))


def signed_takeover(schedule_id: int) -> dict[str, Any] | None:
    """返回该场次实际已签认接班的接管单（确认赛程以此为准）。"""
    for row in _takeovers():
        if (int(row.get("关联赛程", 0) or 0) == int(schedule_id)
                and row.get("status") == TAKEOVER_SIGNED):
            return row
    return None


def vacancy_filled(schedule: dict[str, Any]) -> bool:
    if not is_vacancy(schedule):
        return True
    if signed_takeover(int(schedule.get("id", 0))) is not None:
        return True
    # 没有实际接管结果时，即使标志位被改掉也不能视为补齐
    return False


def _valid_authorization(
    referee_name: str, event: str, item: str,
) -> dict[str, Any] | None:
    for row in _authorizations():
        if _text(row.get("裁判姓名")) != referee_name:
            continue
        if _text(row.get("赛事")) != event:
            continue
        if _text(row.get("比赛项目")) != item:
            continue
        if row.get("授权状态", row.get("status")) != AUTH_VALID:
            continue
        return row
    return None


def _in_flight_takeover(schedule_id: int, referee_name: str) -> dict[str, Any] | None:
    for row in _takeovers():
        if (int(row.get("关联赛程", 0) or 0) == int(schedule_id)
                and _text(row.get("候选裁判")) == referee_name
                and row.get("status") == TAKEOVER_PENDING):
            return row
    return None


def _signed_takeover_by(schedule_id: int, referee_name: str) -> dict[str, Any] | None:
    for row in _takeovers():
        if (int(row.get("关联赛程", 0) or 0) == int(schedule_id)
                and _text(row.get("候选裁判")) == referee_name
                and row.get("status") == TAKEOVER_SIGNED):
            return row
    return None


def evaluate_candidate(
    referee: dict[str, Any], schedule: dict[str, Any],
) -> dict[str, Any]:
    """对单个裁判做候补资格核对，返回可接管结论和逐项拦截原因。"""
    blockers: list[str] = []
    event = _text(schedule.get("关联赛事"))
    item = _text(schedule.get("比赛项目"))
    match_date = _text(schedule.get("比赛日期"))

    if item and not _project_matches(referee, item):
        blockers.append(f"项目资格不符：擅长「{referee.get('擅长项目', '')}」，本场项目「{item}」")
    if match_date and not _date_available(referee.get("可值裁日期"), match_date):
        blockers.append(f"可值裁日期不含比赛日：{match_date}")
    if not _same_region(referee, schedule):
        blockers.append(
            f"跨区域接管不允许：裁判属「{_text(referee.get('所属区域')) or '未登记区域'}」，"
            f"空岗属「{_text(schedule.get('所属区域'))}」"
        )

    authorization = _valid_authorization(_text(referee.get("裁判姓名")), event, item)
    if authorization is None:
        revoked = None
        for row in _authorizations():
            if (_text(row.get("裁判姓名")) == _text(referee.get("裁判姓名"))
                    and _text(row.get("赛事")) == event
                    and _text(row.get("比赛项目")) == item):
                revoked = row
                break
        if revoked is not None and revoked.get("授权状态", revoked.get("status")) == AUTH_REVOKED:
            blockers.append(
                f"值裁授权已撤销：{event}/{item}（授权 #{revoked.get('id')}，"
                f"撤销时间 {revoked.get('撤销时间', '')}）"
            )
        else:
            blockers.append(f"缺少有效值裁授权：资格只用于授权赛事「{event}」和项目「{item}」")

    if not blockers and authorization is not None:
        auth_region = _text(authorization.get("所属区域"))
        schedule_region = _text(schedule.get("所属区域"))
        if auth_region and schedule_region and auth_region != schedule_region:
            blockers.append(
                f"跨区域接管不允许：授权范围属「{auth_region}」，空岗属「{schedule_region}」"
            )

    if _in_flight_takeover(int(schedule.get("id", 0)), _text(referee.get("裁判姓名"))):
        blockers.append("该裁判已有一张在办接管单，等待签认")
    if _signed_takeover_by(int(schedule.get("id", 0)), _text(referee.get("裁判姓名"))):
        blockers.append("该裁判已签认本场接管")

    return {
        "裁判id": referee.get("id"),
        "裁判姓名": referee.get("裁判姓名", ""),
        "裁判级别": referee.get("裁判级别", ""),
        "擅长项目": referee.get("擅长项目", ""),
        "可值裁日期": referee.get("可值裁日期", ""),
        "所属区域": referee.get("所属区域", ""),
        "授权记录": authorization.get("id") if authorization else None,
        "授权级别": authorization.get("授权级别", "") if authorization else "",
        "有效范围": authorization.get("有效范围", "") if authorization else "",
        "是否可接管": not blockers,
        "拦截原因": blockers,
    }


def list_vacancies(*, include_filled: bool = False) -> list[dict[str, Any]]:
    """从比赛反向列出值裁空岗，供裁判管理生成候补核对单。"""
    items: list[dict[str, Any]] = []
    for schedule in store.rows("schedule"):
        if not is_vacancy(schedule):
            continue
        filled = vacancy_filled(schedule)
        if filled and not include_filled:
            continue
        signer = signed_takeover(int(schedule.get("id", 0)))
        items.append({
            "赛程id": schedule.get("id"),
            "关联赛事": schedule.get("关联赛事", ""),
            "轮次": schedule.get("轮次", ""),
            "比赛日期": schedule.get("比赛日期", ""),
            "比赛项目": schedule.get("比赛项目", ""),
            "所属区域": schedule.get("所属区域", ""),
            "空岗岗位": schedule.get("空岗岗位", ""),
            "对阵双方": schedule.get("对阵双方", ""),
            "比赛场地": schedule.get("比赛场地", ""),
            "裁判人员": schedule.get("裁判人员", ""),
            "值裁空岗": not filled,
            "是否已补齐": filled,
            "接管单": [
                _takeover_summary(row) for row in _takeovers()
                if int(row.get("关联赛程", 0) or 0) == int(schedule.get("id", 0))
            ],
            "接班裁判": signer.get("候选裁判", "") if signer else "",
            "未办结接管": [
                _takeover_summary(row) for row in _takeovers()
                if int(row.get("关联赛程", 0) or 0) == int(schedule.get("id", 0))
                and row.get("status") in (TAKEOVER_INVALID, TAKEOVER_CANCELLED)
            ],
        })
    return items


def vacancy_detail(schedule_id: int) -> dict[str, Any] | None:
    schedule = _find_schedule(schedule_id)
    if schedule is None or not is_vacancy(schedule):
        return None
    return {
        "赛程id": schedule.get("id"),
        "关联赛事": schedule.get("关联赛事", ""),
        "轮次": schedule.get("轮次", ""),
        "比赛日期": schedule.get("比赛日期", ""),
        "比赛项目": schedule.get("比赛项目", ""),
        "所属区域": schedule.get("所属区域", ""),
        "空岗岗位": schedule.get("空岗岗位", ""),
        "对阵双方": schedule.get("对阵双方", ""),
        "比赛场地": schedule.get("比赛场地", ""),
        "裁判人员": schedule.get("裁判人员", ""),
        "值裁空岗": not vacancy_filled(schedule),
        "是否已补齐": vacancy_filled(schedule),
        "接班裁判": (signed_takeover(schedule_id) or {}).get("候选裁判", ""),
        "接管单": [
            _takeover_summary(row) for row in _takeovers()
            if int(row.get("关联赛程", 0) or 0) == schedule_id
        ],
    }


def candidate_checklist(
    schedule_id: int,
    *,
    project: str | None = None,
    date: str | None = None,
    region: str | None = None,
    include_blocked: bool = False,
    keyword: str | None = None,
) -> dict[str, Any] | None:
    """按比赛项目资格和可值裁日期生成候补核对单。

    默认只返回可以直接接管的候补；`include_blocked=true` 时把落选裁判
    连同拦截原因一起返回，便于复查为什么没人能补位。
    """
    schedule = _find_schedule(schedule_id)
    if schedule is None or not is_vacancy(schedule):
        return None

    project_value = _text(project) or _text(schedule.get("比赛项目"))
    date_value = _text(date) or _text(schedule.get("比赛日期"))
    region_value = _text(region)

    rows: list[dict[str, Any]] = []
    for referee in store.rows("referee"):
        # include_blocked 用于复查「为什么没人能补位」，此时按空岗真实要求
        # 逐条评估并返回拦截原因，不再预先剔除。
        if not include_blocked:
            if project_value and not _project_matches(referee, project_value):
                continue
            if date_value and not _date_available(referee.get("可值裁日期"), date_value):
                continue
            if region_value and _text(referee.get("所属区域")) != region_value:
                continue
        if keyword and keyword.casefold() not in _text(referee.get("裁判姓名")).casefold():
            continue
        result = evaluate_candidate(referee, schedule)
        if result["是否可接管"] or include_blocked:
            rows.append(result)

    rows.sort(key=lambda item: (not item["是否可接管"], str(item["裁判姓名"])))
    eligible = [item for item in rows if item["是否可接管"]]
    blocked = [item for item in rows if not item["是否可接管"]]
    return {
        "核对单": f"值裁空岗候补核对单-赛程{schedule_id}",
        "赛程id": schedule_id,
        "关联赛事": schedule.get("关联赛事", ""),
        "轮次": schedule.get("轮次", ""),
        "比赛日期": date_value,
        "比赛项目": project_value,
        "所属区域": _text(schedule.get("所属区域")),
        "空岗岗位": schedule.get("空岗岗位", ""),
        "筛选条件": {
            "项目资格": project_value,
            "可值裁日期": date_value,
            "区域": region_value or _text(schedule.get("所属区域")),
        },
        "items": rows,
        "total": len(rows),
        "可接管人数": len(eligible),
        "拦截人数": len(blocked),
        "接管单": [
            _takeover_summary(row) for row in _takeovers()
            if int(row.get("关联赛程", 0) or 0) == schedule_id
        ],
        "生成时间": _now(),
    }


def _takeover_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "接管单id": row.get("id"),
        "接管单号": row.get("接管单号", ""),
        "候选裁判": row.get("候选裁判", ""),
        "选用级别": row.get("选用级别", ""),
        "有效范围": row.get("有效范围", ""),
        "status": row.get("status", ""),
        "未办结原因": row.get("未办结原因", ""),
        "发起时间": row.get("发起时间", ""),
        "签认时间": row.get("签认时间", ""),
    }


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def create_takeover(
    schedule_id: int,
    referee_id: int,
    *,
    operator: str = "赛程经理",
    remark: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """赛程经理从候补核对单选人并发起值裁接管。"""
    schedule = _find_schedule(schedule_id)
    if schedule is None:
        return None, f"赛程单 {schedule_id} 不存在或已归档"
    if not is_vacancy(schedule):
        return None, "该赛程没有登记值裁空岗，无需候补接管"
    if vacancy_filled(schedule):
        return None, VACANCY_FILLED_MESSAGE
    if schedule.get("status") in ("已结束",):
        return None, "赛程已结束，不能再发起值裁接管"

    referee = _find_referee(referee_id)
    if referee is None:
        return None, f"裁判 {referee_id} 不存在或已归档"

    result = evaluate_candidate(referee, schedule)
    if not result["是否可接管"]:
        return None, "不能发起接管：" + "；".join(result["拦截原因"])

    duplicate = _in_flight_takeover(schedule_id, _text(referee.get("裁判姓名")))
    if duplicate is not None:
        return None, f"裁判「{referee.get('裁判姓名')}」已有在办接管单 #{duplicate.get('id')}"

    authorization = _valid_authorization(
        _text(referee.get("裁判姓名")),
        _text(schedule.get("关联赛事")),
        _text(schedule.get("比赛项目")),
    )
    rows = _takeovers()
    entry: dict[str, Any] = {
        "id": _next_id(rows),
        "接管单号": f"ZJ-{int(schedule_id):04d}-{_next_id(rows):04d}",
        "status": TAKEOVER_PENDING,
        "pending": True,
        "abnormal": False,
        "关联赛程": int(schedule_id),
        "关联赛事": schedule.get("关联赛事", ""),
        "轮次": schedule.get("轮次", ""),
        "比赛日期": schedule.get("比赛日期", ""),
        "比赛项目": schedule.get("比赛项目", ""),
        "所属区域": schedule.get("所属区域", ""),
        "空岗岗位": schedule.get("空岗岗位", ""),
        "候选裁判": referee.get("裁判姓名", ""),
        "裁判id": referee.get("id"),
        # 选用时快照：后续授权撤销也不改这里，复查能看到当时的级别与范围
        "选用级别": referee.get("裁判级别", ""),
        "有效范围": authorization.get("有效范围", "") if authorization else "",
        "授权级别": authorization.get("授权级别", "") if authorization else "",
        "授权记录": authorization.get("id") if authorization else None,
        "选用时赛事": schedule.get("关联赛事", ""),
        "选用时项目": schedule.get("比赛项目", ""),
        "选用时区域": schedule.get("所属区域", ""),
        "发起人": operator,
        "发起时间": _now(),
        "签认时间": "",
        "失效时间": "",
        "失效通知": "",
        "未办结原因": "",
        "备注说明": remark or f"{_schedule_label(schedule)} {schedule.get('空岗岗位', '')}候补接管",
    }
    rows.append(entry)

    schedule["候补办理中"] = True
    schedule["候补裁判"] = referee.get("裁判姓名", "")
    schedule["备注说明"] = (
        f"{schedule.get('备注说明', '')} | 接管单#{entry['id']}已交{referee.get('裁判姓名')}，等待签认"
    ).strip(" |")
    return entry, (
        f"值裁接管单#{entry['id']}已交给{referee.get('裁判姓名')}办理，"
        f"待其签认接班；签认前赛程仍保留值裁空岗"
    )


def sign_takeover(takeover_id: int, *, signer: str | None = None) -> tuple[dict[str, Any] | None, str]:
    """裁判签认接管；只有签认后空岗才算补齐。"""
    entry = store.find(TAKEOVER_MODULE, takeover_id)
    if entry is None:
        return None, f"值裁接管单 {takeover_id} 不存在或已归档"

    if entry.get("status") == TAKEOVER_INVALID:
        reason = entry.get("未办结原因") or "接管单已失效"
        return None, f"接管单已失效，不能再签认：{reason}"
    if entry.get("status") == TAKEOVER_SIGNED:
        return None, "接管单已签认接班，无需重复办理"
    if entry.get("status") == TAKEOVER_CANCELLED:
        return None, "接管单已撤回，不能再签认"

    schedule = _find_schedule(int(entry.get("关联赛程", 0) or 0))
    if schedule is None:
        return None, "关联赛程不存在或已归档"
    if not is_vacancy(schedule):
        return None, "关联赛程没有值裁空岗"

    existing = signed_takeover(int(schedule.get("id", 0)))
    if existing is not None and int(existing.get("id", 0)) != takeover_id:
        entry["status"] = TAKEOVER_CANCELLED
        entry["pending"] = False
        entry["未办结原因"] = f"空岗已由接管单#{existing.get('id')}（{existing.get('候选裁判')}）补齐"
        return None, entry["未办结原因"]

    # 签认前复核：授权仍有效、赛事/项目/区域仍匹配
    referee = _find_referee_by_name(_text(entry.get("候选裁判")))
    if referee is None:
        entry["status"] = TAKEOVER_INVALID
        entry["pending"] = False
        entry["未办结原因"] = "候选裁判已不在裁判名册"
        return None, entry["未办结原因"]
    evaluation = evaluate_candidate(referee, schedule)
    hard_blockers = [
        reason for reason in evaluation["拦截原因"]
        if not reason.startswith("该裁判已有一张在办接管单")
    ]
    if hard_blockers:
        entry["status"] = TAKEOVER_INVALID
        entry["pending"] = False
        entry["abnormal"] = True
        entry["失效时间"] = _now()
        entry["未办结原因"] = "签认时资格复核失败：" + "；".join(hard_blockers)
        return None, entry["未办结原因"]

    entry["status"] = TAKEOVER_SIGNED
    entry["pending"] = False
    entry["abnormal"] = False
    entry["签认时间"] = _now()
    entry["签认人"] = signer or entry.get("候选裁判", "")

    post = _text(entry.get("空岗岗位")) or "裁判"
    schedule["裁判人员"] = entry.get("候选裁判", "")
    schedule["值裁空岗"] = False
    schedule["候补办理中"] = False
    schedule["备注说明"] = (
        f"{schedule.get('备注说明', '')} | 接管单#{takeover_id}已签认接班（{post}）"
    ).strip(" |")

    referee["status"] = "已排班"
    referee["状态"] = "已排班"
    referee["pending"] = False
    current = str(referee.get("已值裁场次", "0")).strip()
    if current.isdigit():
        referee["已值裁场次"] = str(int(current) + 1)

    return entry, (
        f"接管单#{takeover_id}已由{entry.get('候选裁判')}签认接班，"
        f"{post}空岗已补齐"
    )


def cancel_takeover(takeover_id: int, *, operator: str = "赛程经理", reason: str | None = None) -> tuple[dict[str, Any] | None, str]:
    entry = store.find(TAKEOVER_MODULE, takeover_id)
    if entry is None:
        return None, f"值裁接管单 {takeover_id} 不存在或已归档"
    if entry.get("status") == TAKEOVER_SIGNED:
        return None, "接管单已签认接班，不能撤回"
    if entry.get("status") != TAKEOVER_PENDING:
        return None, f"接管单当前状态为「{entry.get('status')}」，不能撤回"

    entry["status"] = TAKEOVER_CANCELLED
    entry["pending"] = False
    entry["撤回人"] = operator
    entry["撤回时间"] = _now()
    entry["未办结原因"] = reason or "赛程经理撤回接管单"
    # 未接班：赛程继续保留值裁空岗
    schedule = _find_schedule(int(entry.get("关联赛程", 0) or 0))
    if schedule is not None:
        schedule["值裁空岗"] = True
        schedule["候补办理中"] = False
    return entry, f"接管单#{takeover_id}已撤回，赛程保留值裁空岗"


def takeover_detail(takeover_id: int) -> dict[str, Any] | None:
    entry = store.find(TAKEOVER_MODULE, takeover_id)
    if entry is None:
        return None
    result = dict(entry)
    result["可完成"] = entry.get("status") == TAKEOVER_PENDING and not entry.get("未办结原因")
    result["办理结果"] = _status_text(entry)
    result["选用时快照"] = {
        "选用级别": entry.get("选用级别", ""),
        "有效范围": entry.get("有效范围", ""),
        "授权级别": entry.get("授权级别", ""),
        "选用时赛事": entry.get("选用时赛事", ""),
        "选用时项目": entry.get("选用时项目", ""),
        "选用时区域": entry.get("选用时区域", ""),
    }
    return result


def _status_text(entry: dict[str, Any]) -> str:
    status = entry.get("status")
    if status == TAKEOVER_SIGNED:
        return "已接班，空岗已补齐"
    if status == TAKEOVER_PENDING:
        return "在办：已交裁判办理，等待签认"
    if status == TAKEOVER_INVALID:
        return "未办结：" + _text(entry.get("未办结原因"))
    if status == TAKEOVER_CANCELLED:
        return "已撤回：" + _text(entry.get("未办结原因"))
    return _text(status)


def list_takeovers(
    *,
    schedule_id: int | None = None,
    referee: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    rows = _takeovers()
    if schedule_id is not None:
        rows = [row for row in rows if int(row.get("关联赛程", 0) or 0) == schedule_id]
    if referee:
        rows = [row for row in rows if referee in _text(row.get("候选裁判"))]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    return [dict(row) for row in rows]


# ── 授权 ──────────────────────────────────────────────────────────
def list_authorizations(
    *, referee: str | None = None, event: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    rows = _authorizations()
    if referee:
        rows = [row for row in rows if referee in _text(row.get("裁判姓名"))]
    if event:
        rows = [row for row in rows if event in _text(row.get("赛事"))]
    if status:
        rows = [row for row in rows if row.get("授权状态", row.get("status")) == status]
    return [dict(row) for row in rows]


def revoke_authorization(
    authorization_id: int, *, operator: str = "裁判组", reason: str | None = None,
) -> tuple[dict[str, Any] | None, str, list[dict[str, Any]]]:
    """撤销值裁授权；在办接管立即失效并留下冲突通知与未办结原因。"""
    entry = store.find(AUTH_MODULE, authorization_id)
    if entry is None:
        return None, f"值裁授权 {authorization_id} 不存在或已归档", []
    status = entry.get("授权状态", entry.get("status"))
    if status == AUTH_REVOKED:
        return None, f"值裁授权 #{authorization_id} 已撤销", []

    revoked_at = _now()
    entry["授权状态"] = AUTH_REVOKED
    entry["status"] = AUTH_REVOKED
    entry["pending"] = False
    entry["abnormal"] = True
    entry["撤销时间"] = revoked_at
    entry["撤销人"] = operator
    entry["备注说明"] = (
        f"{entry.get('备注说明', '')} | 授权已撤销：{reason or '临时值裁资格撤销'}"
    ).strip(" |")

    conflicts: list[dict[str, Any]] = []
    for takeover in _takeovers():
        if takeover.get("status") != TAKEOVER_PENDING:
            continue
        same_scope = (
            _text(takeover.get("候选裁判")) == _text(entry.get("裁判姓名"))
            and _text(takeover.get("关联赛事")) == _text(entry.get("赛事"))
            and _text(takeover.get("比赛项目")) == _text(entry.get("比赛项目"))
        )
        same_authorization = takeover.get("授权记录") == authorization_id
        if not (same_scope or same_authorization):
            continue

        takeover["status"] = TAKEOVER_INVALID
        takeover["pending"] = False
        takeover["abnormal"] = True
        takeover["失效时间"] = revoked_at
        takeover["失效通知"] = (
            f"值裁授权#{authorization_id}已于{revoked_at}撤销，"
            f"接管单#{takeover.get('id')}停止办理"
        )
        takeover["未办结原因"] = (
            "临时值裁资格被撤销，失效通知与在办接管发生冲突："
            "接管单已失效，不能签认接班；赛程继续保留值裁空岗"
        )
        schedule = _find_schedule(int(takeover.get("关联赛程", 0) or 0))
        if schedule is not None:
            schedule["值裁空岗"] = True
            schedule["候补办理中"] = False
            schedule["备注说明"] = (
                f"{schedule.get('备注说明', '')} | 接管单#{takeover.get('id')}因授权撤销未办结"
            ).strip(" |")
        conflicts.append({
            "接管单id": takeover.get("id"),
            "接管单号": takeover.get("接管单号", ""),
            "关联赛程": takeover.get("关联赛程"),
            "候选裁判": takeover.get("候选裁判", ""),
            "状态": TAKEOVER_INVALID,
            "失效通知": takeover["失效通知"],
            "未办结原因": takeover["未办结原因"],
        })

    message = f"值裁授权#{authorization_id}（{entry.get('赛事')}/{entry.get('比赛项目')}）已撤销"
    if conflicts:
        message += "；失效通知与在办接管冲突：" + "、".join(
            f"接管单#{item['接管单id']}" for item in conflicts
        ) + " 已标记失效"
    return entry, message, conflicts


# ── 赛程确认协作 ──────────────────────────────────────────────────
def check_vacancy_for_confirmation(
    schedule: dict[str, Any],
) -> tuple[bool, str]:
    """确认赛程前用实际接管结果核对空岗是否已经补齐。"""
    if not is_vacancy(schedule):
        return True, ""
    if signed_takeover(int(schedule.get("id", 0))) is None:
        position = _text(schedule.get("空岗岗位")) or "值裁"
        pending = [
            row for row in _takeovers()
            if int(row.get("关联赛程", 0) or 0) == int(schedule.get("id", 0))
            and row.get("status") == TAKEOVER_PENDING
        ]
        extra = ""
        if pending:
            extra = (
                f"；接管单#{pending[0].get('id')}已交{pending[0].get('候选裁判')}办理，"
                "但尚未签认接班，候补报名不等于接班"
            )
        return False, (
            f"值裁空岗（{position}）尚未补齐，不能确认赛程{extra}。"
            "请等待接管签认或重新核对候补"
        )
    takeover = signed_takeover(int(schedule.get("id", 0)))
    schedule["裁判人员"] = takeover.get("候选裁判", "")
    schedule["值裁空岗"] = False
    return True, ""
