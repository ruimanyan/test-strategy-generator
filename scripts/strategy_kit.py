#!/usr/bin/env python3
"""Generate an embedded-product test strategy from structured project context."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


USAGE = """嵌入式测试策略工具

用法:
  python strategy_kit.py init [--output strategy-context.json]
  python strategy_kit.py generate --input strategy-context.json [--output test-strategy.md]
"""


EMPTY_CONTEXT: dict[str, Any] = {
    "sources": [],
    "source_conflicts": [],
    "project": {
        "name": "",
        "version": "",
        "lifecycle_stage": "",
        "intended_use": "",
        "change_summary": "",
        "release_decision": "",
        "scope_in": [],
        "scope_out": [],
        "owners": [],
    },
    "embedded_system": {
        "hardware_variants": [],
        "mcu_or_soc": [],
        "software_platform": [],
        "interfaces": [],
        "real_time_constraints": [],
        "resource_budgets": [],
        "power_and_recovery": [],
        "upgrade_mechanism": "",
        "security_boundaries": [],
        "environmental_profile": [],
        "standards_and_regulations": [],
    },
    "functional_impacts": [],
    "cross_impacts": [],
    "quality_attributes": [],
    "baseline_validation": {
        "objective": "",
        "configs": [],
        "required_flows": [],
        "regression_scope": [],
        "evidence": [],
    },
    "risk_scale_basis": "",
    "quality_goals": [],
    "risks": [],
    "test_focus": [],
    "environments": [],
    "constraints": {
        "hardware_availability": "",
        "lab_capacity": "",
        "tooling": [],
        "schedule": "",
        "dependencies": [],
    },
    "quality_gates": [],
    "assumptions": [],
    "open_questions": [],
    "risk_thresholds": {
        "P0": 80,
        "P1": 40,
        "P2": 16,
    },
}


def as_array(value: Any) -> list[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    return [value]


def value_or(value: Any, fallback: str = "待确认") -> str:
    if value is None or value == "":
        return fallback
    if isinstance(value, list):
        return "、".join(str(item) for item in value) if value else fallback
    return str(value)


def md(value: Any, fallback: str = "待确认") -> str:
    return value_or(value, fallback).replace("|", r"\|").replace("\r\n", "<br>").replace(
        "\n", "<br>"
    )


def bullets(values: Any, fallback: str = "待确认") -> str:
    items = [
        str(item).strip()
        for item in as_array(values)
        if item is not None and str(item).strip()
    ]
    if not items:
        return f"- {fallback}"
    return "\n".join(f"- {item}" for item in items)


def bounded_number(value: Any, fallback: int = 3) -> int:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(parsed):
        return fallback
    rounded = math.floor(parsed + 0.5)
    return min(5, max(1, rounded))


def is_number(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def thresholds_from(context: dict[str, Any]) -> dict[str, int]:
    provided = context.get("risk_thresholds") or {}
    return {
        "P0": int(provided.get("P0", 80)),
        "P1": int(provided.get("P1", 40)),
        "P2": int(provided.get("P2", 16)),
    }


def priority_for(score: int, thresholds: dict[str, int]) -> str:
    if score >= thresholds["P0"]:
        return "P0"
    if score >= thresholds["P1"]:
        return "P1"
    if score >= thresholds["P2"]:
        return "P2"
    return "P3"


def first_present(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value is not None:
            return value
    return None


def normalize_risks(context: dict[str, Any]) -> list[dict[str, Any]]:
    thresholds = thresholds_from(context)
    normalized: list[dict[str, Any]] = []
    for index, risk in enumerate(as_array(context.get("risks"))):
        if not isinstance(risk, dict):
            risk = {"description": str(risk)}
        tier_value = first_present(risk, "affected_user_tier", "user_scale_tier")
        probability_value = first_present(
            risk, "trigger_probability", "likelihood"
        )
        has_tier = tier_value is not None
        has_impact = is_number(risk.get("impact"))
        has_probability = probability_value is not None

        affected_user_tier = bounded_number(tier_value)
        impact = bounded_number(risk.get("impact"))
        trigger_probability = bounded_number(probability_value)
        detectability_gap = bounded_number(risk.get("detectability_gap"))
        score_known = has_tier and has_impact and has_probability
        score = (
            affected_user_tier * impact * trigger_probability
            if score_known
            else None
        )

        item = dict(risk)
        item.update(
            {
                "id": value_or(risk.get("id"), f"R{index + 1}"),
                "affected_scope": first_present(
                    risk,
                    "affected_scope",
                    "affected_users",
                    "user_scope",
                    "affected_devices",
                ),
                "affected_user_tier": affected_user_tier,
                "affected_user_tier_assumed": not has_tier,
                "impact": impact,
                "impact_assumed": not has_impact,
                "trigger_probability": trigger_probability,
                "trigger_probability_assumed": not has_probability,
                "detectability_gap": detectability_gap,
                "score": score,
                "priority": priority_for(score, thresholds)
                if score_known
                else "待确认",
            }
        )
        normalized.append(item)

    normalized.sort(
        key=lambda item: (
            item["score"] if item["score"] is not None else -1,
            item["affected_user_tier"],
            item["impact"],
            item["trigger_probability"],
        ),
        reverse=True,
    )
    return normalized


def suggestions_for_risk(risk: dict[str, Any]) -> list[dict[str, str]]:
    text = " ".join(
        str(value)
        for value in [
            risk.get("description"),
            risk.get("trigger"),
            risk.get("impact_detail"),
            *as_array(risk.get("areas")),
        ]
        if value
    ).lower()

    rules = [
        (
            r"实时|时序|抖动|截止期|调度|中断延迟|中断负载|中断响应|isr|wcet|jitter|deadline|timing",
            "最坏任务集、周期压力、跟踪与抖动统计",
            "最大响应时间、WCET、抖动和资源余量",
            "HIL/真实硬件",
        ),
        (
            r"内存|栈|堆|存储|flash|ram|rom|带宽|cpu|资源|泄漏|碎片",
            "资源基线与饱和压力、静态分析、长时间趋势观测",
            "最坏负载下的峰值/余量和无持续漂移",
            "HIL/真实硬件",
        ),
        (
            r"电源|掉电|欠压|瞬断|复位|看门狗|启动|恢复|降级|brownout|watchdog|recovery",
            "功率循环、故障注入、启动/复位序列与恢复验证",
            "安全状态、数据一致性、恢复时间和告警",
            "HIL/真实硬件",
        ),
        (
            r"can|lin|uart|spi|i2c|i²c|以太网|ethernet|usb|无线|蓝牙|wifi|wi-fi|协议|总线|接口",
            "协议一致性、错帧/超时/重传/拥塞与互操作测试",
            "协议追踪、错误码、恢复行为和版本矩阵结果",
            "HIL/台架",
        ),
        (
            r"ota|升级|更新|回滚|迁移|固件包|版本降级|rollback|update",
            "升级链路、断电中断、签名完整性、兼容矩阵与回滚测试",
            "升级成功/失败后的可启动状态、版本和回滚结果",
            "HIL/真实硬件",
        ),
        (
            r"安全|威胁|攻击|密钥|调试口|启动链|鉴权|授权|security|secure boot|debug port",
            "威胁建模、滥用用例、启动链、调试口和密钥生命周期验证",
            "攻击面、防护有效性、日志和恢复结果",
            "真实硬件/安全台架",
        ),
        (
            r"硬件|板卡|芯片|外设|批次|校准|装配|器件|hardware|board|variant",
            "最坏配置成对矩阵、金样对比和批次/校准差异分析",
            "各变体结果、退化幅度和不可解释差异清单",
            "真实硬件矩阵",
        ),
        (
            r"环境|温度|湿度|振动|冲击|粉尘|防水|emc|altitude|thermal",
            "场景剖面、内部预试、边界环境复现和认可实验室验证",
            "标准/客户规范、实测曲线和实验室报告",
            "环境台架/认可实验室",
        ),
        (
            r"安全功能|危害|故障安全|iso 26262|iec 61508|iec 62304|do-178",
            "危害分析追踪、安全机制验证、故障注入和独立评审",
            "安全目标追踪、故障响应和独立性证据",
            "HIL/评审证据链",
        ),
        (
            r"数据|持久化|完整性|eeprom|非易失|校验|损坏|数据迁移",
            "位翻转、写入中断、磨损和双版本一致性验证",
            "数据校验、可恢复性和修复后一致性",
            "HIL/真实硬件",
        ),
        (
            r"长稳|可靠|故障|容错|寿命|老化|soak|reliability",
            "长稳、重复循环、随机故障注入和趋势监控",
            "长期资源、错误率、重启和性能衰减趋势",
            "HIL/环境台架",
        ),
    ]

    matches = [
        {"technique": technique, "evidence": evidence, "environment": environment}
        for pattern, technique, evidence, environment in rules
        if re.search(pattern, text, re.IGNORECASE)
    ]
    if not matches:
        matches.append(
            {
                "technique": "需求边界、状态转换、异常流和关键业务链路验证",
                "evidence": "可观察的预期结果、异常处理和失败诊断信息",
                "environment": "主机/SIL，关键链路在 HIL/真实硬件确认",
            }
        )
    return matches[:3]


def risk_method(risk: dict[str, Any]) -> str:
    if value_or(risk.get("test_method"), "") != "":
        return str(risk["test_method"])
    return "<br>".join(item["technique"] for item in suggestions_for_risk(risk))


def risk_environment(risk: dict[str, Any]) -> str:
    if value_or(risk.get("environment"), "") != "":
        return str(risk["environment"])
    values = dict.fromkeys(
        item["environment"] for item in suggestions_for_risk(risk)
    )
    return "<br>".join(values)


def risk_evidence(risk: dict[str, Any]) -> str:
    if value_or(risk.get("evidence"), "") != "":
        return str(risk["evidence"])
    values = dict.fromkeys(item["evidence"] for item in suggestions_for_risk(risk))
    return "<br>".join(values)


def risk_gate(risk: dict[str, Any]) -> str:
    if value_or(risk.get("gate"), "") != "":
        return str(risk["gate"])
    if risk.get("priority") in {"P0", "P1"}:
        return "发布前关闭并归档有效证据"
    return "阶段评审确认"


def context_gaps(
    context: dict[str, Any], risks: list[dict[str, Any]]
) -> list[str]:
    project = context.get("project") or {}
    system = context.get("embedded_system") or {}
    constraints = context.get("constraints") or {}
    gaps: list[str] = []

    sources = as_array(context.get("sources"))
    if not sources:
        gaps.append("建立 PRD、Jira、Teambition、飞书文档或其他输入物的来源清单。")
    elif any(
        not isinstance(source, dict)
        or not source.get("source_id")
        or (not source.get("version") and not source.get("updated_at"))
        or not source.get("captured_at")
        for source in sources
    ):
        gaps.append(
            "补齐来源 ID、版本和更新时间/采集时间，避免使用无法复现的项目快照。"
        )

    open_conflicts = [
        conflict
        for conflict in as_array(context.get("source_conflicts"))
        if not re.search(
            r"resolved|closed|已解决|已关闭",
            str(conflict.get("status", "") if isinstance(conflict, dict) else ""),
            re.IGNORECASE,
        )
    ]
    if open_conflicts:
        gaps.append(f"解决或明确处置 {len(open_conflicts)} 项来源冲突。")

    if not project.get("release_decision"):
        gaps.append("确认本策略要支持的发布/阶段决定及批准人。")
    if not as_array(context.get("functional_impacts")):
        gaps.append("从输入物识别功能影响点，并逐项给出验证决定和理由。")
    if not as_array(context.get("cross_impacts")):
        gaps.append("分析功能、软硬件、接口、状态和资源之间的交叉影响。")
    if not as_array(context.get("quality_attributes")):
        gaps.append("识别适用的质量属性并定义目标、测量方式和验证决定。")
    baseline = context.get("baseline_validation") or {}
    if not as_array(baseline.get("required_flows")):
        gaps.append("定义重点验证之后的整机基本功能关键流、代表配置和判定依据。")
    if not as_array(project.get("scope_in")):
        gaps.append("确认本次纳入验证的产品、软件和硬件范围。")
    if not as_array(project.get("scope_out")):
        gaps.append("明确排除范围及其风险接受人，避免覆盖面被误解。")
    if not as_array(system.get("hardware_variants")):
        gaps.append("确认目标板卡、芯片修订、外设批次和最坏配置。")
    if not as_array(system.get("interfaces")):
        gaps.append("列出关键外部/内部接口和版本互操作范围。")
    if not as_array(system.get("real_time_constraints")):
        gaps.append("确认关键任务截止期、抖动、中断与最坏负载。")
    if not as_array(system.get("resource_budgets")):
        gaps.append("确认 CPU、内存、存储、带宽、功耗和热预算。")
    if not as_array(system.get("standards_and_regulations")):
        gaps.append("确认适用标准、法规与认证路径，或由责任人明确记录不适用。")
    if not risks:
        gaps.append("建立风险登记；当前没有可用于分配验证深度的风险项。")
    if not context.get("risk_scale_basis"):
        gaps.append(
            "明确受影响范围的计数口径，例如设备台数、终端用户数或现场站点数。"
        )
    if any(risk["affected_user_tier_assumed"] for risk in risks):
        gaps.append("补齐风险的受影响用户/设备规模级别 U(1-5)，并明确计数口径。")
    if any(risk["impact_assumed"] for risk in risks):
        gaps.append("补齐风险的影响程度 I(1-5)。")
    if any(risk["trigger_probability_assumed"] for risk in risks):
        gaps.append("补齐风险的触发概率 P(1-5)。")
    if any(not risk.get("affected_scope") for risk in risks):
        gaps.append("为风险补充受影响用户、设备或站点的具体范围。")
    if not constraints.get("hardware_availability"):
        gaps.append("确认样机数量、代表性、可用日期和台架占用。")
    if not constraints.get("lab_capacity"):
        gaps.append("确认 HIL、环境、EMC 或认证实验室资源。")

    has_high_priority = any(risk["priority"] in {"P0", "P1"} for risk in risks)
    has_physical_environment = False
    for environment in as_array(context.get("environments")):
        if isinstance(environment, dict):
            text = f"{environment.get('name', '')} {environment.get('fidelity', '')}"
        else:
            text = str(environment)
        if re.search(r"hil|hardware|真实硬件|台架", text, re.IGNORECASE):
            has_physical_environment = True
            break
    if has_high_priority and not has_physical_environment:
        gaps.append("为 P0/P1 风险补充可执行的 HIL 或真实硬件环境。")
    return gaps


def render_functional_impacts(context: dict[str, Any]) -> str:
    impacts = as_array(context.get("functional_impacts"))
    if not impacts:
        return (
            "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | "
            "待确认 | 输入不足，不能判断影响范围 |"
        )
    rows = []
    for item in impacts:
        item = item if isinstance(item, dict) else {"change": str(item)}
        rows.append(
            f"| {md(item.get('id'))} | {md(item.get('change'))} | "
            f"{md(item.get('function'))} | {md(item.get('change_type'))} | "
            f"{md(item.get('impact'))} | {md(item.get('source_refs'))} | "
            f"{md(item.get('decision'))} | {md(item.get('rationale'))} |"
        )
    return "\n".join(rows)


def render_cross_impacts(context: dict[str, Any]) -> str:
    impacts = as_array(context.get("cross_impacts"))
    if not impacts:
        return "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |"
    rows = []
    for item in impacts:
        item = item if isinstance(item, dict) else {"interaction": str(item)}
        rows.append(
            f"| {md(item.get('id'))} | {md(item.get('interaction'))} | "
            f"{md(item.get('failure_mode'))} | {md(item.get('affected'))} | "
            f"{md(item.get('source_refs'))} | {md(item.get('decision'))} | "
            f"{md(item.get('environment'))} / {md(item.get('oracle'))} |"
        )
    return "\n".join(rows)


def render_quality_attributes(context: dict[str, Any]) -> str:
    attributes = as_array(context.get("quality_attributes"))
    if not attributes:
        return "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |"
    rows = []
    for item in attributes:
        item = item if isinstance(item, dict) else {"attribute": str(item)}
        rows.append(
            f"| {md(item.get('attribute'))} | {md(item.get('target'))} | "
            f"{md(item.get('impact'))} | {md(item.get('measurement'))} | "
            f"{md(item.get('worst_case'))} | {md(item.get('decision'))} | "
            f"{md(item.get('owner'))} / {md(item.get('source_refs'))} |"
        )
    return "\n".join(rows)


def render_validation_decisions(context: dict[str, Any]) -> str:
    decisions: list[dict[str, Any]] = []
    for item in as_array(context.get("functional_impacts")):
        if isinstance(item, dict):
            decisions.append(
                {
                    "id": item.get("id"),
                    "type": "功能",
                    "decision": item.get("decision"),
                    "depth": first_present(item, "priority", "depth"),
                    "rationale": item.get("rationale"),
                    "evidence": first_present(
                        item, "required_evidence", "evidence"
                    ),
                }
            )
    for item in as_array(context.get("cross_impacts")):
        if isinstance(item, dict):
            decisions.append(
                {
                    "id": item.get("id"),
                    "type": "交叉",
                    "decision": item.get("decision"),
                    "depth": first_present(item, "priority", "depth"),
                    "rationale": item.get("rationale"),
                    "evidence": first_present(
                        item, "required_evidence", "evidence", "oracle"
                    ),
                }
            )
    for item in as_array(context.get("quality_attributes")):
        if isinstance(item, dict):
            decisions.append(
                {
                    "id": item.get("id"),
                    "type": "质量",
                    "decision": item.get("decision"),
                    "depth": first_present(item, "priority", "depth"),
                    "rationale": item.get("rationale"),
                    "evidence": first_present(
                        item, "required_evidence", "evidence", "measurement"
                    ),
                }
            )
    if not decisions:
        return (
            "| 待建立 | 待确认 | 待确认 | 待确认 | 必须先完成影响分析 | "
            "待确认 |"
        )
    return "\n".join(
        f"| {md(item['id'])} | {md(item['type'])} | {md(item['decision'])} | "
        f"{md(item['depth'])} | {md(item['rationale'])} | {md(item['evidence'])} |"
        for item in decisions
    )


def render_baseline_validation(context: dict[str, Any]) -> str:
    baseline = context.get("baseline_validation") or {}
    default_flows = [
        "上电、自检、版本识别和启动",
        "核心业务闭环",
        "关键接口、外设、诊断和告警",
        "停止、重启、异常恢复和安全状态",
        "未变更关键功能的发布冒烟",
    ]
    flows = as_array(baseline.get("required_flows")) or default_flows
    rows = []
    for index, flow in enumerate(flows):
        item = flow if isinstance(flow, dict) else {"flow": str(flow)}
        rows.append(
            f"| {md(item.get('flow'), default_flows[index] if index < len(default_flows) else '待确认')} | "
            f"{md(first_present(item, 'configs') or baseline.get('configs'))} | "
            f"{md(item.get('preconditions'))} | {md(item.get('oracle'))} | "
            f"{md(first_present(item, 'evidence') or baseline.get('evidence'))} | "
            f"{md(item.get('owner'))} |"
        )
    return (
        f"- 验证目标：{value_or(baseline.get('objective'))}\n"
        f"- 代表性配置：{value_or(baseline.get('configs'))}\n"
        f"- 回归范围：{value_or(baseline.get('regression_scope'))}\n"
        f"- 证据要求：{value_or(baseline.get('evidence'))}\n\n"
        "| 关键流 | 代表配置 | 前置条件 | 判定依据 | 证据 | 负责人 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        + "\n".join(rows)
    )


def render_sources(context: dict[str, Any]) -> str:
    sources = as_array(context.get("sources"))
    source_rows = []
    for source in sources:
        source = source if isinstance(source, dict) else {"source_id": str(source)}
        time = "；".join(
            value
            for value in [
                f"版本：{source.get('version')}" if source.get("version") else "",
                f"更新：{source.get('updated_at')}"
                if source.get("updated_at")
                else "",
                f"采集：{source.get('captured_at')}"
                if source.get("captured_at")
                else "",
            ]
            if value
        )
        locator = " / ".join(
            str(value)
            for value in [source.get("title"), source.get("locator")]
            if value
        )
        source_rows.append(
            f"| {md(source.get('source_id'))} | {md(source.get('type'))} | "
            f"{md(locator)} | {md(time)} | {md(source.get('authority'))} | "
            f"{md(source.get('status'))} |"
        )
    if not source_rows:
        source_rows = [
            "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |"
        ]

    conflicts = as_array(context.get("source_conflicts"))
    conflict_rows = []
    for conflict in conflicts:
        conflict = (
            conflict if isinstance(conflict, dict) else {"topic": str(conflict)}
        )
        conflict_rows.append(
            f"| {md(conflict.get('topic'))} | {md(conflict.get('source_ids'))} | "
            f"{md(conflict.get('detail'))} | {md(conflict.get('impact'))} | "
            f"{md(conflict.get('status'))} | {md(conflict.get('owner'))} / "
            f"{md(conflict.get('decision_point'))} |"
        )
    if not conflict_rows:
        conflict_rows = [
            "| 未记录 | - | 未记录来源冲突；仍需复核时效和权限 | - | 待确认 | 待确认 |"
        ]

    return (
        "## 输入物与事实来源\n\n"
        "| 来源 ID | 类型 | 标题/定位 | 版本与时间 | 权威领域 | 采集状态 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        + "\n".join(source_rows)
        + "\n\n### 来源冲突与时效问题\n\n"
        "| 主题 | 来源 | 冲突或时效问题 | 影响 | 处理状态 | 裁决人/决策点 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        + "\n".join(conflict_rows)
        + "\n"
    )


def render_risks(risks: list[dict[str, Any]], thresholds: dict[str, int]) -> str:
    if not risks:
        return (
            "| 待建立 | 待确认 | 尚未录入风险 | 待确认 | - | - | - | - | - | 待确认 |"
        )
    rows = [
        f"| {md(risk.get('id'))} | {md(risk.get('analysis_refs'))} | "
        f"{md(risk.get('description'))} | {md(risk.get('affected_scope'))} | "
        f"{risk['affected_user_tier']} | {risk['impact']} | "
        f"{risk['trigger_probability']} | {md(risk.get('score'))} | "
        f"{risk['priority']} | {md(risk.get('owner'))} |"
        for risk in risks
    ]
    return (
        "\n".join(rows)
        + "\n\n"
        f"排序依据：受影响用户/设备规模 U × 影响程度 I × 触发概率 P。"
        f"阈值：P0 ≥ {thresholds['P0']}；P1 ≥ {thresholds['P1']}；"
        f"P2 ≥ {thresholds['P2']}；其余为 P3。可检测性不进入优先级分数。"
    )


def render_coverage(risks: list[dict[str, Any]]) -> str:
    if not risks:
        return "| 待建立 | - | - | - | - | - | - | - | - |"
    rows = []
    for risk in risks:
        rows.append(
            f"| {md(risk.get('id'))} {risk['priority']} | "
            f"{md(risk.get('source_refs'))} | {md(risk.get('requirement_refs'))} | "
            f"{md(first_present(risk, 'test_focus', 'trigger'))} | "
            f"{md(risk_method(risk))} | {md(risk_environment(risk))} | "
            f"{md(risk_evidence(risk))} | "
            f"{md(risk.get('evidence_deliverable') or '日志、仪器记录和分析报告')} | "
            f"{md(risk_gate(risk))} |"
        )
    return "\n".join(rows)


def render_environments(context: dict[str, Any]) -> str:
    environments = as_array(context.get("environments"))
    if not environments:
        return "| 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |"
    rows = []
    for environment in environments:
        if isinstance(environment, dict):
            rows.append(
                f"| {md(environment.get('name'))} | {md(environment.get('purpose'))} | "
                f"{md(environment.get('fidelity'))} | "
                f"{md(environment.get('equipment'))} | "
                f"{md(environment.get('coverage'))} |"
            )
        else:
            rows.append(f"| {md(environment)} | 待确认 | 待确认 | 待确认 | 待确认 |")
    return "\n".join(rows)


def render_test_focus(context: dict[str, Any]) -> str:
    focus = as_array(context.get("test_focus"))
    if not focus:
        return ""
    rows = []
    for item in focus:
        if isinstance(item, dict):
            rows.append(
                f"| {md(item.get('focus'))} | {md(item.get('method'))} | "
                f"{md(item.get('environment'))} | {md(item.get('oracle'))} |"
            )
        else:
            rows.append(f"| {md(item)} | 待确认 | 待确认 | 待确认 |")
    return (
        "### 10.1 补充专项重点\n\n"
        "| 重点 | 方法 | 环境/设备 | 判定依据 |\n"
        "| --- | --- | --- | --- |\n"
        + "\n".join(rows)
        + "\n\n"
    )


def render_gates(context: dict[str, Any]) -> str:
    project_gate_rows = []
    for index, gate in enumerate(as_array(context.get("quality_gates"))):
        gate = gate if isinstance(gate, dict) else {"criterion": str(gate)}
        project_gate_rows.append(
            f"| {md(gate.get('name'), f'G{index + 1}')} | "
            f"{md(gate.get('criterion'))} | {md(gate.get('evidence'))} | "
            f"{md(gate.get('owner'))} | "
            f"{md(gate.get('failure_action') or '阻断发布，完成整改或按授权流程接受风险')} |"
        )
    baseline_gate_rows = [
        "| BASE-1 | P0/P1 风险均有有效关闭证据 | 风险追踪、测试记录与评审结论 | 发布负责人 | 阻断发布或按授权流程处置 |",
        "| BASE-2 | 无阻断缺陷，其他已知问题有责任人和处置计划 | 缺陷清单与风险接受记录 | 质量负责人 | 阻断发布 |",
        "| BASE-3 | 最坏目标硬件满足关键时序和资源预算 | HIL 实测、仪器记录和基线报告 | 技术负责人 | 阻断发布或调整适用范围 |",
        "| BASE-4 | 启动、异常恢复和安全状态符合要求 | 故障注入、复位/掉电和恢复记录 | 系统负责人 | 阻断发布 |",
        "| BASE-5 | 适用升级、环境、安全或法规证据齐全 | 升级/回滚、实验室或评审报告 | 对应责任负责人 | 阻断受影响发布场景 |",
        "| BASE-6 | 测试配置与证据可追溯、可复现 | 基线清单、原始数据和环境记录 | 测试负责人 | 补齐证据后重新评审 |",
    ]
    return "\n".join(project_gate_rows + baseline_gate_rows)


def render_assumptions(
    context: dict[str, Any], generated_gaps: list[str]
) -> str:
    rows: list[str] = []
    for label, key in [("假设", "assumptions"), ("开放问题", "open_questions")]:
        for entry in as_array(context.get(key)):
            item = entry if isinstance(entry, dict) else {"content": str(entry)}
            rows.append(
                f"| {label} | {md(item.get('content'))} | {md(item.get('impact'))} | "
                f"{md(item.get('owner'))} | {md(item.get('decision_point'))} |"
            )
    for gap in generated_gaps:
        rows.append(
            f"| 自动识别缺口 | {md(gap)} | 可能影响验证深度或放行结论 | "
            "待确认 | 发布评审前 |"
        )
    if not rows:
        return (
            "| 说明 | 当前未识别结构性缺口，仍需策略负责人复核工程假设。 | - | "
            "待确认 | 评审时 |"
        )
    return "\n".join(rows)


def render_next_actions(risks: list[dict[str, Any]]) -> str:
    actions = []
    for risk in risks[:6]:
        requirements = as_array(risk.get("requirement_refs"))
        actions.append(
            {
                "priority": risk["priority"],
                "action": f"为 {risk['id']} 确认判定依据、环境、负责人和关闭证据",
                "deliverable": risk.get("evidence_deliverable")
                or "测试设计、执行记录和评审结论",
                "owner": risk.get("owner") or "待确认",
                "dependency": "、".join(str(item) for item in requirements)
                if requirements
                else "需求/接口基线与目标硬件",
            }
        )
    if not actions:
        actions.append(
            {
                "priority": "P0",
                "action": "组织风险工作坊并建立可执行的风险登记",
                "deliverable": "风险清单、优先级和责任人",
                "owner": "待确认",
                "dependency": "产品范围、使用场景、硬件基线",
            }
        )
    return "\n".join(
        f"| {action['priority']} | {md(action['action'])} | "
        f"{md(action['deliverable'])} | {md(action['owner'])} | "
        f"{md(action['dependency'])} |"
        for action in actions
    )


def render_strategy(context: dict[str, Any]) -> str:
    project = context.get("project") or {}
    system = context.get("embedded_system") or {}
    constraints = context.get("constraints") or {}
    thresholds = thresholds_from(context)
    risks = normalize_risks(context)
    gaps = context_gaps(context, risks)
    p0 = [risk for risk in risks if risk["priority"] == "P0"]
    p1 = [risk for risk in risks if risk["priority"] == "P1"]
    ranked_risks = [risk for risk in risks if risk["score"] is not None]
    top_risk = ranked_risks[0] if ranked_risks else None
    source_count = len(as_array(context.get("sources")))
    functional_count = len(as_array(context.get("functional_impacts")))
    cross_count = len(as_array(context.get("cross_impacts")))
    quality_count = len(as_array(context.get("quality_attributes")))

    if top_risk:
        summary = (
            f"本次分析使用 {source_count} 项已记录输入来源，识别功能影响点 "
            f"{functional_count} 项、交叉影响点 {cross_count} 项、质量属性 "
            f"{quality_count} 项。风险按受影响用户/设备规模 U"
            f"{top_risk['affected_user_tier']}、影响程度 I{top_risk['impact']}、"
            f"触发概率 P{top_risk['trigger_probability']} 排序，共 {len(risks)} 项，"
            f"其中 P0 {len(p0)} 项、P1 {len(p1)} 项。当前最高优先级为 "
            f"{top_risk['id']}（{top_risk['priority']}，{top_risk['score']} 分）："
            f"{top_risk.get('description') or '描述待补充'}。"
            "重点影响验证后，必须完成整机基本功能验证。"
        )
    else:
        issue = (
            "风险缺少 U、I 或 P，无法完成优先级排序"
            if risks
            else "尚未录入风险，验证优先级和整机放行结论不能成立"
        )
        summary = (
            f"本次分析使用 {source_count} 项已记录输入来源，识别功能影响点 "
            f"{functional_count} 项、交叉影响点 {cross_count} 项、质量属性 "
            f"{quality_count} 项。当前{issue}。"
        )

    return f"""# {value_or(project.get("name"), "嵌入式产品")} 测试策略

