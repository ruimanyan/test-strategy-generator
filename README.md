# 嵌入式测试策略生成器

一个面向嵌入式产品、固件发布和软硬件集成项目的测试策略技能。它从 PRD、Jira、Teambition 和飞书云文档中提取重点，先分析功能影响、交叉影响和质量属性，再决定验证范围与深度，最后安排整机基本功能验证。

## 安装

克隆仓库后，把技能目录复制到 Claude/Codex 的本地 skills 目录：

```bash
git clone https://github.com/ruimanyan/test-strategy-generator.git
cp -r test-strategy-generator/skills/test-strategy-generator ~/.claude/skills/test-strategy-generator
```

Windows PowerShell：

```powershell
git clone https://github.com/ruimanyan/test-strategy-generator.git
Copy-Item -Recurse .\test-strategy-generator\skills\test-strategy-generator "$env:USERPROFILE\.claude\skills\test-strategy-generator"
```

仓库同时包含 Claude Code 插件清单 `.claude-plugin/plugin.json`。

## 核心能力

- 统一处理 PRD、Jira、Teambition 和飞书云文档，并记录版本、更新时间及来源冲突。
- 分析功能影响点、跨功能/软硬件/接口/状态交叉影响，以及嵌入式质量属性。
- 明确每项分析点是否需要验证：必须验证、条件验证、可继承证据、不验证或待确认。
- 按“受影响用户/设备规模 × 影响程度 × 触发概率”生成策略优先级。
- 覆盖实时性、资源、硬件变体、通信接口、掉电恢复、OTA/回滚、安全、环境与可靠性。
- 在重点影响验证之后执行整机基本功能、关键链路和回归冒烟验证。

## 工作流

```text
输入物归一化
  -> 功能影响点
  -> 交叉影响点
  -> 质量属性
  -> 验证决策矩阵
  -> 策略优先级
  -> 重点影响验证
  -> 整机基本功能验证
  -> 发布门禁
```

策略优先级：

```text
优先级分 = 受影响用户/设备规模 U × 影响程度 I × 触发概率 P
```

默认 `P0 >= 80`、`P1 >= 40`、`P2 >= 16`，其余为 P3。可检测性用于选择测试手段和证据深度，不进入优先级分数。

## 使用

在支持该技能的客户端中调用：

```text
$test-strategy-generator
根据 PRD、Jira、Teambition 和飞书文档生成本版本的嵌入式测试策略。
重点分析功能影响点、交叉影响点、质量属性、是否验证以及整机基本功能。
```

也可以使用脚本生成结构化草稿：

```bash
cd skills/test-strategy-generator
node scripts/strategy_kit.mjs init --output strategy-context.json
node scripts/strategy_kit.mjs generate --input strategy-context.json --output test-strategy.md
```

可参考 [示例输入](skills/test-strategy-generator/assets/example-context.json) 填写项目上下文。

## 目录

```text
.
|-- .claude-plugin/
|   `-- plugin.json
|-- README.md
`-- skills/
    `-- test-strategy-generator/
        |-- SKILL.md
        |-- agents/openai.yaml
        |-- assets/
        |   |-- example-context.json
        |   `-- test-strategy-template.md
        |-- references/
        |   |-- embedded-strategy-playbook.md
        |   `-- input-sources.md
        `-- scripts/strategy_kit.mjs
```

需要 Node.js 18 或更高版本。脚本只依赖 Node.js 标准库。

