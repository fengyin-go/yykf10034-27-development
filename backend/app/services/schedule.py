"""赛程编排领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。
跨模块联动：确认赛程后自动更新排名统计的参赛场次。
值裁空岗：确认赛程前用实际接管结果核对空岗是否已经补齐。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class ScheduleService(BaseModuleService):
    MODULE = "schedule"
    ENTITY = "赛程单"
    OPERATION_TERM = "确认赛程"
    LIST_FIELDS = ["关联赛事", "轮次", "比赛日期", "比赛场地", "对阵双方", "裁判人员", "赛程状态", "备注说明"]
    REQUIRED_FIELDS = ["关联赛事", "轮次", "比赛日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已结束"]
    ACTION_RULES = {"确认赛程": "已确认", "调整时间": "待确认", "标记结束": "已结束"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        from app.services.referee_dispatch import check_vacancy_for_confirmation

        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        # 值裁空岗未按实际接管结果补齐时，候补报名本身不能通过确认。
        if action == "确认赛程":
            ready, reason = check_vacancy_for_confirmation(entry)
            if not ready:
                return None, reason

        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 跨模块联动：确认赛程 → 更新排名统计参赛场次
        if action == "确认赛程":
            from app.services.cross_module import on_schedule_confirmed
            cross_logs = on_schedule_confirmed(entry)
            if cross_logs:
                message += " | " + "；".join(cross_logs)
        return entry, message
