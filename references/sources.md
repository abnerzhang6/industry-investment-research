# 数据获取手册

## 核心设计原则

**结构化数据走 API，非结构化信息走搜索，两者不混用。**

过去的问题是把 web_search 同时用于获取结构化数据（估值、净值、涨跌幅）和非结构化信息（研报观点、政策分析）。结构化数据通过搜索获取，精度、时效性和覆盖率全部打折。解决方案是分层：用程序化 API 获取结构化数据，web_search 只用于搜索观点和叙事。

## 四层数据获取架构

### L1: 程序化 API（结构化数据首选）

通过 `scripts/fetch_data.py` 调用，返回 JSON 格式结构化数据。

#### 1.1 ETF 实时行情（AKShare `fund_etf_spot_em`）

```bash
python3 scripts/fetch_data.py --task etf_realtime --keywords "创新药"
```

**返回数据**：全市场 ETF 的最新价、涨跌幅、成交量额、开盘价、最高价、最低价、昨收等 37 个字段。按关键词过滤后返回匹配的 ETF 列表。

**数据精度**：交易时段分钟级延迟，收盘后 T+0 更新。
**覆盖范围**：全市场 1500+ 只 ETF。
**可靠性**：数据源为东方财富实时行情接口，经 AKShare 封装，生产级可靠性。

**注意事项**：
- 首次调用耗时约 15-20 秒（需遍历全市场数据）
- 如未安装 AKShare，先执行 `pip3 install --user akshare`
- AKShare 的函数名可能随版本更新变化。脚本内已锁定经过验证的函数名，但如果报错，用 `--task list_functions --pattern "fund_etf"` 查找当前版本的可用函数

#### 1.2 ETF 历史净值（AKShare `fund_etf_fund_info_em`）

```bash
python3 scripts/fetch_data.py --task etf_detail --codes "159992,515120,513120"
```

**返回数据**：指定 ETF 最近 60 天的逐日净值、累计净值、日增长率。
**用途**：计算精确的近 1 月/3 月/6 月涨跌幅，而非依赖文章中转述的数字。

#### 1.3 指数历史 PE（AKShare `stock_index_pe_lg`）

```bash
python3 scripts/fetch_data.py --task index_valuation --index "中证500"
```

**返回数据**：指数的历史 PE 序列（可能覆盖数年），脚本自动计算 3 年、5 年、全历史分位数。
**数据源**：乐咕乐股（legulegu.com）。
**局限**：覆盖的指数有限，创新药相关的专题指数可能不在其中。如果查询失败，降级到 L2 蛋卷估值 API。

#### 1.4 可用函数探索

```bash
python3 scripts/fetch_data.py --task list_functions --pattern "fund"
python3 scripts/fetch_data.py --task list_functions --pattern "index"
python3 scripts/fetch_data.py --task list_functions --pattern "valuation"
```

AKShare 有 3000+ 个数据接口。当标准接口不满足需求时（例如需要港股指数估值），用此命令探索是否有其他可用接口，然后在 Python 中直接调用。

### L2: 免认证 JSON API（web_fetch 直接调用）

这些 URL 不需要认证，agent 可以通过 `web_fetch` 直接获取结构化数据。用 `scripts/fetch_data.py --task l2_urls --codes "159992,513120"` 生成完整 URL 列表。

#### 2.1 蛋卷基金指数估值 API（最重要的 L2 数据源）

```
URL: https://danjuanfunds.com/djapi/index_eva/dj
```

**返回数据**：数十个主流指数的 PE、PB、ROE、股息率、估值分位百分位、估值状态（low/mid/high）。
**更新频率**：每日收盘后更新。
**优势**：直接返回计算好的百分位数和估值判断，无需自行计算。格式为标准 JSON。
**用途**：作为 L1 指数估值接口的补充和交叉验证来源。如果 L1 的 `stock_index_pe_lg` 不覆盖目标指数，蛋卷 API 可能覆盖。

#### 2.2 天天基金详情 API

```
URL: https://fund.eastmoney.com/pingzhongdata/{基金代码}.js
示例: https://fund.eastmoney.com/pingzhongdata/159992.js
```

**返回数据**：基金的完整详情数据，包含持仓明细、近 1/3/6 月/1 年/3 年收益率、仓位测算、完整历史净值曲线。
**格式**：JavaScript 变量赋值格式（如 `var fS_name = "创新药ETF银华"`），需要正则解析。
**优势**：数据非常完整，是天天基金网页面的底层数据源。

#### 2.3 天天基金实时估值 API

```
URL: https://fundgz.1234567.com.cn/js/{基金代码}.js
示例: https://fundgz.1234567.com.cn/js/159992.js
```

**返回数据**：JSONP 回调格式，包含单位净值(dwjz)、估计净值(gsz)、估计涨幅(gszzl)、估值时间(gztime)。
**更新频率**：交易时段分钟级更新。
**注意**：基金名称字段为 GBK 编码，web_fetch 可能返回乱码。数值字段不受影响，可正常使用。

