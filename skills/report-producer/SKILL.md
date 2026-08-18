---
name: report-producer
description: Use when completed customer inquiry and public-research data must become standardized individual or merged PDF reports, including external-sales and privacy-redacted supply-chain editions, or when another workflow needs a replaceable report-production stage.
---

# Report Producer

## Overview

将已经完成的客户邮件、需求分析和公开背调 JSON，转换为统一版式、双受众、可审计的 PDF 报告包。本 Skill 只负责报告制作，不读取邮箱、不判断邮件类别、不开展客户背调、不回写标签。

## Required references

开始前完整阅读：

- `references/input-contract.md`：输入字段、隐私边界和调用方式。
- `references/report-layout.md`：固定版式、双版本差异和验收门槛。

生成或修改 PDF 时，**REQUIRED SUB-SKILL:** Use `pdf:pdf` to render and inspect the output.

运行环境需安装 `requirements.txt` 中的 `reportlab` 与 `pypdf`；中文字体默认从 Windows 系统字体中解析，也可通过 `--font`显式指定。

## Workflow

1. 把每个有效主客户的已核验数据整理成输入契约；输入顺序就是合并报告顺序。生成前从专业技术、项目执行和采购推进角度补充 `customer_questions`，只询问邮件和背调尚未回答、且会影响方案或成交推进的关键信息。
2. 私有输入不得放入公开示例、日志或共享压缩包。缺少必填字段时停止生成，列出缺失字段，不得虚构。
3. 使用统一入口一次生成外销员版、供应链版、两套单客户 PDF、两套合并 PDF和审计清单：

```powershell
python -X utf8 scripts/produce_reports.py `
  --input D:\path\customers.json `
  --output-dir D:\path\reports `
  --run-id 20260814-1100
```

4. 立即执行独立校验：

```powershell
python -X utf8 scripts/validate_report_package.py `
  --input D:\path\customers.json `
  --manifest D:\path\reports\report_package_manifest.json
```

5. 渲染检查至少一份外销员版、一份供应链版以及两份合并报告的首尾衔接。版式变化时检查所有页面。
6. 只有校验输出 `REPORT_PACKAGE_VALID=PASS`，且视觉检查无溢出、乱码、空白页或敏感信息时，才报告完成。

## Output contract

- 每个客户保留一份外销员 PDF和一份供应链 PDF。
- 每个受众各保留一份按输入顺序拼接的合并 PDF；只有一个客户也生成单来源合并报告。
- 零客户时不生成空白合并 PDF。
- `report_package_manifest.json`记录客户数、稳定 `mail_id` 顺序、文件路径、页数、SHA-256和隐私检查结果。
- 默认不覆盖已有报告包；明确重做时使用 `--overwrite`。

## Common failures

| 现象 | 处理 |
|---|---|
| 外销员版出现邮箱 | 修正输入/渲染脱敏后重做，禁止交付 |
| 供应链版出现联系人、完整公司名、电话、邮箱、网址或注册号 | 重新派生脱敏数据并校验，禁止手工遮盖 PDF |
| 合并顺序错误 | 调整输入 JSON 顺序后重新生成，不修改客户分级 |
| PDF 与私有研究结论不一致 | 修正上游数据；报告器不得补写未经核验事实 |
| 已有同名报告包 | 使用新目录/新版本号；只有确认重做时才加 `--overwrite` |
