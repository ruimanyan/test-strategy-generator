#!/usr/bin/env node

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { mkdirSync } from "node:fs";

const USAGE = `嵌入式测试策略工具

用法:
  node strategy_kit.mjs init [--output strategy-context.json]
  node strategy_kit.mjs generate --input strategy-context.json [--output test-strategy.md]
`;

const EMPTY_CONTEXT = {
  sources: [],
  source_conflicts: [],
  project: {
    name: "",
    version: "",
    lifecycle_stage: "",
    intended_use: "",
    change_summary: "",
    release_decision: "",
    scope_in: [],
    scope_out: [],
    owners: [],
  },
  embedded_system: {
    hardware_variants: [],
    mcu_or_soc: [],
    software_platform: [],
    interfaces: [],
    real_time_constraints: [],
    resource_budgets: [],
    power_and_recovery: [],
    upgrade_mechanism: "",
    security_boundaries: [],
    environmental_profile: [],
    standards_and_regulations: [],
  },
  functional_impacts: [],
  cross_impacts: [],
  quality_attributes: [],
  baseline_validation: {
    objective: "",
    configs: [],
    required_flows: [],
    regression_scope: [],
    evidence: [],
  },
  risk_scale_basis: "",
  quality_goals: [],
  risks: [],
  test_focus: [],
  environments: [],
  constraints: {
    hardware_availability: "",
    lab_capacity: "",
    tooling: [],
    schedule: "",
    dependencies: [],
  },
  quality_gates: [],
  assumptions: [],
  open_questions: [],
  risk_thresholds: {
    P0: 80,
    P1: 40,
    P2: 16,
  },
};

function parseArgs(argv) {
  const [command, ...rest] = argv;
  const options = {};
  for (let index = 0; index < rest.length; index += 1) {
    const token = rest[index];
    if (!token.startsWith("--")) {
      throw new Error(`无法识别的参数: ${token}`);
    }
    const key = token.slice(2);
    const value = rest[index + 1];
    if (!value || value.startsWith("--")) {
      throw new Error(`参数 ${token} 缺少值`);
    }
    options[key] = value;
    index += 1;
  }
  return { command, options };
}

function loadContext(filePath) {
  const absolutePath = resolve(filePath);
  let raw;
  try {
    raw = readFileSync(absolutePath, "utf8");
  } catch (error) {
    throw new Error(`无法读取输入文件 ${absolutePath}: ${error.message}`);
  }

  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    throw new Error(`输入不是有效 JSON: ${error.message}`);
  }

  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("输入 JSON 顶层必须是对象");
  }
  return parsed;
}

function writeOutput(filePath, content) {
  if (!filePath) {
    process.stdout.write(content);
    return;
  }
  const absolutePath = resolve(filePath);
  mkdirSync(dirname(absolutePath), { recursive: true });
  writeFileSync(absolutePath, content, "utf8");
  process.stdout.write(`已生成: ${absolutePath}\n`);
}

function asArray(value) {
  if (value == null || value === "") {
    return [];
  }
  return Array.isArray(value) ? value : [value];
}

function valueOr(value, fallback = "待确认") {
  if (value == null || value === "") {
    return fallback;
  }
  if (Array.isArray(value)) {
    return value.length > 0 ? value.join("、") : fallback;
  }
  return String(value);
}

function md(value, fallback = "待确认") {
  return valueOr(value, fallback)
    .replaceAll("|", "\\|")
    .replace(/\r?\n/g, "<br>");
}

function bullets(values, fallback = "待确认") {
  const items = asArray(values).filter(
    (item) => item != null && String(item).trim() !== "",
  );
  if (items.length === 0) {
    return `- ${fallback}`;
  }
  return items.map((item) => `- ${String(item).trim()}`).join("\n");
}

function boundedNumber(value, fallback = 3) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return fallback;
  }
  return Math.min(5, Math.max(1, Math.round(parsed)));
}

function thresholdsFrom(context) {
  const provided = context.risk_thresholds ?? {};
  return {
    P0: Number(provided.P0 ?? 80),
    P1: Number(provided.P1 ?? 40),
    P2: Number(provided.P2 ?? 16),
  };
}

function priorityFor(score, thresholds) {
  if (score >= thresholds.P0) {
    return "P0";
  }
  if (score >= thresholds.P1) {
    return "P1";
  }
  if (score >= thresholds.P2) {
    return "P2";
  }
  return "P3";
}

