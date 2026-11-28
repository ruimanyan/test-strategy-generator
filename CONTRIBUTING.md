# Contributing

## 修改原则

- 保持 `SKILL.md` 为主要决策入口，详细领域资料放入 `references/`。
- 新规则应解决实际测试决策问题，不要把通用测试知识重复堆入技能。
- 修改策略字段时，同时更新 Schema、示例、模板、生成脚本和测试。
- 涉及风险优先级时，保持 `受影响规模 U × 影响程度 I × 触发概率 P` 的语义一致。
- 不添加虚构的测试结果、认证结论、用户数据或来源链接。

## 本地检查

需要 Python 3.10 或更高版本。

```bash
python scripts/validate_skill.py .
python -m unittest discover -s tests -p "test_*.py" -v
python scripts/strategy_kit.py generate \
  --input examples/strategy-context.example.json \
  --output examples/test-strategy.example.md
```

提交前确认：

- `SKILL.md` 的本地链接有效。
- 示例 JSON 有效，生成脚本返回成功。
- 测试通过并更新 `CHANGELOG.md`。
- 不提交令牌、账号凭据、现场敏感数据或机器专属配置。

