# industry-investment-research

行业投资机会深度调研分析 CatPaw Skill。

## 简介

买方视角的行业投资调研工具，覆盖 A 股、港股、美股及跨境 ETF/基金产品。核心能力包括：

- 结构化数据获取（AKShare API + 免认证 JSON API，四层降级架构）
- 多空对等论证（硬性要求搜索反面观点）
- 估值定位分析（PE/PB 历史分位交叉验证）
- 催化剂日历与风险提示
- 事实与观点严格分离的输出规范

## 文件结构

```
├── SKILL.md                      # Skill 主文件（执行流程、质量自检）
├── references/
│   ├── filtering.md              # 信息筛选标准
│   ├── output-template.md        # 报告输出模板
│   ├── search-strategy.md        # 数据获取与验证策略
│   └── sources.md                # 数据源手册
└── scripts/
    └── fetch_data.py             # 结构化数据获取脚本
```

## 依赖

```bash
pip3 install --user akshare openpyxl
```

## 使用方式

本 Skill 为 [CatPaw](https://catpaw.meituan.com) AI 助手的技能文件，在 CatPaw 中加载后通过自然语言触发，例如：

- "帮我分析创新药行业的投资机会"
- "芯片半导体 ETF 值不值得买"
- "现在适合建仓消费板块吗"