| 字段 | 内容 |
| --- | --- |
| 策略状态 | 草案，待工程复核 |
| 目标发布 | {md(project.get("version"))} |
| 生命周期阶段 | {md(project.get("lifecycle_stage"))} |
| 发布决策 | {md(project.get("release_decision"))} |
| 策略负责人 | {md(project.get("owners"))} |
| 生成方式 | 输入物影响分析驱动策略草稿 |

{render_sources(context)}

## 1. 结论摘要

{summary}

策略以输入物分析为主线：先识别功能影响点，再分析跨功能/软硬件/接口/状态的交叉影响，随后评估实时、可靠、安全、环境和资源等质量属性以及是否需要验证。重点影响验证之后，统一执行整机基本功能验证。测试层级仅用于取得匹配证据；环境、认证和安全结论必须由相应实验室、授权人员或责任部门确认。

## 2. 产品背景与边界

| 项目 | 说明 |
| --- | --- |
| 预期用途 | {md(project.get("intended_use"))} |
| 本次变更 | {md(project.get("change_summary"))} |
| 硬件基线 | {md(system.get("hardware_variants"))} |
| MCU/SoC | {md(system.get("mcu_or_soc"))} |
| 软件平台 | {md(system.get("software_platform"))} |
| 关键接口 | {md(system.get("interfaces"))} |
| 环境剖面 | {md(system.get("environmental_profile"))} |
| 标准与法规 | {md(system.get("standards_and_regulations"))} |

