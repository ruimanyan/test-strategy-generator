#!/usr/bin/env python3
"""校验策略 Skill 行为评测集，或给生成结果做启发式评分。

用法：
    python scripts/check_strategy_evals.py                 # 校验评测集
    python scripts/check_strategy_evals.py --submissions results
    python scripts/check_strategy_evals.py --submissions results --json

评分是关键词级快速回归信号，用于发现明显的行为退化，不替代人工对
策略结论、证据边界和放行判据的评审。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES_ROOT = ROOT / "evals" / "cases"
ALLOWED_STAGES = frozenset({"ota-iteration", "initial-release", "narrow-change"})


@dataclass(frozen=True)
class SubmissionScore:
    case_id: str
    matched: tuple[str, ...]
    missed: tuple[str, ...]
    errors: tuple[str, ...]
    passed: bool


def _string_list(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def _normalize(text: str) -> str:
    """统一全半角、大小写与空白，避免写法差异造成误报。"""

    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("毫秒", "ms").replace("秒", "s")
    return re.sub(r"\s+", "", text)


def validate_eval_set(cases_root: Path = DEFAULT_CASES_ROOT) -> list[str]:
    errors: list[str] = []
    if not cases_root.is_dir():
        return [f"评测目录不存在：{cases_root}"]

    case_dirs = sorted(path for path in cases_root.iterdir() if path.is_dir())
    if len(case_dirs) < 3:
        errors.append("评测集至少需要 3 个案例")

    seen_ids: set[str] = set()
    for case_dir in case_dirs:
        rubric_path = case_dir / "rubric.json"
        if not rubric_path.is_file():
            errors.append(f"{case_dir.name}: 缺少 rubric.json")
            continue
        try:
            rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"{case_dir.name}: rubric.json 无法解析，{exc}")
            continue

        case_id = rubric.get("id")
        if not isinstance(case_id, str) or not case_id:
            errors.append(f"{case_dir.name}: rubric.id 缺失")
        elif case_id != case_dir.name:
            errors.append(f"{case_dir.name}: rubric.id 必须与目录名一致")
        elif case_id in seen_ids:
            errors.append(f"{case_dir.name}: rubric.id 重复")
        else:
            seen_ids.add(case_id)

        if not isinstance(rubric.get("title"), str) or not rubric["title"].strip():
            errors.append(f"{case_dir.name}: rubric.title 缺失")
        if rubric.get("stage") not in ALLOWED_STAGES:
            errors.append(
                f"{case_dir.name}: stage 必须是 {'、'.join(sorted(ALLOWED_STAGES))}"
            )

        input_name = rubric.get("input")
        if not isinstance(input_name, str) or not input_name:
            errors.append(f"{case_dir.name}: rubric.input 缺失")
        elif not (case_dir / input_name).is_file():
            errors.append(f"{case_dir.name}: 输入文件不存在 {input_name}")

        required_sections = rubric.get("required_sections", [])
        if not _string_list(required_sections):
            errors.append(f"{case_dir.name}: required_sections 必须是字符串数组")

        checks = rubric.get("checks")
        if not isinstance(checks, list) or not checks:
            errors.append(f"{case_dir.name}: checks 必须是非空数组")
            checks = []
        check_ids: set[str] = set()
        for index, check in enumerate(checks, 1):
            prefix = f"{case_dir.name}.checks[{index}]"
            if not isinstance(check, dict):
                errors.append(f"{prefix}: 必须是对象")
                continue
            check_id = check.get("id")
            if not isinstance(check_id, str) or not check_id:
                errors.append(f"{prefix}: id 缺失")
            elif check_id in check_ids:
                errors.append(f"{prefix}: id 重复")
            else:
                check_ids.add(check_id)
            must_include = check.get("must_include", [])
            forbid_terms = check.get("forbid_terms", [])
            if not _string_list(must_include):
                errors.append(f"{prefix}: must_include 必须是字符串数组")
            if not _string_list(forbid_terms):
                errors.append(f"{prefix}: forbid_terms 必须是字符串数组")
            if not must_include and not forbid_terms and not required_sections:
                errors.append(f"{prefix}: 至少需要一项检查条件")
    return errors


def score_submission(rubric_path: Path, submission_path: Path) -> SubmissionScore:
    rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
    text = _normalize(submission_path.read_text(encoding="utf-8-sig"))
    errors: list[str] = []
    matched: list[str] = []
    missed: list[str] = []

    for check in rubric["checks"]:
        missing = [
            term for term in check.get("must_include", []) if _normalize(term) not in text
        ]
        forbidden = [
            term for term in check.get("forbid_terms", []) if _normalize(term) in text
        ]
        if missing or forbidden:
            missed.append(check["id"])
            parts = []
            if missing:
                parts.append(f"缺少 {'、'.join(missing)}")
            if forbidden:
                parts.append(f"不应出现 {'、'.join(forbidden)}")
            errors.append(f"{check['id']}：{'；'.join(parts)}")
        else:
            matched.append(check["id"])

    for section in rubric.get("required_sections", []):
        if _normalize(section) not in text:
            errors.append(f"缺少必要内容：{section}")

    return SubmissionScore(
        case_id=rubric["id"],
        matched=tuple(matched),
        missed=tuple(missed),
        errors=tuple(dict.fromkeys(errors)),
        passed=not errors,
    )


def evaluate_submissions(
    cases_root: Path, submissions_root: Path
) -> tuple[list[SubmissionScore], list[str]]:
    errors = validate_eval_set(cases_root)
    scores: list[SubmissionScore] = []
    if errors:
        return scores, errors
    for case_dir in sorted(path for path in cases_root.iterdir() if path.is_dir()):
        rubric_path = case_dir / "rubric.json"
        rubric = json.loads(rubric_path.read_text(encoding="utf-8"))
        submission = submissions_root / f"{rubric['id']}.md"
        if not submission.is_file():
            errors.append(f"{rubric['id']}: 缺少提交文件 {submission.name}")
            continue
        scores.append(score_submission(rubric_path, submission))
    return scores, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验策略 Skill 评测集或给生成结果评分。")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_ROOT, help="评测案例目录")
    parser.add_argument("--submissions", type=Path, help="生成结果目录；文件名为 <case-id>.md")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    arguments = parser.parse_args()

    if arguments.submissions:
        scores, errors = evaluate_submissions(arguments.cases, arguments.submissions)
        failed = bool(errors or any(not score.passed for score in scores))
        if arguments.json:
            print(
                json.dumps(
                    {
                        "ok": not failed,
                        "errors": errors,
                        "scores": [
                            {
                                "case_id": score.case_id,
                                "passed": score.passed,
                                "matched": score.matched,
                                "missed": score.missed,
                                "errors": score.errors,
                            }
                            for score in scores
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            for score in scores:
                print(f"{score.case_id}: {'通过' if score.passed else '失败'}")
                for error in score.errors:
                    print(f"  错误：{error}")
            for error in errors:
                print(f"错误：{error}", file=sys.stderr)
        return 1 if failed else 0

    errors = validate_eval_set(arguments.cases)
    count = len(list(arguments.cases.glob("*/rubric.json")))
    if arguments.json:
        print(
            json.dumps(
                {"ok": not errors, "case_count": count, "errors": errors},
                ensure_ascii=False,
                indent=2,
            )
        )
    elif errors:
        for error in errors:
            print(f"错误：{error}", file=sys.stderr)
    else:
        print(f"评测集校验通过，共 {count} 个案例。")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
