import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const script = join(root, "scripts", "strategy_kit.mjs");

function run(args) {
  return spawnSync(process.execPath, [script, ...args], {
    cwd: root,
    encoding: "utf8",
  });
}

test("example context generates analysis-first strategy with UIP priority", () => {
  const result = run([
    "generate",
    "--input",
    "examples/strategy-context.example.json",
  ]);

  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /## 3\. 功能影响点分析/);
  assert.match(result.stdout, /## 4\. 交叉影响点分析/);
  assert.match(result.stdout, /## 5\. 质量属性分析/);
  assert.match(result.stdout, /## 6\. 验证决策矩阵/);
  assert.match(result.stdout, /## 8\. 整机基本功能验证/);
  assert.match(result.stdout, /R1 .* \| 5 \| 5 \| 4 \| 100 \| P0/);
  assert.match(result.stdout, /R2 .* \| 4 \| 5 \| 3 \| 60 \| P1/);
});

test("incomplete risk dimensions do not receive a misleading priority", () => {
  const directory = mkdtempSync(join(tmpdir(), "strategy-test-"));
  const input = join(directory, "context.json");
  try {
    writeFileSync(
      input,
      JSON.stringify({
        sources: [],
        project: { name: "Incomplete", scope_in: [], scope_out: [] },
        embedded_system: {},
        functional_impacts: [],
        cross_impacts: [],
        quality_attributes: [],
        baseline_validation: {},
        risk_scale_basis: "",
        risks: [
          {
            id: "R1",
            description: "缺少用户规模与触发概率",
            impact: 5,
            affected_scope: "待确认",
          },
        ],
      }),
      "utf8",
    );

    const result = run(["generate", "--input", input]);
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /风险缺少 U、I 或 P，无法完成优先级排序/);
    assert.match(result.stdout, /\| 待确认 \|/);
    assert.match(result.stdout, /补齐风险的受影响用户\/设备规模级别/);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});