**纳入范围**

{bullets(project.get("scope_in"))}

**排除范围**

{bullets(project.get("scope_out"))}

## 3. 功能影响点分析

本表只分析输入物中的需求、缺陷、软硬件和配置变更直接影响，并明确是否需要验证。

| ID | 输入/变更 | 受影响功能 | 变更类型 | 直接后果 | 来源 | 验证决定 | 理由/前置条件 |
| --- | --- | --- | --- | --- | --- | --- | --- |
{render_functional_impacts(context)}

## 4. 交叉影响点分析

本表关注单个功能变化传播到其他功能、接口、硬件、资源或状态后产生的组合风险。

| ID | 交互关系 | 可能失效 | 影响对象 | 来源 | 验证决定 | 环境/判定依据 |
| --- | --- | --- | --- | --- | --- | --- |
{render_cross_impacts(context)}

## 5. 质量属性分析

本表把实时、可靠、安全、兼容、功耗、环境和可维护性等属性转换为可测量条件，并明确验证决定。

| 属性 | 要求/目标 | 影响点 | 测量方式 | 最坏工况/配置 | 验证决定 | 负责人/来源 |
| --- | --- | --- | --- | --- | --- | --- |
{render_quality_attributes(context)}

## 6. 验证决策矩阵

| 分析点 | 类型 | 验证决定 | 优先级/深度 | 不验证或继承证据的理由 | 所需证据/触发条件 |
| --- | --- | --- | --- | --- | --- |
{render_validation_decisions(context)}

