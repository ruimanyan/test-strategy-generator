#!/usr/bin/env python3
"""Validate the local structure and relative links of this skill."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def validate(skill_root: Path) -> str:
    skill_file = skill_root / "SKILL.md"
    if not skill_file.exists():
        raise ValueError(f"未找到 SKILL.md: {skill_file}")

    content = skill_file.read_text(encoding="utf-8")
    frontmatter = re.search(r"^---\r?\n(.*?)\r?\n---", content, re.DOTALL)
    if not frontmatter:
        raise ValueError("SKILL.md 缺少 YAML frontmatter")

    name_match = re.search(
        r"^name:\s*[\"']?([a-z0-9-]+)[\"']?\s*$",
        frontmatter.group(1),
        re.MULTILINE,
    )
    description_match = re.search(
        r"^description:\s*(.+)$", frontmatter.group(1), re.MULTILINE
    )
    if not name_match:
        raise ValueError("frontmatter 缺少有效的 name")
    if not description_match:
        raise ValueError("frontmatter 缺少 description")
    if len(description_match.group(1).strip()) > 1024:
        raise ValueError("frontmatter description 超过 1024 字符，请精简触发描述")
    allowed_frontmatter = {"name", "description", "metadata"}
    keys = re.findall(r"^([A-Za-z][\w-]*):", frontmatter.group(1), re.MULTILINE)
    unexpected = set(keys) - allowed_frontmatter
    if unexpected:
        raise ValueError(f"frontmatter 含未声明字段：{', '.join(sorted(unexpected))}")
    if "[TODO:" in content:
        raise ValueError("SKILL.md 仍包含 TODO 占位符")

    checked_files = [skill_file]
    for folder in ("references", "evals"):
        checked_files.extend(sorted((skill_root / folder).glob("*.md")))
    for source in checked_files:
        for link in re.findall(r"\]\(([^)\s]+)\)", source.read_text(encoding="utf-8")):
            if re.match(r"^(https?:|mailto:|#)", link, re.IGNORECASE):
                continue
            if link.startswith("<"):
                continue
            local_path = (source.parent / link.split("#", 1)[0]).resolve()
            if not local_path.exists():
                raise ValueError(
                    f"{source.relative_to(skill_root)} 链接不存在: {link}"
                )

    required_files = [
        "README.md",
        "LICENSE",
        "scripts/strategy_kit.py",
        "schemas/strategy-context.schema.json",
        "examples/strategy-context.example.json",
        "examples/test-strategy-template.md",
    ]
    for relative_path in required_files:
        if not (skill_root / relative_path).exists():
            raise ValueError(f"缺少必需文件: {relative_path}")

    for relative_path in [
        "schemas/strategy-context.schema.json",
        "examples/strategy-context.example.json",
    ]:
        json.loads((skill_root / relative_path).read_text(encoding="utf-8"))

    return name_match.group(1)


def main() -> int:
    skill_root = (
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else Path(__file__).resolve().parents[1]
    )
    try:
        name = validate(skill_root)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"Skill '{name}' 校验通过\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

