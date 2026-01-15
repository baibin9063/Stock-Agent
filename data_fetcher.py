"""
股票数据获取模块
多数据源：Yahoo Chart API + Yahoo Quote Summary + Finnhub + Alpha Vantage
"""
import requests
from datetime import datetime
from typing import Dict, List, Any
import time
import sys

try:
    from config import ALPHA_VANTAGE_API_KEY, FINNHUB_API_KEY
except:
    ALPHA_VANTAGE_API_KEY = ""
    FINNHUB_API_KEY = ""


def safe_print(text: str):
    try:
        print(text)
    except:
        print(text.encode('ascii', 'replace').decode())


def print_progress(current: int, total: int, prefix: str = "", suffix: str = "", width: int = 30):
    try:
        percent = current / total if total > 0 else 0
        filled = int(width * percent)
        bar = "#" * filled + "-" * (width - filled)
        sys.stdout.write(f"\r  {prefix} [{bar}] {current}/{total} {suffix}    ")
        sys.stdout.flush()
        if current == total:
            print()
    except:
        pass


class MultiSourceDataFetcher:
    """多数据源股票获取器"""
    
    def __init__(self, symbols: List[str]):
        self.symbols = symbols
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        })
        self._cache = {}
        self.has_finnhub = bool(FINNHUB_API_KEY)
    
    def _get_yahoo_chart(self, symbol: str) -> Dict:
        """Yahoo Chart API - 获取价格和52周数据（使用历史数据计算昨天涨跌）"""
        result = {"price": {}, "info": {}}
        
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
            params = {"interval": "1d", "range": "5d"}
            resp = self.session.get(url, params=params, timeout=15)
            
            if resp.status_code == 200:
                data = resp.json()
                chart = data.get("chart", {}).get("result", [])
                if chart:
                    meta = chart[0].get("meta", {})
                    
                    # 从历史K线获取昨天的涨跌（更准确）
                    quote = chart[0].get("indicators", {}).get("quote", [{}])[0]
                    closes = quote.get("close", [])
                    
                    # 过滤掉None值
                    valid_closes = [c for c in closes if c is not None]
                    
                    if len(valid_closes) >= 2:
                        # 最后一个是昨天收盘，倒数第二个是前天收盘
                        current = valid_closes[-1]
                        prev = valid_closes[-2]
                        change_pct = (current - prev) / prev * 100 if prev else 0
                        
                        result["price"] = {
                            "current": round(current, 2),
                            "previous_close": round(prev, 2),
                            "change": round(current - prev, 2),
                            "change_percent": round(change_pct, 2),
                            "source": "yahoo_history"
                        }
                    elif valid_closes:
                        current = valid_closes[-1]
                        result["price"] = {
                            "current": round(current, 2),
                            "previous_close": round(current, 2),
                            "change": 0,
                            "change_percent": 0,
                            "source": "yahoo"
                        }
                    
                    result["info"]["52_week_high"] = round(meta.get("fiftyTwoWeekHigh", 0), 2)
                    result["info"]["52_week_low"] = round(meta.get("fiftyTwoWeekLow", 0), 2)
        except:
            pass
        
        return result
    
    def _get_yahoo_quote_summary(self, symbol: str) -> Dict:
        """Yahoo Quote Summary - 获取PE/市值/目标价"""
        result = {"info": {}, "analyst": {}}
        
        # 方法1: 尝试API
        try:
            url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{symbol}"
            params = {"modules": "summaryDetail,financialData,defaultKeyStatistics,price"}
            resp = self.session.get(url, params=params, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                summary = data.get("quoteSummary", {}).get("result", [])
                if summary:
                    s = summary[0]
                    
                    price_data = s.get("price", {})
                    if price_data:
                        result["info"]["market_cap"] = price_data.get("marketCap", {}).get("raw", 0)
                        result["info"]["name"] = price_data.get("shortName", "")
                    
                    sd = s.get("summaryDetail", {})
                    if sd:
                        if sd.get("trailingPE", {}).get("raw"):
                            result["info"]["pe_ratio"] = round(sd["trailingPE"]["raw"], 2)
                        if sd.get("forwardPE", {}).get("raw"):
                            result["info"]["forward_pe"] = round(sd["forwardPE"]["raw"], 2)
                        if sd.get("priceToSalesTrailing12Months", {}).get("raw"):
                            result["info"]["price_to_sales"] = round(sd["priceToSalesTrailing12Months"]["raw"], 2)
                        if sd.get("beta", {}).get("raw"):
                            result["info"]["beta"] = round(sd["beta"]["raw"], 2)
                    
                    fd = s.get("financialData", {})
                    if fd:
                        if fd.get("targetMeanPrice", {}).get("raw"):
                            result["analyst"]["target_mean"] = round(fd["targetMeanPrice"]["raw"], 2)
                        if fd.get("targetHighPrice", {}).get("raw"):
                            result["analyst"]["target_high"] = round(fd["targetHighPrice"]["raw"], 2)
                        if fd.get("recommendationKey"):
                            result["analyst"]["recommendation"] = fd["recommendationKey"]
                        if fd.get("numberOfAnalystOpinions", {}).get("raw"):
                            result["analyst"]["num_analysts"] = fd["numberOfAnalystOpinions"]["raw"]
                    
                    ks = s.get("defaultKeyStatistics", {})
                    if ks:
                        if ks.get("pegRatio", {}).get("raw"):
                            result["info"]["peg_ratio"] = round(ks["pegRatio"]["raw"], 2)
        except:
            pass
        
        # 方法2: 如果API失败，从网页抓取目标价
        if not result["analyst"].get("target_mean"):
            try:
                import re
                url = f"https://finance.yahoo.com/quote/{symbol}"
                resp = self.session.get(url, timeout=10)
                if resp.status_code == 200:
                    html = resp.text
                    # 格式1: JSON格式 "targetMeanPrice":{"raw":339.15}
                    match = re.search(r'"targetMeanPrice":\{"raw":([0-9.]+)', html)
                    if match:
                        result["analyst"]["target_mean"] = round(float(match.group(1)), 2)
                    else:
                        # 格式2: HTML格式 targetMeanPrice" class="...">339.15
                        match = re.search(r'targetMeanPrice"[^>]*>([0-9,.]+)', html)
                        if match:
                            result["analyst"]["target_mean"] = round(float(match.group(1).replace(",", "")), 2)
                    
                    # 目标高价
                    match = re.search(r'"targetHighPrice":\{"raw":([0-9.]+)', html)
                    if not match:
                        match = re.search(r'targetHighPrice"[^>]*>([0-9,.]+)', html)
                    if match:
                        val = match.group(1).replace(",", "") if isinstance(match.group(1), str) else match.group(1)
                        result["analyst"]["target_high"] = round(float(val), 2)
                    
                    # 分析师数量
                    match = re.search(r'"numberOfAnalystOpinions":\{"raw":([0-9]+)', html)
                    if match:
                        result["analyst"]["num_analysts"] = int(match.group(1))
                    
                    # 评级
                    match = re.search(r'"recommendationKey":"([^"]+)"', html)
                    if match:
                        result["analyst"]["recommendation"] = match.group(1)
            except:
                pass
        
        return result
    
    def _get_finnhub_data(self, symbol: str) -> Dict:
        """Finnhub API - 获取实时价格/PE/市值/评级"""
        result = {"price": {}, "info": {}, "analyst": {}}
        
        if not self.has_finnhub:
            return result
        
        try:
            # 1. 实时报价（最准确的价格和涨跌幅）
            url = f"https://finnhub.io/api/v1/quote"
            params = {"symbol": symbol, "token": FINNHUB_API_KEY}
            resp = self.session.get(url, params=params, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                current = data.get("c", 0)
                prev_close = data.get("pc", 0)
                change_pct = data.get("dp", 0)
                
                if current > 0:
                    result["price"] = {
                        "current": round(current, 2),
                        "previous_close": round(prev_close, 2),
                        "change": round(data.get("d", 0), 2),
                        "change_percent": round(change_pct, 2),
                        "high": round(data.get("h", 0), 2),
                        "low": round(data.get("l", 0), 2),
                        "source": "finnhub"
                    }
            
            # 2. 基本指标（PE/PS/市值）
            time.sleep(0.15)
            url = f"https://finnhub.io/api/v1/stock/metric"
            params = {"symbol": symbol, "metric": "all", "token": FINNHUB_API_KEY}
            resp = self.session.get(url, params=params, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                metric = data.get("metric", {})
                
                if metric.get("peBasicExclExtraTTM"):
                    result["info"]["pe_ratio"] = round(metric["peBasicExclExtraTTM"], 2)
                if metric.get("psTTM"):
                    result["info"]["price_to_sales"] = round(metric["psTTM"], 2)
                if metric.get("pbQuarterly"):
                    result["info"]["price_to_book"] = round(metric["pbQuarterly"], 2)
                if metric.get("marketCapitalization"):
                    result["info"]["market_cap"] = metric["marketCapitalization"] * 1e6
                if metric.get("52WeekHigh"):
                    result["info"]["52_week_high"] = round(metric["52WeekHigh"], 2)
                if metric.get("52WeekLow"):
                    result["info"]["52_week_low"] = round(metric["52WeekLow"], 2)
            
            # 3. 评级
            time.sleep(0.15)
            url = f"https://finnhub.io/api/v1/stock/recommendation"
            params = {"symbol": symbol, "token": FINNHUB_API_KEY}
            resp = self.session.get(url, params=params, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                if data and len(data) > 0:
                    latest = data[0]
                    buy = latest.get("buy", 0) + latest.get("strongBuy", 0)
                    hold = latest.get("hold", 0)
                    sell = latest.get("sell", 0) + latest.get("strongSell", 0)
                    total = buy + hold + sell
                    
                    if total > 0:
                        result["analyst"]["num_analysts"] = total
                        if buy > hold and buy > sell:
                            result["analyst"]["recommendation"] = "buy"
                        elif sell > buy and sell > hold:
                            result["analyst"]["recommendation"] = "sell"
                        else:
                            result["analyst"]["recommendation"] = "hold"
        except:
            pass
        
        return result
    
    def _get_av_price(self, symbol: str) -> Dict:
        """Alpha Vantage - 备用价格源"""
        if not ALPHA_VANTAGE_API_KEY:
            return {}
        
        try:
            url = f"https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol={symbol}&apikey={ALPHA_VANTAGE_API_KEY}"
            resp = self.session.get(url, timeout=10)
            data = resp.json()
            quote = data.get("Global Quote", {})
            
            if quote and quote.get("05. price"):
                return {
                    "current": round(float(quote.get("05. price", 0)), 2),
                    "previous_close": round(float(quote.get("08. previous close", 0)), 2),
                    "change": round(float(quote.get("09. change", 0)), 2),
                    "change_percent": round(float(quote.get("10. change percent", "0%").replace("%", "")), 2),
                    "source": "alphavantage"
                }
        except:
            pass
        return {}
    
    def fetch_stock_data(self, symbol: str) -> Dict:
        """获取单只股票完整数据"""
        if symbol in self._cache:
            return self._cache[symbol]
        
        data = {
            "symbol": symbol,
            "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "price": {"current": 0, "change_percent": 0, "source": "failed"},
            "company": {"name": symbol, "sector": "N/A", "industry": "N/A"},
            "analyst": {},
            "financials": {},
            "news": [],
        }
        
        # 1. Yahoo历史数据获取昨天的价格和涨跌（最准确）
        chart = self._get_yahoo_chart(symbol)
        if chart["price"].get("current", 0) > 0:
            data["price"] = chart["price"]
        if chart["info"].get("52_week_high"):
            data["company"]["52_week_high"] = chart["info"]["52_week_high"]
            data["company"]["52_week_low"] = chart["info"].get("52_week_low", 0)
        
        # 2. Finnhub获取估值指标（PE/市值/PS/评级）
        if self.has_finnhub:
            time.sleep(0.15)
            fh = self._get_finnhub_data(symbol)
            
            # 估值指标
            info = fh.get("info", {})
            if info.get("pe_ratio"):
                data["company"]["pe_ratio"] = info["pe_ratio"]
            if info.get("price_to_sales"):
                data["company"]["price_to_sales"] = info["price_to_sales"]
            if info.get("price_to_book"):
                data["company"]["price_to_book"] = info["price_to_book"]
            if info.get("market_cap"):
                data["company"]["market_cap"] = info["market_cap"]
                data["company"]["market_cap_formatted"] = self._format_number(info["market_cap"])
            if not data["company"].get("52_week_high") and info.get("52_week_high"):
                data["company"]["52_week_high"] = info["52_week_high"]
            if not data["company"].get("52_week_low") and info.get("52_week_low"):
                data["company"]["52_week_low"] = info["52_week_low"]
            
            # 分析师评级
            analyst = fh.get("analyst", {})
            data["analyst"] = {
                "target_mean": analyst.get("target_mean"),
                "target_high": analyst.get("target_high"),
                "recommendation": analyst.get("recommendation", "N/A"),
                "num_analysts": analyst.get("num_analysts", 0),
            }
        
        # 3. Yahoo Quote Summary补充（获取目标价和缺失的估值数据）
        if not data["analyst"].get("target_mean") or not data["company"].get("pe_ratio") or not data["company"].get("market_cap"):
            time.sleep(0.2)
            qs = self._get_yahoo_quote_summary(symbol)
            
            info = qs.get("info", {})
            if info.get("name"):
                data["company"]["name"] = info["name"]
            if not data["company"].get("market_cap") and info.get("market_cap"):
                data["company"]["market_cap"] = info["market_cap"]
                data["company"]["market_cap_formatted"] = self._format_number(info["market_cap"])
            if not data["company"].get("pe_ratio") and info.get("pe_ratio"):
                data["company"]["pe_ratio"] = info["pe_ratio"]
            if info.get("forward_pe"):
                data["company"]["forward_pe"] = info["forward_pe"]
            if not data["company"].get("price_to_sales") and info.get("price_to_sales"):
                data["company"]["price_to_sales"] = info["price_to_sales"]
            if info.get("beta"):
                data["company"]["beta"] = info["beta"]
            if info.get("peg_ratio"):
                data["company"]["peg_ratio"] = info["peg_ratio"]
            
            # 补充分析师数据
            analyst = qs.get("analyst", {})
            if not data["analyst"].get("target_mean") and analyst.get("target_mean"):
                data["analyst"]["target_mean"] = analyst["target_mean"]
            if not data["analyst"].get("target_high") and analyst.get("target_high"):
                data["analyst"]["target_high"] = analyst["target_high"]
            if (not data["analyst"].get("recommendation") or data["analyst"].get("recommendation") == "N/A") and analyst.get("recommendation"):
                data["analyst"]["recommendation"] = analyst["recommendation"]
            if not data["analyst"].get("num_analysts") and analyst.get("num_analysts"):
                data["analyst"]["num_analysts"] = analyst["num_analysts"]
        
        # 计算上涨空间
        if data["analyst"].get("target_mean") and data["price"].get("current", 0) > 0:
            current = data["price"]["current"]
            target = data["analyst"]["target_mean"]
            data["analyst"]["upside_percent"] = round((target - current) / current * 100, 1)
        
        self._cache[symbol] = data
        return data
    
    def fetch_all_stocks(self) -> Dict[str, Dict]:
        """获取所有股票数据"""
        results = {}
        total = len(self.symbols)
        
        safe_print(f"\n  获取 {total} 只股票数据...")
        if self.has_finnhub:
            safe_print("  Finnhub API: 已配置")
        print()
        
        for i, symbol in enumerate(self.symbols):
            print_progress(i + 1, total, "进度", symbol)
            
            try:
                data = self.fetch_stock_data(symbol)
                results[symbol] = data
            except:
                results[symbol] = {
                    "symbol": symbol,
                    "price": {"current": 0, "change_percent": 0, "source": "error"},
                    "company": {"name": symbol},
                    "analyst": {},
                    "financials": {},
                    "news": [],
                }
            
            if i < total - 1:
                time.sleep(0.5)
        
        # 统计
        success = sum(1 for d in results.values() if d.get("price", {}).get("current", 0) > 0)
        with_pe = sum(1 for d in results.values() if d.get("company", {}).get("pe_ratio"))
        with_mcap = sum(1 for d in results.values() if d.get("company", {}).get("market_cap"))
        with_target = sum(1 for d in results.values() if d.get("analyst", {}).get("target_mean"))
        
        print()
        safe_print(f"  完成: 价格 {success}/{total}, 市值 {with_mcap}/{total}, PE {with_pe}/{total}, 目标价 {with_target}/{total}")
        
        return results
    
    def get_market_overview(self) -> Dict[str, Any]:
        """获取市场概览（使用历史数据获取昨天涨跌）"""
        etfs = {"SPY": "S&P 500", "DIA": "道琼斯", "QQQ": "纳斯达克"}
        results = {}
        
        safe_print(f"\n  获取市场指数...")
        
        for symbol, name in etfs.items():
            try:
                # 使用Yahoo历史数据获取昨天涨跌
                data = self._get_yahoo_chart(symbol)
                if data["price"].get("current", 0) > 0:
                    results[name] = {
                        "value": data["price"]["current"],
                        "change_percent": data["price"].get("change_percent", 0),
                    }
                else:
                    results[name] = {"value": 0, "change_percent": 0}
            except:
                results[name] = {"value": 0, "change_percent": 0}
            time.sleep(0.2)
        
        success = sum(1 for d in results.values() if d.get("value", 0) > 0)
        safe_print(f"  完成: {success}/{len(etfs)} 个指数")
        return results
    
    def get_price(self, symbol: str) -> Dict:
        return self.fetch_stock_data(symbol).get("price", {"current": 0})
    
    def get_stock_info(self, symbol: str) -> Dict:
        return self.fetch_stock_data(symbol).get("company", {"name": symbol})
    
    def get_analyst_data(self, symbol: str) -> Dict:
        return self.fetch_stock_data(symbol).get("analyst", {})
    
    def get_financials(self, symbol: str) -> Dict:
        return self.fetch_stock_data(symbol).get("financials", {})
    
    def get_news(self, symbol: str) -> List[Dict]:
        return []
    
    def _format_number(self, num) -> str:
        try:
            num = float(num) if num else 0
        except:
            return "N/A"
        if not num:
            return "N/A"
        if num >= 1e12:
            return f"${num/1e12:.2f}T"
        elif num >= 1e9:
            return f"${num/1e9:.2f}B"
        elif num >= 1e6:
            return f"${num/1e6:.2f}M"
        return f"${num:,.0f}"


class StockDataFetcher(MultiSourceDataFetcher):
    pass


if __name__ == "__main__":
    from config import WATCHLIST
    
    print("\n" + "="*50)
    print("多数据源测试")
    print("="*50)
    
    fetcher = MultiSourceDataFetcher(WATCHLIST[:5])
    
    market = fetcher.get_market_overview()
    print("\n市场指数:")
    for name, data in market.items():
        print(f"  {name}: ${data.get('value', 'N/A')} ({data.get('change_percent', 0):+.2f}%)")
    
    print("\n股票数据:")
    results = fetcher.fetch_all_stocks()
    
    for symbol, data in results.items():
        price = data.get("price", {}).get("current", "N/A")
        mcap = data.get("company", {}).get("market_cap_formatted", "N/A")
        pe = data.get("company", {}).get("pe_ratio", "N/A")
        ps = data.get("company", {}).get("price_to_sales", "N/A")
        target = data.get("analyst", {}).get("target_mean", "N/A")
        rec = data.get("analyst", {}).get("recommendation", "N/A")
        analysts = data.get("analyst", {}).get("num_analysts", 0)
        print(f"\n{symbol}:")
        print(f"  价格: ${price}, 市值: {mcap}")
        print(f"  PE: {pe}, PS: {ps}")
        print(f"  目标价: ${target}, 评级: {rec}, 分析师: {analysts}人")