## 7. 风险模型

策略优先级：受影响用户/设备规模 U(1-5) × 影响程度 I(1-5) × 触发概率 P(1-5)。本次受影响对象计数口径：{md(context.get("risk_scale_basis"))}。

| ID | 关联分析点 | 风险 | 影响用户/设备 | 规模 U | 影响 I | 概率 P | 分数 | 优先级 | 负责人 |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |
{render_risks(risks, thresholds)}

## 8. 整机基本功能验证

{render_baseline_validation(context)}

重点影响验证完成后，需在代表性整机配置上确认启动、核心闭环、关键接口、恢复和未变更关键功能仍然可用。“能开机”不等于整机基本功能通过。

## 9. 测试策略与证据层级

| 层级 | 主要任务 | 采用条件 | 当前证据边界 |
| --- | --- | --- | --- |
| 静态/单元 | 编码规则、边界、状态、协议解析和模块行为 | 可隔离的逻辑与接口契约 | 不能证明物理时序、功耗或器件差异 |
| SIL/模拟 | 控制逻辑、故障场景、协议自动化和回归 | 可在可控模型或仿真中重现 | 不能替代芯片、驱动和外设的真实行为 |
| HIL/真实硬件 | 实时、外设、通信、电源、恢复和硬件矩阵 | P0/P1 事项及物理相关风险 | 仍需环境、认证和现场证据补足 |
| 系统/台架 | 多设备链路、互操作、关键端到端流程 | 跨模块、网关、App、云或第三方设备 | 不能代表全部现场条件 |
| 现场/产线 | 部署、可维护性、量产一致性和遥测 | 试点、量产或阶段发布适用时 | 不能抵消未关闭的实验室高风险失败 |