function normalizeRisks(context) {
  const thresholds = thresholdsFrom(context);
  return asArray(context.risks)
    .map((risk, index) => {
      const impact = boundedNumber(risk.impact);
      const hasUserTier =
        risk.affected_user_tier != null || risk.user_scale_tier != null;
      const hasImpact = Number.isFinite(Number(risk.impact));
      const hasTriggerProbability =
        risk.trigger_probability != null || risk.likelihood != null;
      const affectedUserTier = boundedNumber(
        risk.affected_user_tier ?? risk.user_scale_tier,
      );
      const triggerProbability = boundedNumber(
        risk.trigger_probability ?? risk.likelihood,
      );
      const detectabilityGap = boundedNumber(risk.detectability_gap);
      const scoreKnown =
        hasUserTier && hasImpact && hasTriggerProbability;
      const score = scoreKnown
        ? affectedUserTier * impact * triggerProbability
        : null;
      return {
        ...risk,
        id: valueOr(risk.id, `R${index + 1}`),
        affectedScope:
          risk.affected_scope ??
          risk.affected_users ??
          risk.user_scope ??
          risk.affected_devices,
        affectedUserTier,
        affectedUserTierAssumed: !hasUserTier,
        impact,
        impactAssumed: !hasImpact,
        triggerProbability,
        triggerProbabilityAssumed: !hasTriggerProbability,
        detectabilityGap,
        score,
        priority: scoreKnown ? priorityFor(score, thresholds) : "待确认",
      };
    })
    .sort(
      (left, right) =>
        (right.score ?? -1) - (left.score ?? -1) ||
        right.affectedUserTier - left.affectedUserTier ||
        right.impact - left.impact ||
        right.triggerProbability - left.triggerProbability,
    );
}

function includesPattern(text, pattern) {
  return pattern.test(text);
}

