"""
行业投资调研 - 结构化数据获取脚本

三层数据获取架构：
  L1: AKShare API（结构化，最高精度）
  L2: 东方财富/蛋卷 JSON API（web_fetch 可调用，半结构化）
  L3: web_search（仅用于非结构化信息发现）

使用方式：
  python3 scripts/fetch_data.py --task etf_realtime --keywords "创新药"
  python3 scripts/fetch_data.py --task index_valuation --index "中证500"
  python3 scripts/fetch_data.py --task etf_detail --codes "159992,515120,513120"
  python3 scripts/fetch_data.py --task check_env

依赖：pip3 install --user akshare openpyxl
"""

import argparse
import json
import sys
import importlib
from datetime import datetime, timedelta


def check_env():
    """检查数据获取环境的可用性"""
    results = {}

    # 检查 akshare
    try:
        import akshare as ak
        ver = ak.__version__
        results["akshare"] = {"status": "ok", "version": ver}
    except ImportError:
        results["akshare"] = {"status": "missing", "fix": "pip3 install --user akshare"}

    # 检查 openpyxl
    try:
        import openpyxl
        results["openpyxl"] = {"status": "ok", "version": openpyxl.__version__}
    except ImportError:
        results["openpyxl"] = {"status": "missing", "fix": "pip3 install --user openpyxl"}

    # 检查 pandas
    try:
        import pandas as pd
        results["pandas"] = {"status": "ok", "version": pd.__version__}
    except ImportError:
        results["pandas"] = {"status": "missing", "fix": "随 akshare 自动安装"}

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return results


def fetch_etf_realtime(keywords=None):
    """
    L1: 获取全市场 ETF 实时行情数据（AKShare fund_etf_spot_em）

    返回所有 ETF 的实时行情，调用方可按关键词过滤。
    字段包含：最新价、涨跌幅、成交量额、IOPV估值、折价率、份额、市值等。
    """
    import akshare as ak
    import pandas as pd

    print("正在获取全市场ETF实时行情...", file=sys.stderr)
    df = ak.fund_etf_spot_em()

    if keywords:
        # 按名称或代码过滤
        mask = pd.Series([False] * len(df))
        for kw in keywords.split(","):
            kw = kw.strip()
            mask |= df["名称"].str.contains(kw, na=False)
            mask |= df["代码"].str.contains(kw, na=False)
        df = df[mask]

    if df.empty:
        print(json.dumps({"error": f"未找到匹配 '{keywords}' 的ETF"}, ensure_ascii=False))
        return

    # 选取关键列
    key_cols = ["代码", "名称", "最新价", "涨跌幅", "成交量", "成交额",
                "开盘价", "最高价", "最低价", "昨收"]
    # 动态选取存在的列
    available_cols = [c for c in key_cols if c in df.columns]
    result = df[available_cols].to_dict(orient="records")

    output = {
        "task": "etf_realtime",
        "count": len(result),
        "data_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source": "AKShare fund_etf_spot_em (东方财富)",
        "data": result
    }
    print(json.dumps(output, ensure_ascii=False, indent=2, default=str))


def fetch_etf_detail(codes):
    """
    L1: 获取指定 ETF 的历史净值数据（AKShare fund_etf_fund_info_em）

    返回指定 ETF 代码的最近 N 天净值、累计净值、日增长率。
    """
    import akshare as ak

    results = {}
    for code in codes.split(","):
        code = code.strip()
        try:
            print(f"正在获取 {code} 净值数据...", file=sys.stderr)
            # 获取最近30天净值
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=60)).strftime("%Y%m%d")
            df = ak.fund_etf_fund_info_em(fund=code, start_date=start_date, end_date=end_date)
            if df.empty:
                results[code] = {"error": "无数据"}
                continue

            # 计算区间涨跌幅
            records = df.to_dict(orient="records")
            latest = records[0] if len(records) > 0 else None
            earliest = records[-1] if len(records) > 0 else None

            summary = {
                "code": code,
                "latest_nav": latest,
                "data_points": len(records),
                "date_range": f"{earliest.get('净值日期', '')} ~ {latest.get('净值日期', '')}" if earliest and latest else "",
                "recent_data": records[:5]  # 最近5天
            }
            results[code] = summary
        except Exception as e:
            results[code] = {"error": str(e)}

    output = {
        "task": "etf_detail",
        "source": "AKShare fund_etf_fund_info_em (东方财富)",
        "data": results
    }
    print(json.dumps(output, ensure_ascii=False, indent=2, default=str))