## 10. 风险到证据的追踪

| 风险 | 来源 | 需求/接口 | 测试重点 | 技术 | 环境/设备 | 判定依据 | 证据 | 门禁 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{render_coverage(risks)}

{render_test_focus(context)}## 11. 专有验证设计

### 11.1 实时性与资源

- 关键时序：{value_or(system.get("real_time_constraints"))}
- 资源预算：{value_or(system.get("resource_budgets"))}
- 要求在代表性最坏硬件和最大预期负载下取得最坏工况证据，平均性能不作为实时性结论。

### 11.2 硬件与通信接口

- 硬件/芯片组合：{value_or(system.get("hardware_variants"))}
- 关键接口：{value_or(system.get("interfaces"))}
- 使用成对矩阵控制组合数量，对高负载、最慢时钟、最多外设和最高风险变体执行重点验证。

### 11.3 电源、故障与恢复

- 电源与恢复设计：{value_or(system.get("power_and_recovery"))}
- 验证掉电、瞬断、复位、看门狗、存储损坏、降级和安全状态；记录恢复时间、数据一致性与告警。

### 11.4 升级与回滚

- 升级机制：{value_or(system.get("upgrade_mechanism"))}
- 覆盖中断、断电、完整性、鉴权、版本兼容、降级和回滚；若不涉及升级，应在范围中明确记录。

