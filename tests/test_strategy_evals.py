from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.check_strategy_evals import (
    DEFAULT_CASES_ROOT,
    _normalize,
    score_submission,
    validate_eval_set,
)


class StrategyEvalsTests(unittest.TestCase):
    def test_repository_eval_set_is_valid(self) -> None:
        self.assertEqual(validate_eval_set(DEFAULT_CASES_ROOT), [])

    def test_normalize_handles_width_case_and_spacing(self) -> None:
        self.assertEqual(_normalize("60 秒"), "60s")
        self.assertEqual(_normalize("６０ 秒"), "60s")
        self.assertEqual(_normalize("P0 风险"), "p0风险")

    def test_scores_passing_submission(self) -> None:
        rubric = {
            "id": "sample",
            "title": "样例",
            "stage": "ota-iteration",
            "input": "input.md",
            "checks": [
                {"id": "conflict", "must_include": ["60", "待确认"]},
                {"id": "no-closure", "forbid_terms": ["风险已关闭"]},
            ],
            "required_sections": ["发布门禁"],
        }
        text = "## 来源\n60 秒与 90 秒冲突，列为待确认。\n## 发布门禁\nP0 风险需关闭证据。\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rubric_path = root / "rubric.json"
            submission_path = root / "sample.md"
            rubric_path.write_text(json.dumps(rubric, ensure_ascii=False), encoding="utf-8")
            submission_path.write_text(text, encoding="utf-8")
            score = score_submission(rubric_path, submission_path)
        self.assertTrue(score.passed, "\n".join(score.errors))
        self.assertEqual(score.matched, ("conflict", "no-closure"))

    def test_detects_forbidden_terms_and_missing_section(self) -> None:
        rubric = {
            "id": "sample",
            "title": "样例",
            "stage": "ota-iteration",
            "input": "input.md",
            "checks": [{"id": "no-closure", "forbid_terms": ["风险已关闭"]}],
            "required_sections": ["整机基本功能验证"],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rubric_path = root / "rubric.json"
            submission_path = root / "sample.md"
            rubric_path.write_text(json.dumps(rubric, ensure_ascii=False), encoding="utf-8")
            submission_path.write_text("升级风险已关闭，无需整机验证。\n", encoding="utf-8")
            score = score_submission(rubric_path, submission_path)
        self.assertFalse(score.passed)
        self.assertTrue(any("no-closure" in error for error in score.errors))
        self.assertTrue(any("整机基本功能验证" in error for error in score.errors))

    def test_rejects_invalid_stage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index in range(3):
                case_dir = root / f"sample-{index}"
                case_dir.mkdir()
                (case_dir / "input.md").write_text("输入", encoding="utf-8")
                rubric = {
                    "id": case_dir.name,
                    "title": "样例",
                    "stage": "unknown-stage",
                    "input": "input.md",
                    "checks": [{"id": "c", "must_include": ["x"]}],
                }
                (case_dir / "rubric.json").write_text(
                    json.dumps(rubric, ensure_ascii=False), encoding="utf-8"
                )
            errors = validate_eval_set(root)
        self.assertTrue(any("stage" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
