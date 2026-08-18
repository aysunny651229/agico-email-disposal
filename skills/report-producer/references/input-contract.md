# 输入契约

## 接受的 JSON 形态

统一入口接受以下任一形态：

1. 单个客户对象；
2. 客户对象数组；
3. `{"customers": [...]}`。

数组顺序是外销跟进推荐顺序，也是两份合并报告的固定拼接顺序。每个 `mail_id` 必须非空且全批次唯一。

## 必填字段

每个客户必须提供：

| 字段 | 类型 | 说明 |
|---|---|---|
| `mail_id` | string | 邮件稳定 ID，也是审计主键 |
| `customer_name` | string | 客户/联系人姓名；供应链版会删除 |
| `company_name` | string | 完整公司名；供应链版会替换为缩写 |
| `project_name` | string | 询盘项目名称 |
| `received_at` | string | 含时区的收件时间 |
| `grade` | string | `AA`、`A`、`B`或`C` |
| `country` | string | 客户留资优先的国家 |
| `products` | array | 需求产品列表 |
| `email_body` | string | 原始邮件正文；渲染器仅展示留言内容 |
| `email_translation_cn` | string | 完整中文译文 |
| `research_summary` | string | 经公开证据核验的背调摘要 |
| `company_profile` | object | 公司基础信息；未知值用“待确认” |
| `evidence` | array | 公开来源列表 |
| `risk_notes` | array | 风险点 |
| `follow_up` | array | 下一步行动 |

`evidence`中的每项必须包含 `title`、HTTP(S) `url`、`claim`、`accessed_at`和`reliability`。

## 推荐字段

为减少历史字段回退，推荐同时提供：

- `report_no`、`customer_no`、`inquiry_date`、`grade_score`；
- `demand_summary`、`demand_points`、`demand_keywords`、`ai_reply_suggestion`、`customer_questions`；
- `business_scope`、`operating_evidence`、`management_team`、`regional_value`；
- `cooperation_recommendation`及更细的评分维度。

`company_positioning`、`business_scope`等 Part 2 字段优先使用“每项一个完整事实”的短字符串数组。若只能提供长文本，应先按标点提炼为完整短句；不要预先按固定字数插入换行。

`customer_questions`使用短字符串数组，通常保留3–4个优先级最高的问题。AI必须结合具体询盘类型生成，且只询问现有邮件和背调未明确的信息：

- 生产线/EPC：原料及工艺条件、目标产能和产品指标、公用工程与项目地点、供货边界和投产计划；
- 备品备件：原设备厂家与型号、零件号或图纸、材质尺寸和数量、故障情况与交期；
- 技改项目：现有系统参数、瓶颈和目标、现场接口、停机窗口与验收标准；
- 泛设备需求：最终业主、使用场景、关键技术参数、采购阶段和交付计划。

不得重复客户已经回答的问题，不得为了凑数量询问无关内容。历史数据缺少该字段时，渲染器按产品/项目类型提供保守的专业问题模板。

缺少推荐字段时允许确定性回退；不得因此虚构员工数、收入、产品、客户、项目或管理人员。

## 隐私边界

- 原始 JSON 是私有资料，不随 Skill 或报告包分享。
- 外销员版允许显示公司、联系人和研究事实，但不得显示任何客户邮箱地址。
- 供应链版删除联系人、邮箱、电话、完整公司名、完整地址、网址和注册识别信息；公司名使用前三个英文单词首字母缩写。
- 脱敏字段直接删除，不显示空值、`--`或“已脱敏”。