### 11.5 安全与合规

- 安全边界：{value_or(system.get("security_boundaries"))}
- 适用标准与法规：{value_or(system.get("standards_and_regulations"))}
- 标准适用性、条款解释和认证结论必须由有资格的责任人确认；本文档不自动构成合规声明。

### 11.6 环境、可靠性和量产

- 环境剖面：{value_or(system.get("environmental_profile"))}
- 仅在适用时规划 EMC、环境、寿命、产线烧录、校准、追溯和返修验证，并区分内部预试与认可实验室报告。

## 12. 环境、数据与工具

| 环境 | 目的 | 保真度/代表性 | 设备与工装 | 覆盖与限制 |
| --- | --- | --- | --- | --- |
{render_environments(context)}

- 样机可用性：{value_or(constraints.get("hardware_availability"))}
- 实验室容量：{value_or(constraints.get("lab_capacity"))}
- 工具链：{value_or(constraints.get("tooling"))}
- 进度约束：{value_or(constraints.get("schedule"))}
- 外部依赖：{value_or(constraints.get("dependencies"))}
- 每个环境必须记录固件、配置、标定、板卡编号、仪器和原始数据，保证失败可复现。

## 13. 发布门禁

| 门禁 | 客观判据 | 所需证据 | 负责人 | 未满足时的动作 |
| --- | --- | --- | --- | --- |
{render_gates(context)}