def fetch_index_valuation(index_name):
    """
    L1: 获取指数历史估值数据（AKShare stock_index_pe_lg）

    返回指数的历史 PE 序列，可用于计算分位数。
    注意：此接口来源为乐咕乐股，覆盖的指数有限。
    """
    import akshare as ak
    import pandas as pd

    print(f"正在获取 '{index_name}' 估值数据...", file=sys.stderr)

    try:
        df = ak.stock_index_pe_lg(symbol=index_name)
    except Exception as e:
        # 尝试列出可用指数
        print(json.dumps({
            "error": f"获取 '{index_name}' 估值失败: {str(e)}",
            "hint": "可用指数名称可能不同，尝试用标准名称如'沪深300'、'中证500'等"
        }, ensure_ascii=False, indent=2))
        return

    if df.empty:
        print(json.dumps({"error": f"'{index_name}' 无估值数据"}, ensure_ascii=False))
        return

    # 计算分位数
    latest_pe = df.iloc[-1] if len(df) > 0 else None
    pe_col = None
    for col in df.columns:
        if "滚动" in str(col) or "PE" in str(col).upper():
            pe_col = col
            break

    percentile_info = {}
    if pe_col:
        pe_series = pd.to_numeric(df[pe_col], errors="coerce").dropna()
        if len(pe_series) > 0:
            current_val = pe_series.iloc[-1]
            # 3年分位
            three_year_ago = datetime.now() - timedelta(days=3*365)
            date_col = df.columns[0]  # 通常第一列是日期
            try:
                df[date_col] = pd.to_datetime(df[date_col])
                mask_3y = df[date_col] >= three_year_ago
                pe_3y = pd.to_numeric(df.loc[mask_3y, pe_col], errors="coerce").dropna()
                if len(pe_3y) > 0:
                    pct_3y = (pe_3y < current_val).sum() / len(pe_3y)
                    percentile_info["3年分位"] = round(pct_3y * 100, 2)
                    percentile_info["3年数据点数"] = len(pe_3y)
            except Exception:
                pass

            # 5年分位
            five_year_ago = datetime.now() - timedelta(days=5*365)
            try:
                mask_5y = df[date_col] >= five_year_ago
                pe_5y = pd.to_numeric(df.loc[mask_5y, pe_col], errors="coerce").dropna()
                if len(pe_5y) > 0:
                    pct_5y = (pe_5y < current_val).sum() / len(pe_5y)
                    percentile_info["5年分位"] = round(pct_5y * 100, 2)
                    percentile_info["5年数据点数"] = len(pe_5y)
            except Exception:
                pass

            # 全历史分位
            pct_all = (pe_series < current_val).sum() / len(pe_series)
            percentile_info["全历史分位"] = round(pct_all * 100, 2)
            percentile_info["全历史数据点数"] = len(pe_series)

    output = {
        "task": "index_valuation",
        "index_name": index_name,
        "source": "AKShare stock_index_pe_lg (乐咕乐股)",
        "total_data_points": len(df),
        "columns": list(df.columns),
        "latest": df.iloc[-1].to_dict() if len(df) > 0 else None,
        "date_range": f"{df.iloc[0][df.columns[0]]} ~ {df.iloc[-1][df.columns[0]]}" if len(df) > 0 else "",
        "percentile": percentile_info,
        "recent_10": df.tail(10).to_dict(orient="records")
    }
    print(json.dumps(output, ensure_ascii=False, indent=2, default=str))


