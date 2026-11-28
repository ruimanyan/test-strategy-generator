from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "strategy_kit.py"
PYTHON_ENV = {
    **os.environ,
    "PYTHONUTF8": "1",
    "PYTHONIOENCODING": "utf-8",
}


def run_strategy(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=PYTHON_ENV,
        check=False,
    )


class StrategyKitTests(unittest.TestCase):
    def test_example_context_generates_analysis_first_strategy(self) -> None:
        result = run_strategy(
            "generate",
            "--input",
            "examples/strategy-context.example.json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        for heading in [
            "## 3. 功能影响点分析",
            "## 4. 交叉影响点分析",
            "## 5. 质量属性分析",
            "## 6. 验证决策矩阵",
            "## 8. 整机基本功能验证",
        ]:
            self.assertIn(heading, result.stdout)
        self.assertRegex(result.stdout, r"R1 .* \| 5 \| 5 \| 4 \| 100 \| P0")
        self.assertRegex(result.stdout, r"R2 .* \| 4 \| 5 \| 3 \| 60 \| P1")

    def test_incomplete_risk_dimensions_do_not_receive_priority(self) -> None:
        context = {
            "sources": [],
            "project": {
                "name": "Incomplete",
                "scope_in": [],
                "scope_out": [],
            },
            "embedded_system": {},
            "functional_impacts": [],
            "cross_impacts": [],
            "quality_attributes": [],
            "baseline_validation": {},
            "risk_scale_basis": "",
            "risks": [
                {
                    "id": "R1",
                    "description": "缺少用户规模与触发概率",
                    "impact": 5,
                    "affected_scope": "待确认",
                }
            ],
        }
        with tempfile.TemporaryDirectory(prefix="strategy-test-") as directory:
            input_path = Path(directory) / "context.json"
            input_path.write_text(
                json.dumps(context, ensure_ascii=False), encoding="utf-8"
            )
            result = run_strategy("generate", "--input", str(input_path))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("风险缺少 U、I 或 P，无法完成优先级排序", result.stdout)
        self.assertIn("| 待确认 |", result.stdout)
        self.assertIn("补齐风险的受影响用户/设备规模级别", result.stdout)

    def test_skill_validator(self) -> None:
        result = subprocess.run(
            [sys.executable, "scripts/validate_skill.py", "."],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=PYTHON_ENV,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("校验通过", result.stdout)


if __name__ == "__main__":
    unittest.main()