## 14. 指标与监控

| 指标 | 用途 | 目标或趋势 | 行动阈值 |
| --- | --- | --- | --- |
| P0/P1 风险关闭率 | 判断发布风险是否收敛 | 发布前 100% 有有效关闭证据 | 存在未关闭 P0 时阻断 |
| 关键需求/接口追踪率 | 防止验证范围遗漏 | 目标待项目确认 | 发布评审前补齐 |
| 硬件变体失败分布 | 发现批次或配置集中问题 | 无不可解释差异 | 出现集中失败时暂停放行 |
| 真实硬件时序/资源余量 | 防止临界状态放行 | 满足项目预算 | 超预算时阻断或调整适用范围 |
| 恢复与升级成功率 | 判断现场可维护性 | 依据产品目标和样本量确认 | 出现不可恢复状态时阻断 |
| 缺陷逃逸与重复失败率 | 评估策略有效性 | 按版本持续下降 | 异常上升时重新评估风险模型 |

## 15. 假设、开放问题与决策点

| 类型 | 内容 | 影响 | 责任人 | 截止决策点 |
| --- | --- | --- | --- | --- |
{render_assumptions(context, gaps)}

## 16. 下一步行动

| 优先级 | 行动 | 产出 | 负责人 | 依赖 |
| --- | --- | --- | --- | --- |
{render_next_actions(risks)}