function suggestionsForRisk(risk) {
  const text = [
      risk.description,
      risk.trigger,
      risk.impact_detail,
      ...asArray(risk.areas),
    ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  const rules = [
    {
      pattern: /实时|时序|抖动|截止期|调度|中断延迟|中断负载|中断响应|isr|wcet|jitter|deadline|timing/,
      technique: "最坏任务集、周期压力、跟踪与抖动统计",
      evidence: "最大响应时间、WCET、抖动和资源余量",
      environment: "HIL/真实硬件",
    },
    {
      pattern: /内存|栈|堆|存储|flash|ram|rom|带宽|cpu|资源|泄漏|碎片/,
      technique: "资源基线与饱和压力、静态分析、长时间趋势观测",
      evidence: "最坏负载下的峰值/余量和无持续漂移",
      environment: "HIL/真实硬件",
    },
    {
      pattern: /电源|掉电|欠压|瞬断|复位|看门狗|启动|恢复|降级|brownout|watchdog|recovery/,
      technique: "功率循环、故障注入、启动/复位序列与恢复验证",
      evidence: "安全状态、数据一致性、恢复时间和告警",
      environment: "HIL/真实硬件",
    },
    {
      pattern: /can|lin|uart|spi|i2c|i²c|以太网|ethernet|usb|无线|蓝牙|wifi|wi-fi|协议|总线|接口/,
      technique: "协议一致性、错帧/超时/重传/拥塞与互操作测试",
      evidence: "协议追踪、错误码、恢复行为和版本矩阵结果",
      environment: "HIL/台架",
    },
    {
      pattern: /ota|升级|更新|回滚|迁移|固件包|版本降级|rollback|update/,
      technique: "升级链路、断电中断、签名完整性、兼容矩阵与回滚测试",
      evidence: "升级成功/失败后的可启动状态、版本和回滚结果",
      environment: "HIL/真实硬件",
    },
    {
      pattern: /安全|威胁|攻击|密钥|调试口|启动链|鉴权|授权|security|secure boot|debug port/,
      technique: "威胁建模、滥用用例、启动链、调试口和密钥生命周期验证",
      evidence: "攻击面、防护有效性、日志和恢复结果",
      environment: "真实硬件/安全台架",
    },
    {
      pattern: /硬件|板卡|芯片|外设|批次|校准|装配|器件|hardware|board|variant/,
      technique: "最坏配置成对矩阵、金样对比和批次/校准差异分析",
      evidence: "各变体结果、退化幅度和不可解释差异清单",
      environment: "真实硬件矩阵",
    },
    {
      pattern: /环境|温度|湿度|振动|冲击|粉尘|防水|emc|altitude|thermal/,
      technique: "场景剖面、内部预试、边界环境复现和认可实验室验证",
      evidence: "标准/客户规范、实测曲线和实验室报告",
      environment: "环境台架/认可实验室",
    },
    {
      pattern: /安全功能|危害|故障安全|iso 26262|iec 61508|iec 62304|do-178/,
      technique: "危害分析追踪、安全机制验证、故障注入和独立评审",
      evidence: "安全目标追踪、故障响应和独立性证据",
      environment: "HIL/评审证据链",
    },
    {
      pattern: /数据|持久化|完整性|eeprom|非易失|校验|损坏|数据迁移/,
      technique: "位翻转、写入中断、磨损和双版本一致性验证",
      evidence: "数据校验、可恢复性和修复后一致性",
      environment: "HIL/真实硬件",
    },
    {
      pattern: /长稳|可靠|故障|容错|寿命|老化|soak|reliability/,
      technique: "长稳、重复循环、随机故障注入和趋势监控",
      evidence: "长期资源、错误率、重启和性能衰减趋势",
      environment: "HIL/环境台架",
    },
  ];

  const matches = rules.filter((rule) => includesPattern(text, rule.pattern));
  if (matches.length === 0) {
    matches.push({
      technique: "需求边界、状态转换、异常流和关键业务链路验证",
      evidence: "可观察的预期结果、异常处理和失败诊断信息",
      environment: "主机/SIL，关键链路在 HIL/真实硬件确认",
    });
  }
  return matches.slice(0, 3);
}

function riskMethod(risk) {
  if (valueOr(risk.test_method, "") !== "") {
    return risk.test_method;
  }
  return suggestionsForRisk(risk)
    .map((item) => item.technique)
    .join("<br>");
}

function riskEnvironment(risk) {
  if (valueOr(risk.environment, "") !== "") {
    return risk.environment;
  }
  return [
    ...new Set(
      suggestionsForRisk(risk)
        .map((item) => item.environment)
        .filter(Boolean),
    ),
  ].join("<br>");
}

function riskEvidence(risk) {
  if (valueOr(risk.evidence, "") !== "") {
    return risk.evidence;
  }
  return [
    ...new Set(
      suggestionsForRisk(risk)
        .map((item) => item.evidence)
        .filter(Boolean),
    ),
  ].join("<br>");
}

function riskGate(risk) {
  if (valueOr(risk.gate, "") !== "") {
    return risk.gate;
  }
  if (risk.priority === "P0" || risk.priority === "P1") {
    return "发布前关闭并归档有效证据";
  }
  return "阶段评审确认";
}

function contextGaps(context, risks) {
  const project = context.project ?? {};
  const system = context.embedded_system ?? {};
  const constraints = context.constraints ?? {};
  const gaps = [];

  if (asArray(context.sources).length === 0) {
    gaps.push("建立 PRD、Jira、Teambition、飞书文档或其他输入物的来源清单。");
  } else if (
    asArray(context.sources).some(
      (source) =>
        !source ||
        !source.source_id ||
        (!source.version && !source.updated_at) ||
        !source.captured_at,
    )
  ) {
    gaps.push("补齐来源 ID、版本和更新时间/采集时间，避免使用无法复现的项目快照。");
  }
  const openConflicts = asArray(context.source_conflicts).filter(
    (conflict) => !/resolved|closed|已解决|已关闭/i.test(conflict?.status ?? ""),
  );
  if (openConflicts.length > 0) {
    gaps.push(`解决或明确处置 ${openConflicts.length} 项来源冲突。`);
  }
  if (!project.release_decision) {
    gaps.push("确认本策略要支持的发布/阶段决定及批准人。");
  }
  if (asArray(context.functional_impacts).length === 0) {
    gaps.push("从输入物识别功能影响点，并逐项给出验证决定和理由。");
  }
  if (asArray(context.cross_impacts).length === 0) {
    gaps.push("分析功能、软硬件、接口、状态和资源之间的交叉影响。");
  }
  if (asArray(context.quality_attributes).length === 0) {
    gaps.push("识别适用的质量属性并定义目标、测量方式和验证决定。");
  }
  if (asArray(context.baseline_validation?.required_flows).length === 0) {
    gaps.push("定义重点验证之后的整机基本功能关键流、代表配置和判定依据。");
  }
  if (!project.scope_in || asArray(project.scope_in).length === 0) {
    gaps.push("确认本次纳入验证的产品、软件和硬件范围。");
  }
  if (!project.scope_out || asArray(project.scope_out).length === 0) {
    gaps.push("明确排除范围及其风险接受人，避免覆盖面被误解。");
  }
  if (asArray(system.hardware_variants).length === 0) {
    gaps.push("确认目标板卡、芯片修订、外设批次和最坏配置。");
  }
  if (asArray(system.interfaces).length === 0) {
    gaps.push("列出关键外部/内部接口和版本互操作范围。");
  }
  if (asArray(system.real_time_constraints).length === 0) {
    gaps.push("确认关键任务截止期、抖动、中断与最坏负载。");
  }
  if (asArray(system.resource_budgets).length === 0) {
    gaps.push("确认 CPU、内存、存储、带宽、功耗和热预算。");
  }
  if (asArray(system.standards_and_regulations).length === 0) {
    gaps.push("确认适用标准、法规与认证路径，或由责任人明确记录不适用。");
  }
  if (risks.length === 0) {
    gaps.push("建立风险登记；当前没有可用于分配验证深度的风险项。");
  }
  if (!context.risk_scale_basis) {
    gaps.push("明确受影响范围的计数口径，例如设备台数、终端用户数或现场站点数。");
  }
  if (risks.some((risk) => risk.affectedUserTierAssumed)) {
    gaps.push("补齐风险的受影响用户/设备规模级别 U(1-5)，并明确计数口径。");
  }
  if (risks.some((risk) => risk.impactAssumed)) {
    gaps.push("补齐风险的影响程度 I(1-5)。");
  }
  if (risks.some((risk) => risk.triggerProbabilityAssumed)) {
    gaps.push("补齐风险的触发概率 P(1-5)。");
  }
  if (risks.some((risk) => !risk.affectedScope)) {
    gaps.push("为风险补充受影响用户、设备或站点的具体范围。");
  }
  if (!constraints.hardware_availability) {
    gaps.push("确认样机数量、代表性、可用日期和台架占用。");
  }
  if (!constraints.lab_capacity) {
    gaps.push("确认 HIL、环境、EMC 或认证实验室资源。");
  }
  if (
    risks.some((risk) => ["P0", "P1"].includes(risk.priority)) &&
    !asArray(context.environments).some((env) =>
      /hil|hardware|真实硬件|台架/i.test(
        `${env?.name ?? env} ${env?.fidelity ?? ""}`,
      ),
    )
  ) {
    gaps.push("为 P0/P1 风险补充可执行的 HIL 或真实硬件环境。");
  }
  return gaps;
}

function renderFunctionalImpacts(context) {
  const impacts = asArray(context.functional_impacts);
  if (impacts.length === 0) {
    return "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | 输入不足，不能判断影响范围 |";
  }
  return impacts
    .map(
      (item) =>
        `| ${md(item.id)} | ${md(item.change)} | ${md(item.function)} | ${md(item.change_type)} | ${md(item.impact)} | ${md(item.source_refs)} | ${md(item.decision)} | ${md(item.rationale)} |`,
    )
    .join("\n");
}

function renderCrossImpacts(context) {
  const impacts = asArray(context.cross_impacts);
  if (impacts.length === 0) {
    return "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |";
  }
  return impacts
    .map(
      (item) =>
        `| ${md(item.id)} | ${md(item.interaction)} | ${md(item.failure_mode)} | ${md(item.affected)} | ${md(item.source_refs)} | ${md(item.decision)} | ${md(item.environment)} / ${md(item.oracle)} |`,
    )
    .join("\n");
}

function renderQualityAttributes(context) {
  const attributes = asArray(context.quality_attributes);
  if (attributes.length === 0) {
    return "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |";
  }
  return attributes
    .map(
      (item) =>
        `| ${md(item.attribute)} | ${md(item.target)} | ${md(item.impact)} | ${md(item.measurement)} | ${md(item.worst_case)} | ${md(item.decision)} | ${md(item.owner)} / ${md(item.source_refs)} |`,
    )
    .join("\n");
}

function renderValidationDecisions(context) {
  const decisions = [
    ...asArray(context.functional_impacts).map((item) => ({
      id: item.id,
      type: "功能",
      decision: item.decision,
      depth: item.priority ?? item.depth,
      rationale: item.rationale,
      evidence: item.required_evidence ?? item.evidence,
    })),
    ...asArray(context.cross_impacts).map((item) => ({
      id: item.id,
      type: "交叉",
      decision: item.decision,
      depth: item.priority ?? item.depth,
      rationale: item.rationale,
      evidence: item.required_evidence ?? item.evidence ?? item.oracle,
    })),
    ...asArray(context.quality_attributes).map((item) => ({
      id: item.id,
      type: "质量",
      decision: item.decision,
      depth: item.priority ?? item.depth,
      rationale: item.rationale,
      evidence: item.required_evidence ?? item.evidence ?? item.measurement,
    })),
  ];
  if (decisions.length === 0) {
    return "| 待建立 | 待确认 | 待确认 | 待确认 | 必须先完成影响分析 | 待确认 |";
  }
  return decisions
    .map(
      (item) =>
        `| ${md(item.id)} | ${md(item.type)} | ${md(item.decision)} | ${md(item.depth)} | ${md(item.rationale)} | ${md(item.evidence)} |`,
    )
    .join("\n");
}

function renderBaselineValidation(context) {
  const baseline = context.baseline_validation ?? {};
  const defaultFlows = [
    "上电、自检、版本识别和启动",
    "核心业务闭环",
    "关键接口、外设、诊断和告警",
    "停止、重启、异常恢复和安全状态",
    "未变更关键功能的发布冒烟",
  ];
  const flows = asArray(baseline.required_flows);
  const rows = (flows.length ? flows : defaultFlows)
    .map((flow, index) => {
      const item = typeof flow === "string" ? { flow } : flow;
      return `| ${md(item.flow, defaultFlows[index] ?? "待确认")} | ${md(item.configs ?? baseline.configs)} | ${md(item.preconditions)} | ${md(item.oracle)} | ${md(item.evidence ?? baseline.evidence)} | ${md(item.owner)} |`;
    })
    .join("\n");
  return `- 验证目标：${valueOr(baseline.objective)}
- 代表性配置：${valueOr(baseline.configs)}
- 回归范围：${valueOr(baseline.regression_scope)}
- 证据要求：${valueOr(baseline.evidence)}

| 关键流 | 代表配置 | 前置条件 | 判定依据 | 证据 | 负责人 |
| --- | --- | --- | --- | --- | --- |
${rows}`;
}

function renderSources(context) {
  const sources = asArray(context.sources);
  const sourceRows = sources.length
    ? sources
        .map((source) => {
          const time = [
            source.version ? `版本：${source.version}` : "",
            source.updated_at ? `更新：${source.updated_at}` : "",
            source.captured_at ? `采集：${source.captured_at}` : "",
          ]
            .filter(Boolean)
            .join("；");
          const locator = [source.title, source.locator]
            .filter(Boolean)
            .join(" / ");
          return `| ${md(source.source_id)} | ${md(source.type)} | ${md(locator)} | ${md(time)} | ${md(source.authority)} | ${md(source.status)} |`;
        })
        .join("\n")
    : "| 待建立 | 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |";

  const conflicts = asArray(context.source_conflicts);
  const conflictRows = conflicts.length
    ? conflicts
        .map(
          (conflict) =>
            `| ${md(conflict.topic)} | ${md(conflict.source_ids)} | ${md(conflict.detail)} | ${md(conflict.impact)} | ${md(conflict.status)} | ${md(conflict.owner)} / ${md(conflict.decision_point)} |`,
        )
        .join("\n")
    : "| 未记录 | - | 未记录来源冲突；仍需复核时效和权限 | - | 待确认 | 待确认 |";

  return `## 输入物与事实来源

| 来源 ID | 类型 | 标题/定位 | 版本与时间 | 权威领域 | 采集状态 |
| --- | --- | --- | --- | --- | --- |
${sourceRows}

### 来源冲突与时效问题

| 主题 | 来源 | 冲突或时效问题 | 影响 | 处理状态 | 裁决人/决策点 |
| --- | --- | --- | --- | --- | --- |
${conflictRows}
`;
}

function renderRisks(risks, thresholds) {
  if (risks.length === 0) {
    return "| 待建立 | 待确认 | 尚未录入风险 | 待确认 | - | - | - | - | - | 待确认 |";
  }
  return risks
    .map(
      (risk) =>
        `| ${md(risk.id)} | ${md(risk.analysis_refs)} | ${md(risk.description)} | ${md(risk.affectedScope)} | ${risk.affectedUserTier} | ${risk.impact} | ${risk.triggerProbability} | ${md(risk.score)} | ${risk.priority} | ${md(risk.owner)} |`,
    )
    .join("\n")
    .concat(
      `\n\n排序依据：受影响用户/设备规模 U × 影响程度 I × 触发概率 P。阈值：P0 ≥ ${thresholds.P0}；P1 ≥ ${thresholds.P1}；P2 ≥ ${thresholds.P2}；其余为 P3。可检测性不进入优先级分数。`,
    );
}

function renderCoverage(risks) {
  if (risks.length === 0) {
    return "| 待建立 | - | - | - | - | - | - | - | - |";
  }
  return risks
    .map(
      (risk) =>
        `| ${md(risk.id)} ${risk.priority} | ${md(risk.source_refs)} | ${md(risk.requirement_refs)} | ${md(risk.test_focus ?? risk.trigger)} | ${md(riskMethod(risk))} | ${md(riskEnvironment(risk))} | ${md(riskEvidence(risk))} | ${md(risk.evidence_deliverable ?? "日志、仪器记录和分析报告")} | ${md(riskGate(risk))} |`,
    )
    .join("\n");
}

function renderEnvironments(context) {
  const environments = asArray(context.environments);
  if (environments.length === 0) {
    return "| 待确认 | 待确认 | 待确认 | 待确认 | 待确认 |";
  }
  return environments
    .map((environment) => {
      if (typeof environment === "string") {
        return `| ${md(environment)} | 待确认 | 待确认 | 待确认 | 待确认 |`;
      }
      return `| ${md(environment.name)} | ${md(environment.purpose)} | ${md(environment.fidelity)} | ${md(environment.equipment)} | ${md(environment.coverage)} |`;
    })
    .join("\n");
}

function renderTestFocus(context) {
  const focus = asArray(context.test_focus);
  if (focus.length === 0) {
    return "";
  }
  const rows = focus
    .map((item) => {
      if (typeof item === "string") {
        return `| ${md(item)} | 待确认 | 待确认 | 待确认 |`;
      }
      return `| ${md(item.focus)} | ${md(item.method)} | ${md(item.environment)} | ${md(item.oracle)} |`;
    })
    .join("\n");
  return `### 10.1 补充专项重点

| 重点 | 方法 | 环境/设备 | 判定依据 |
| --- | --- | --- | --- |
${rows}

`;
}

function renderGates(context) {
  const gates = asArray(context.quality_gates);
  const projectGateRows = gates.map(
    (gate, index) =>
      `| ${md(gate.name, `G${index + 1}`)} | ${md(gate.criterion)} | ${md(gate.evidence)} | ${md(gate.owner)} | ${md(gate.failure_action ?? "阻断发布，完成整改或按授权流程接受风险")} |`,
  );
  const baselineGateRows = [
    "| BASE-1 | P0/P1 风险均有有效关闭证据 | 风险追踪、测试记录与评审结论 | 发布负责人 | 阻断发布或按授权流程处置 |",
    "| BASE-2 | 无阻断缺陷，其他已知问题有责任人和处置计划 | 缺陷清单与风险接受记录 | 质量负责人 | 阻断发布 |",
    "| BASE-3 | 最坏目标硬件满足关键时序和资源预算 | HIL 实测、仪器记录和基线报告 | 技术负责人 | 阻断发布或调整适用范围 |",
    "| BASE-4 | 启动、异常恢复和安全状态符合要求 | 故障注入、复位/掉电和恢复记录 | 系统负责人 | 阻断发布 |",
    "| BASE-5 | 适用升级、环境、安全或法规证据齐全 | 升级/回滚、实验室或评审报告 | 对应责任负责人 | 阻断受影响发布场景 |",
    "| BASE-6 | 测试配置与证据可追溯、可复现 | 基线清单、原始数据和环境记录 | 测试负责人 | 补齐证据后重新评审 |",
  ];
  return [...projectGateRows, ...baselineGateRows].join("\n");
}

function renderAssumptions(context, generatedGaps) {
  const rows = [];
  for (const assumption of asArray(context.assumptions)) {
    const item =
      typeof assumption === "string"
        ? { content: assumption }
        : {
            content: assumption.content,
            impact: assumption.impact,
            owner: assumption.owner,
            decision_point: assumption.decision_point,
          };
    rows.push(
      `| 假设 | ${md(item.content)} | ${md(item.impact)} | ${md(item.owner)} | ${md(item.decision_point)} |`,
    );
  }
  for (const question of asArray(context.open_questions)) {
    const item =
      typeof question === "string"
        ? { content: question }
        : {
            content: question.content,
            impact: question.impact,
            owner: question.owner,
            decision_point: question.decision_point,
          };
    rows.push(
      `| 开放问题 | ${md(item.content)} | ${md(item.impact)} | ${md(item.owner)} | ${md(item.decision_point)} |`,
    );
  }
  for (const gap of generatedGaps) {
    rows.push(
      `| 自动识别缺口 | ${md(gap)} | 可能影响验证深度或放行结论 | 待确认 | 发布评审前 |`,
    );
  }
  if (rows.length === 0) {
    return "| 说明 | 当前未识别结构性缺口，仍需策略负责人复核工程假设。 | - | 待确认 | 评审时 |";
  }
  return rows.join("\n");
}

function renderNextActions(risks) {
  const actions = risks.slice(0, 6).map((risk) => ({
    priority: risk.priority,
    action: `为 ${risk.id} 确认判定依据、环境、负责人和关闭证据`,
    deliverable: risk.evidence_deliverable ?? "测试设计、执行记录和评审结论",
    owner: risk.owner ?? "待确认",
    dependency: asArray(risk.requirement_refs).length
      ? asArray(risk.requirement_refs).join("、")
      : "需求/接口基线与目标硬件",
  }));
  if (actions.length === 0) {
    actions.push({
      priority: "P0",
      action: "组织风险工作坊并建立可执行的风险登记",
      deliverable: "风险清单、优先级和责任人",
      owner: "待确认",
      dependency: "产品范围、使用场景、硬件基线",
    });
  }
  return actions
    .map(
      (action) =>
        `| ${action.priority} | ${md(action.action)} | ${md(action.deliverable)} | ${md(action.owner)} | ${md(action.dependency)} |`,
    )
    .join("\n");
}

function renderStrategy(context) {
  const project = context.project ?? {};
  const system = context.embedded_system ?? {};
  const constraints = context.constraints ?? {};
  const thresholds = thresholdsFrom(context);
  const risks = normalizeRisks(context);
  const gaps = contextGaps(context, risks);
  const p0 = risks.filter((risk) => risk.priority === "P0");
  const p1 = risks.filter((risk) => risk.priority === "P1");
  const rankedRisks = risks.filter((risk) => risk.score != null);
  const topRisk = rankedRisks[0];
  const sourceCount = asArray(context.sources).length;
  const functionalCount = asArray(context.functional_impacts).length;
  const crossCount = asArray(context.cross_impacts).length;
  const qualityCount = asArray(context.quality_attributes).length;

  const summary = topRisk
    ? `本次分析使用 ${sourceCount} 项已记录输入来源，识别功能影响点 ${functionalCount} 项、交叉影响点 ${crossCount} 项、质量属性 ${qualityCount} 项。风险按受影响用户/设备规模 U${topRisk.affectedUserTier}、影响程度 I${topRisk.impact}、触发概率 P${topRisk.triggerProbability} 排序，共 ${risks.length} 项，其中 P0 ${p0.length} 项、P1 ${p1.length} 项。当前最高优先级为 ${topRisk.id}（${topRisk.priority}，${topRisk.score} 分）：${topRisk.description || "描述待补充"}。重点影响验证后，必须完成整机基本功能验证。`
    : `本次分析使用 ${sourceCount} 项已记录输入来源，识别功能影响点 ${functionalCount} 项、交叉影响点 ${crossCount} 项、质量属性 ${qualityCount} 项。当前${risks.length ? "风险缺少 U、I 或 P，无法完成优先级排序" : "尚未录入风险，验证优先级和整机放行结论不能成立"}。`;

  return `# ${valueOr(project.name, "嵌入式产品")} 测试策略

| 字段 | 内容 |
| --- | --- |
| 策略状态 | 草案，待工程复核 |
| 目标发布 | ${md(project.version)} |
| 生命周期阶段 | ${md(project.lifecycle_stage)} |
| 发布决策 | ${md(project.release_decision)} |
| 策略负责人 | ${md(project.owners)} |
| 生成方式 | 输入物影响分析驱动策略草稿 |

${renderSources(context)}

## 1. 结论摘要

${summary}

策略以输入物分析为主线：先识别功能影响点，再分析跨功能/软硬件/接口/状态的交叉影响，随后评估实时、可靠、安全、环境和资源等质量属性以及是否需要验证。重点影响验证之后，统一执行整机基本功能验证。测试层级仅用于取得匹配证据；环境、认证和安全结论必须由相应实验室、授权人员或责任部门确认。

## 2. 产品背景与边界

| 项目 | 说明 |
| --- | --- |
| 预期用途 | ${md(project.intended_use)} |
| 本次变更 | ${md(project.change_summary)} |
| 硬件基线 | ${md(system.hardware_variants)} |
| MCU/SoC | ${md(system.mcu_or_soc)} |
| 软件平台 | ${md(system.software_platform)} |
| 关键接口 | ${md(system.interfaces)} |
| 环境剖面 | ${md(system.environmental_profile)} |
| 标准与法规 | ${md(system.standards_and_regulations)} |

**纳入范围**

${bullets(project.scope_in)}

**排除范围**

${bullets(project.scope_out)}

## 3. 功能影响点分析

本表只分析输入物中的需求、缺陷、软硬件和配置变更直接影响，并明确是否需要验证。

| ID | 输入/变更 | 受影响功能 | 变更类型 | 直接后果 | 来源 | 验证决定 | 理由/前置条件 |
| --- | --- | --- | --- | --- | --- | --- | --- |
${renderFunctionalImpacts(context)}

## 4. 交叉影响点分析

本表关注单个功能变化传播到其他功能、接口、硬件、资源或状态后产生的组合风险。

| ID | 交互关系 | 可能失效 | 影响对象 | 来源 | 验证决定 | 环境/判定依据 |
| --- | --- | --- | --- | --- | --- | --- |
${renderCrossImpacts(context)}

## 5. 质量属性分析

本表把实时、可靠、安全、兼容、功耗、环境和可维护性等属性转换为可测量条件，并明确验证决定。

| 属性 | 要求/目标 | 影响点 | 测量方式 | 最坏工况/配置 | 验证决定 | 负责人/来源 |
| --- | --- | --- | --- | --- | --- | --- |
${renderQualityAttributes(context)}

## 6. 验证决策矩阵

| 分析点 | 类型 | 验证决定 | 优先级/深度 | 不验证或继承证据的理由 | 所需证据/触发条件 |
| --- | --- | --- | --- | --- | --- |
${renderValidationDecisions(context)}

## 7. 风险模型

策略优先级：受影响用户/设备规模 U(1-5) × 影响程度 I(1-5) × 触发概率 P(1-5)。本次受影响对象计数口径：${md(context.risk_scale_basis)}。

| ID | 关联分析点 | 风险 | 影响用户/设备 | 规模 U | 影响 I | 概率 P | 分数 | 优先级 | 负责人 |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |
${renderRisks(risks, thresholds)}

## 8. 整机基本功能验证

${renderBaselineValidation(context)}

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
${renderCoverage(risks)}

${renderTestFocus(context)}## 11. 专有验证设计

### 11.1 实时性与资源

- 关键时序：${valueOr(system.real_time_constraints)}
- 资源预算：${valueOr(system.resource_budgets)}
- 要求在代表性最坏硬件和最大预期负载下取得最坏工况证据，平均性能不作为实时性结论。

### 11.2 硬件与通信接口

- 硬件/芯片组合：${valueOr(system.hardware_variants)}
- 关键接口：${valueOr(system.interfaces)}
- 使用成对矩阵控制组合数量，对高负载、最慢时钟、最多外设和最高风险变体执行重点验证。

### 11.3 电源、故障与恢复

- 电源与恢复设计：${valueOr(system.power_and_recovery)}
- 验证掉电、瞬断、复位、看门狗、存储损坏、降级和安全状态；记录恢复时间、数据一致性与告警。

### 11.4 升级与回滚

- 升级机制：${valueOr(system.upgrade_mechanism)}
- 覆盖中断、断电、完整性、鉴权、版本兼容、降级和回滚；若不涉及升级，应在范围中明确记录。

### 11.5 安全与合规

- 安全边界：${valueOr(system.security_boundaries)}
- 适用标准与法规：${valueOr(system.standards_and_regulations)}
- 标准适用性、条款解释和认证结论必须由有资格的责任人确认；本文档不自动构成合规声明。

### 11.6 环境、可靠性和量产

- 环境剖面：${valueOr(system.environmental_profile)}
- 仅在适用时规划 EMC、环境、寿命、产线烧录、校准、追溯和返修验证，并区分内部预试与认可实验室报告。

## 12. 环境、数据与工具

| 环境 | 目的 | 保真度/代表性 | 设备与工装 | 覆盖与限制 |
| --- | --- | --- | --- | --- |
${renderEnvironments(context)}

- 样机可用性：${valueOr(constraints.hardware_availability)}
- 实验室容量：${valueOr(constraints.lab_capacity)}
- 工具链：${valueOr(constraints.tooling)}
- 进度约束：${valueOr(constraints.schedule)}
- 外部依赖：${valueOr(constraints.dependencies)}
- 每个环境必须记录固件、配置、标定、板卡编号、仪器和原始数据，保证失败可复现。

## 13. 发布门禁

| 门禁 | 客观判据 | 所需证据 | 负责人 | 未满足时的动作 |
| --- | --- | --- | --- | --- |
${renderGates(context)}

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
${renderAssumptions(context, gaps)}

## 16. 下一步行动

| 优先级 | 行动 | 产出 | 负责人 | 依赖 |
| --- | --- | --- | --- | --- |
${renderNextActions(risks)}

---

本文件是策略草稿。未执行的验证项目不得写成“已通过”，未取得的认证和现场证据不得写成“已合规”。
`;
}

function main() {
  let parsed;
  try {
    parsed = parseArgs(process.argv.slice(2));
  } catch (error) {
    process.stderr.write(`${error.message}\n\n${USAGE}`);
    process.exitCode = 2;
    return;
  }

  const { command, options } = parsed;
  if (command === "init") {
    const output = options.output ?? "strategy-context.json";
    if (existsSync(resolve(output))) {
      process.stderr.write(
        `输出文件已存在，未覆盖: ${resolve(output)}\n请选择新的 --output。\n`,
      );
      process.exitCode = 1;
      return;
    }
    writeOutput(output, `${JSON.stringify(EMPTY_CONTEXT, null, 2)}\n`);
    return;
  }

  if (command === "generate") {
    if (!options.input) {
      process.stderr.write(`generate 需要 --input。\n\n${USAGE}`);
      process.exitCode = 2;
      return;
    }
    try {
      const context = loadContext(options.input);
      writeOutput(options.output, renderStrategy(context));
    } catch (error) {
      process.stderr.write(`${error.message}\n`);
      process.exitCode = 1;
    }
    return;
  }

  process.stderr.write(USAGE);
  process.exitCode = 2;
}

main();
