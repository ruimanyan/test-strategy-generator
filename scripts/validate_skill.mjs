#!/usr/bin/env node

import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const skillRoot = resolve(
  process.argv[2] ?? dirname(dirname(fileURLToPath(import.meta.url))),
);
const skillFile = resolve(skillRoot, "SKILL.md");

if (!existsSync(skillFile)) {
  throw new Error(`未找到 SKILL.md: ${skillFile}`);
}

const content = readFileSync(skillFile, "utf8");
const frontmatter = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
if (!frontmatter) {
  throw new Error("SKILL.md 缺少 YAML frontmatter");
}

const name = frontmatter[1].match(/^name:\s*["']?([a-z0-9-]+)["']?\s*$/m)?.[1];
const description = frontmatter[1].match(/^description:\s*(.+)$/m)?.[1]?.trim();
if (!name) {
  throw new Error("frontmatter 缺少有效的 name");
}
if (!description) {
  throw new Error("frontmatter 缺少 description");
}
if (content.includes("[TODO:")) {
  throw new Error("SKILL.md 仍包含 TODO 占位符");
}

const links = [...content.matchAll(/\]\(([^)\s]+)\)/g)]
  .map((match) => match[1])
  .filter(
    (link) =>
      !/^(https?:|mailto:|#)/i.test(link) &&
      !link.startsWith("<"),
  );

for (const link of links) {
  const localPath = resolve(skillRoot, link.split("#")[0]);
  if (!existsSync(localPath)) {
    throw new Error(`SKILL.md 链接不存在: ${link}`);
  }
}

const requiredFiles = [
  "README.md",
  "LICENSE",
  "scripts/strategy_kit.mjs",
  "schemas/strategy-context.schema.json",
  "examples/strategy-context.example.json",
  "examples/test-strategy-template.md",
];
for (const file of requiredFiles) {
  if (!existsSync(resolve(skillRoot, file))) {
    throw new Error(`缺少必需文件: ${file}`);
  }
}

process.stdout.write(`Skill '${name}' 校验通过\n`);