---

本文件是策略草稿。未执行的验证项目不得写成“已通过”，未取得的认证和现场证据不得写成“已合规”。
"""


def load_context(file_path: str) -> dict[str, Any]:
    absolute_path = Path(file_path).resolve()
    try:
        raw = absolute_path.read_text(encoding="utf-8")
    except OSError as error:
        raise RuntimeError(f"无法读取输入文件 {absolute_path}: {error}") from error
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"输入不是有效 JSON: {error}") from error
    if not isinstance(parsed, dict):
        raise RuntimeError("输入 JSON 顶层必须是对象")
    return parsed


def write_output(file_path: str | None, content: str) -> None:
    if not file_path:
        sys.stdout.write(content)
        return
    absolute_path = Path(file_path).resolve()
    absolute_path.parent.mkdir(parents=True, exist_ok=True)
    absolute_path.write_text(content, encoding="utf-8")
    sys.stdout.write(f"已生成: {absolute_path}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="strategy_kit.py",
        description="嵌入式测试策略工具",
        epilog=USAGE,
    )
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser("init", help="生成空白策略上下文")
    init_parser.add_argument(
        "--output", default="strategy-context.json", help="输出 JSON 文件"
    )

    generate_parser = subparsers.add_parser("generate", help="生成测试策略")
    generate_parser.add_argument("--input", required=True, help="输入 JSON 文件")
    generate_parser.add_argument("--output", help="输出 Markdown 文件")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "init":
        output = Path(args.output).resolve()
        if output.exists():
            sys.stderr.write(
                f"输出文件已存在，未覆盖: {output}\n请选择新的 --output。\n"
            )
            return 1
        write_output(
            str(output),
            json.dumps(EMPTY_CONTEXT, ensure_ascii=False, indent=2) + "\n",
        )
        return 0

    if args.command == "generate":
        try:
            context = load_context(args.input)
            write_output(args.output, render_strategy(context))
        except RuntimeError as error:
            sys.stderr.write(f"{error}\n")
            return 1
        return 0

    parser.print_usage(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