#### 2.4 东方财富 K 线 API

```
URL: https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={前缀}.{代码}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57&klt=101&fqt=0&beg=0&end=20500101&lmt=30
```

前缀规则：深圳 ETF（代码以 1 开头）用 `0`，上海 ETF（代码以 5 开头）用 `1`。
**返回数据**：标准 JSON，包含 OHLCV（开高低收量）日 K 线数据。
**优势**：格式规整、无需认证、响应快速，适合获取精确的近期走势数据。

### L3: 搜索发现（非结构化信息）

web_search **只用于**以下场景：

- 券商研报的核心观点和数据（而非估值/涨跌幅等结构化数字）
- 基金经理访谈和独立分析师观点
- 政策文件、监管动态、行业新闻
- 催化剂事件的日期和内容
- 风险因素和利空信息
- 产业基本面（BD 交易、临床数据、审批进展）

换言之，web_search 获取的是**叙事和判断**，而非**数字和事实**。数字和事实应通过 L1/L2 获取后，再用 web_search 搜索到的叙事来补充解读。

### L4: 浏览器自动化（最终兜底）

使用 `catdesk-browser` skill。仅在以下两个条件**同时满足**时使用：

1. L1/L2/L3 均无法获取目标数据（例如数据只存在于需要 JS 渲染的图表中、或需要登录才能查看）
2. 该数据对调研结论有关键影响（如果缺失不影响核心判断，则在报告中标注"未获取"即可，不必动用 browser）

典型场景：理杏仁的付费数据（登录后可见的详细历史估值）、东方财富的行业资金流向热力图、需要交互才能展开的折叠面板内容。

## 数据类型与推荐获取路径

| 数据类型 | 首选(L1) | 次选(L2) | 降级(L3) | 兜底(L4) |
|----------|---------|---------|---------|---------|
| ETF 实时行情/涨跌幅 | AKShare `fund_etf_spot_em` | 东财 K 线 API | web_search 财经新闻 | — |
| ETF 历史净值 | AKShare `fund_etf_fund_info_em` | 天天基金详情 API | web_search | — |
| ETF 持仓/成分股 | — | 天天基金详情 API | web_search 季报数据 | browser 抓取 |
| ETF 规模/份额 | AKShare（部分字段） | — | web_search Wind 数据引用 | — |
| 指数估值(PE/PB) | AKShare `stock_index_pe_lg` | 蛋卷估值 API | web_search 理杏仁/东财 | browser 理杏仁 |
| 估值历史分位 | AKShare（脚本自算） | 蛋卷 API（直接提供） | web_search | browser |
| 研报观点/数据 | — | — | web_search fxbaogao.com | — |
| 政策/新闻/催化剂 | — | — | web_search | — |
| 基金经理观点 | — | — | web_search 访谈 | — |
| 反面论证/风险 | — | — | web_search（专门搜索） | — |

## 数据新鲜度强制校验规则

在报告中使用任何数字之前，必须检查其时效性：

| 数据类型 | 最大允许滞后 | 超过时处理 |
|----------|------------|-----------|
| 实时行情（最新价/涨跌幅） | 当日 | 重新获取或标注"T-N 数据" |
| 净值数据 | T+1 | 正常，净值本身就是 T+1 |
| 估值分位 | 7 天 | 重新获取；若无法获取最新值，必须在报告中醒目标注数据日期和可能的偏差方向 |
| 基金规模 | 30 天 | 标注口径（季报 vs 估算），说明可能与实际的偏差 |
| 成分股持仓 | 季度 | 标注为"截至 YYYYQN 季报"，说明实际持仓可能已调整 |
| 研报观点 | 90 天 | 超过 90 天的研报观点应标注"可能已过时"，并说明此后发生的重大变化 |

## 数据交叉验证规则

关键数字（会影响投资判断的核心数据）必须至少有两个独立来源确认：

1. **估值分位**：L1 AKShare 自算分位 + L2 蛋卷 API 分位，两者差距超过 10 个百分点则需排查口径差异（时间窗口、加权方式等）
2. **ETF 涨跌幅**：L1 AKShare 实时行情 + L2 东财 K 线 API 或 L2 天天基金详情 API
3. **基金规模**：如果不同来源的规模数据差异超过 20%，在报告中列出所有口径并说明原因

对于无法交叉验证的数据（例如只有单一来源），在报告中标注"单源数据，未经交叉验证"。

## 不可获取的数据

以下数据在当前环境下确认无法获取，在报告中应直接说明而非尝试从文章中"凑"：

- Wind / Choice 终端级别的实时数据和历史数据库
- 完整的港股指数历史估值序列（AKShare 和蛋卷对港股专题指数覆盖有限）
- yfinance 数据（当前网络环境下 Yahoo Finance IP 被封锁）
- 雪球的全文内容（反爬保护，仅可获取搜索摘要）
- ETF 的实时份额和盘中申赎数据（有 1-3 天延迟）
- 投行内部非公开研究
- 融资融券余额与行业关联分析