def list_available_functions(pattern=None):
    """列出 AKShare 中可用的函数名，按模式过滤"""
    import akshare as ak

    all_funcs = [f for f in dir(ak) if not f.startswith("_")]
    if pattern:
        all_funcs = [f for f in all_funcs if pattern.lower() in f.lower()]

    output = {
        "task": "list_functions",
        "pattern": pattern,
        "count": len(all_funcs),
        "functions": all_funcs
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


# ============ L2: 东方财富/蛋卷 JSON API URL 生成器 ============
# 这些 URL 由 SKILL.md 指导 agent 通过 web_fetch 调用

def print_l2_urls(codes=None):
    """
    L2: 生成东方财富/蛋卷 API 的 URL 列表，供 web_fetch 调用

    这些 URL 不需要认证，可以直接 web_fetch 获取 JSON 数据。
    """
    urls = {}

    # 蛋卷基金估值 API（指数估值分位，全量）
    urls["蛋卷估值API"] = {
        "url": "https://danjuanfunds.com/djapi/index_eva/dj",
        "description": "全量指数估值数据（PE/PB/百分位/ROE/股息率），JSON格式",
        "fields": "pe, pb, roe, yeild(股息率), eva_type(low/mid/high), percentage(百分位)",
        "update_freq": "每日收盘后更新"
    }

    if codes:
        for code in codes.split(","):
            code = code.strip()
            # 天天基金详情（含持仓、历史净值、收益率）
            urls[f"天天基金详情_{code}"] = {
                "url": f"https://fund.eastmoney.com/pingzhongdata/{code}.js",
                "description": f"基金 {code} 完整详情（持仓/近期收益率/历史净值曲线）",
                "note": "返回 JS 变量赋值格式，需解析"
            }
            # 天天基金实时估值
            urls[f"天天基金实时估值_{code}"] = {
                "url": f"https://fundgz.1234567.com.cn/js/{code}.js",
                "description": f"基金 {code} 实时估值（交易时段分钟级更新）",
                "note": "中文字段可能乱码(GBK)，数值字段正常"
            }
            # 东方财富K线数据（近期日K）
            # secid: 0.=深圳, 1.=上海, 116.=港股
            prefix = "0" if code.startswith("1") else "1"
            urls[f"东财K线_{code}"] = {
                "url": f"https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={prefix}.{code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57&klt=101&fqt=0&beg=0&end=20500101&lmt=30",
                "description": f"ETF {code} 最近30个交易日K线（OHLCV）",
                "note": "标准JSON，无需认证"
            }

    output = {
        "task": "l2_urls",
        "urls": urls
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="行业投研数据获取工具")
    parser.add_argument("--task", required=True,
                       choices=["check_env", "etf_realtime", "etf_detail",
                               "index_valuation", "list_functions", "l2_urls"],
                       help="执行的任务类型")
    parser.add_argument("--keywords", help="ETF过滤关键词（逗号分隔）")
    parser.add_argument("--codes", help="ETF/基金代码（逗号分隔）")
    parser.add_argument("--index", help="指数名称")
    parser.add_argument("--pattern", help="函数名匹配模式")

    args = parser.parse_args()

    if args.task == "check_env":
        check_env()
    elif args.task == "etf_realtime":
        fetch_etf_realtime(args.keywords)
    elif args.task == "etf_detail":
        fetch_etf_detail(args.codes or "")
    elif args.task == "index_valuation":
        fetch_index_valuation(args.index or "")
    elif args.task == "list_functions":
        list_available_functions(args.pattern)
    elif args.task == "l2_urls":
        print_l2_urls(args.codes)


if __name__ == "__main__":
    main()
