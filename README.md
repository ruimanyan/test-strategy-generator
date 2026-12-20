# 嵌入式测试策略生成器

一个面向嵌入式产品、固件发布和软硬件集成项目的测试策略技能。它从 PRD、Jira、Teambition 和飞书云文档中提取重点，先分析功能影响、交叉影响和质量属性，再决定验证范围与深度，最后安排整机基本功能验证。

## 安装

仓库根目录就是技能目录。克隆到本地 skills 目录即可：

```bash
git clone https://github.com/ruimanyan/test-strategy-generator.git ~/.claude/skills/test-strategy-generator
```

Windows PowerShell：

```powershell
$target = "$env:USERPROFILE\.claude\skills\test-strategy-generator"
New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
git clone https://github.com/ruimanyan/test-strategy-generator.git $target
```

WorkBuddy：把整个目录放到用户级 `~/.workbuddy/skills/test-strategy-generator/`，或项目级 `<工作区>/.workbuddy/skills/test-strategy-generator/`，入口文件为目录下的 `SKILL.md`。

## 调优与回归（本地）

改动 `SKILL.md` 或 references 后，先跑仓库自检：

```bash
python scripts/validate_skill.py
python scripts/check_strategy_evals.py
python -m unittest discover -s tests -v
```

行为回归：用 `evals/cases/<case-id>/input.md` 生成策略，结果命名为 `<case-id>.md` 放入 results 目录，再执行 `python scripts/check_strategy_evals.py --submissions results`。评分是关键词级快速回归信号，结论和放行判据仍需人工评审。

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
python scripts/strategy_kit.py init --output strategy-context.json
python scripts/strategy_kit.py generate --input strategy-context.json --output test-strategy.md
```

可参考 [示例输入](examples/strategy-context.example.json) 填写项目上下文，字段约束见 [JSON Schema](schemas/strategy-context.schema.json)。

## 目录

```text
.
|-- .github/workflows/ci.yml
|-- evals/
|-- examples/
|-- references/
|-- schemas/
|-- scripts/
|-- tests/
|-- .gitattributes
|-- .gitignore
|-- CHANGELOG.md
|-- CONTRIBUTING.md
|-- LICENSE
|-- README.md
|-- SECURITY.md
`-- SKILL.md
```

需要 Python 3.10 或更高版本。脚本只依赖 Python 标准库。

