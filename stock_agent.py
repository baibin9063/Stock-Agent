"""
股票分析Agent核心模块
使用 LangGraph 构建智能分析工作流
生成HTML网页报告，包含详细基本面分析
"""
import os
import json
from datetime import datetime
from typing import Dict, List, Any, TypedDict
import webbrowser
import sys

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from langgraph.graph import StateGraph, END

from config import (
    OPENAI_API_KEY, OPENAI_MODEL, 
    DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL,
    OUTPUT_DIR, AUTO_OPEN_BROWSER,
    TAVILY_API_KEY
)
from data_fetcher import StockDataFetcher, print_progress
from news_scraper import NewsScraper

# Tavily联网搜索
try:
    from tavily import TavilyClient
    TAVILY_AVAILABLE = True
except ImportError:
    TAVILY_AVAILABLE = False
    print("⚠️ Tavily未安装，将使用离线新闻源")


class AgentState(TypedDict):
    symbols: List[str]
    stock_data: Dict[str, Any]
    news_data: Dict[str, Any]
    market_overview: Dict[str, Any]
    individual_analysis: Dict[str, str]
    market_analysis: str
    portfolio_summary: str
    final_report: str
    recommendations: List[Dict[str, Any]]
    errors: List[str]


def get_llm():
    """获取LLM实例"""
    if DEEPSEEK_API_KEY:
        print("  使用 DeepSeek API")
        return ChatOpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url=DEEPSEEK_BASE_URL,
            model="deepseek-chat",
            temperature=0.3,
        )
    
    if OPENAI_API_KEY:
        print("  使用 OpenAI API")
        return ChatOpenAI(
            api_key=OPENAI_API_KEY,
            model=OPENAI_MODEL,
            temperature=0.3,
        )
    
    raise ValueError("请在 config.py 中配置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY")


def tavily_search(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """使用Tavily API进行实时联网搜索"""
    if not TAVILY_AVAILABLE or not TAVILY_API_KEY:
        return []
    
    try:
        client = TavilyClient(api_key=TAVILY_API_KEY)
        response = client.search(
            query=query,
            search_depth="basic",  # basic 或 advanced
            max_results=max_results,
            include_answer=False,
            include_raw_content=False
        )
        
        results = []
        for item in response.get("results", []):
            results.append({
                "title": item.get("title", ""),
                "content": item.get("content", "")[:300],  # 截取前300字符
                "url": item.get("url", ""),
                "score": item.get("score", 0)
            })
        return results
    except Exception as e:
        print(f"    ⚠️ Tavily搜索失败: {e}")
        return []


def fetch_stock_data(state: AgentState) -> AgentState:
    """节点1: 获取股票数据（多数据源）"""
    print("\n" + "="*60)
    print("[1/5] 获取股票数据 (多数据源)")
    print("="*60)
    
    symbols = state["symbols"]
    fetcher = StockDataFetcher(symbols)
    
    try:
        # 获取市场概览
        market_overview = fetcher.get_market_overview()
        state["market_overview"] = market_overview
        
        # 获取所有股票数据（包含价格、公司信息、分析师数据、财务数据、新闻）
        stock_data = fetcher.fetch_all_stocks()
        
        # 检查数据质量
        success_count = sum(1 for d in stock_data.values() if d.get("price", {}).get("current", 0) > 0)
        print(f"\n  数据获取: {success_count}/{len(symbols)} 成功")
        
        state["stock_data"] = stock_data
        
    except Exception as e:
        state["errors"].append(f"数据获取失败: {str(e)}")
        print(f"  [错误] {e}")
    
    return state


def fetch_news_data(state: AgentState) -> AgentState:
    """节点2: 获取市场新闻 + 个股新闻"""
    print("\n" + "="*60)
    print("[2/5] 获取市场新闻 + 个股新闻")
    print("="*60)
    
    scraper = NewsScraper()
    
    try:
        # 1. 获取市场新闻
        print("  获取RSS新闻源...")
        general_news = scraper.fetch_rss_news(max_items=15)
        print(f"    市场新闻: {len(general_news)} 条")
        
        # 2. 获取每只股票的相关新闻
        print("  获取个股新闻...")
        stock_news = {}
        symbols = state.get("symbols", [])
        stock_data = state.get("stock_data", {})
        
        for symbol in symbols:
            try:
                # 获取公司名称用于搜索
                company_name = stock_data.get(symbol, {}).get("company", {}).get("name", "")
                
                # 从Finviz获取新闻
                news = scraper.fetch_finviz_news(symbol)
                
                # 从Google News补充
                if len(news) < 3:
                    import urllib.parse
                    import feedparser
                    query = urllib.parse.quote(f"{symbol} stock news")
                    url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
                    try:
                        feed = feedparser.parse(url)
                        for entry in feed.entries[:5]:
                            news.append({
                                "source": "Google News",
                                "title": entry.get("title", ""),
                                "link": entry.get("link", ""),
                                "published": entry.get("published", "")[:20] if entry.get("published") else "",
                            })
                    except:
                        pass
                
                if news:
                    stock_news[symbol] = news[:6]
            except:
                pass
        
        print(f"    个股新闻: {sum(len(v) for v in stock_news.values())} 条")
        
        state["news_data"] = {
            "general_market_news": general_news,
            "stock_news": stock_news,
            "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        
        print(f"  完成: 市场 {len(general_news)} 条 + 个股 {len(stock_news)} 只")
        
    except Exception as e:
        state["errors"].append(f"新闻获取失败: {str(e)}")
        print(f"  [错误] {e}")
    
    return state


def analyze_individual_stocks(state: AgentState) -> AgentState:
    """节点3: AI分析每只股票（详细基本面分析）"""
    print("\n" + "="*60)
    print("[3/5] AI分析个股 (基本面+估值+风险)")
    print("="*60)
    
    llm = get_llm()
    individual_analysis = {}
    symbols = list(state.get("stock_data", {}).keys())
    total = len(symbols)
    
    print()
    
    # 获取个股新闻
    stock_news = state.get("news_data", {}).get("stock_news", {})
    general_news = state.get("news_data", {}).get("general_market_news", [])
    
    for i, symbol in enumerate(symbols):
        data = state["stock_data"].get(symbol, {})
        company = data.get('company', {})
        company_name = company.get('name', symbol)
        
        # 显示进度
        print_progress(i + 1, total, "分析", symbol)
        
        # 🔍 使用Tavily实时联网搜索最新新闻
        realtime_news = []
        if TAVILY_AVAILABLE and TAVILY_API_KEY:
            search_query = f"{symbol} {company_name} stock news latest 2026"
            realtime_news = tavily_search(search_query, max_results=5)
        
        # 实时新闻文本
        realtime_news_text = ""
        if realtime_news:
            realtime_news_text = "\n".join([
                f"- {n.get('title', '')} | {n.get('content', '')[:100]}..." 
                for n in realtime_news
            ])
        else:
            realtime_news_text = "(联网搜索无结果)"
        
        # 获取该股票的缓存新闻
        symbol_news = stock_news.get(symbol, [])
        cached_news_text = ""
        if symbol_news:
            cached_news_text = "\n".join([f"- {n.get('title', '')}" for n in symbol_news[:6]])
        else:
            cached_news_text = "暂无该股票的特定新闻"
        
        # 市场新闻摘要
        market_news_text = "\n".join([f"- {n.get('title', '')}" for n in general_news[:8]])
        
        # 合并所有新闻
        news_text = f"【🔴 实时搜索新闻】\n{realtime_news_text}\n\n【📰 缓存新闻】\n{cached_news_text}"
        
        # 构建详细的分析提示
        company = data.get('company', {})
        analyst = data.get('analyst', {})
        current_date = datetime.now().strftime("%Y年%m月%d日")
        prompt = f"""你是一位激进派华尔街对冲基金分析师，以大胆预测和独到见解著称。你特别擅长从新闻和消息面挖掘投资机会，不满足于纯数据分析。

**⚠️ 重要：今天是{current_date}，请基于当前时间点进行分析和预测，不要使用过去的时间！**

## 股票: {symbol} - {company.get('name', symbol)}

### 当前价格信息
- 当前价: ${data.get('price', {}).get('current', 'N/A')}
- 昨日涨跌: {data.get('price', {}).get('change_percent', 0)}%
- 52周区间: ${company.get('52_week_low', 0)} - ${company.get('52_week_high', 0)}

### 估值指标
- 市值: {company.get('market_cap_formatted', 'N/A')}
- 市盈率(PE): {company.get('pe_ratio', 'N/A')}
- 市销率(PS): {company.get('price_to_sales', 'N/A')}

### 华尔街分析师共识
- 目标价均值: ${analyst.get('target_mean', 'N/A')}
- 分析师评级: {analyst.get('recommendation', 'N/A')}
- 分析师人数: {analyst.get('num_analysts', 0)}人

### ⚡ 该股票近期新闻（重要！请仔细分析每条新闻的影响）
{news_text}

### 🌐 今日市场新闻（关注可能影响该股票的消息）
{market_news_text}

---

**重要提示**: 请特别关注新闻消息面！例如：
- 苹果使用Google Gemini对GOOGL是利好
- 存储涨价对INTC可能是利好
- 任何合作、收购、产品发布都要分析其影响

请用中文给出你的**独立分析**（消息面分析是核心，不是纯数据分析）:

**【核心观点】** (一句话，结合最新消息给出鲜明判断)

**【消息面解读】** 📰
(分析上述新闻对该股票的具体影响，这是最重要的部分！)
- 利好消息: XXX
- 利空消息: XXX
- 消息面结论: 偏多/偏空/中性

**【价格判断】**
- 当前价: $XXX | 昨日: {data.get('price', {}).get('change_percent', 0)}%
- 华尔街目标价: ${analyst.get('target_mean', 'N/A')}
- **我的目标价: $XXX** (结合消息面给出你的目标价)
- 潜在空间: XX%

**【操作建议】** ⚡
- **强烈买入** / **买入** / **持有** / **减持** / **清仓**
- 建议仓位: X%
- 操作逻辑: (结合消息面说明理由)

**【风险与机会】**
- 最大机会: (根据消息面指出)
- 最大风险: (指出关键风险)
- 止损位: $XXX

**【激进预测】** 🔥
(结合消息面给出大胆预测，如"若XX消息落地，可能涨至$XXX"。注意：时间预测要从今天{current_date}开始，如"未来3个月"、"2026年Q2前"等)

要求：
1. 消息面分析是核心！新闻影响要具体分析
2. 观点鲜明，不用"可能""或许"等模糊词
3. 目标价给出具体数字
4. 时间预测要从今天({current_date})开始计算
5. 控制在400字以内"""
        
        try:
            response = llm.invoke([HumanMessage(content=prompt)])
            individual_analysis[symbol] = response.content
        except Exception as e:
            individual_analysis[symbol] = f"分析失败: {str(e)}"
            state["errors"].append(f"{symbol} 分析失败: {str(e)}")
    
    print()
    print(f"  完成: 分析 {len(individual_analysis)} 只股票")
    
    state["individual_analysis"] = individual_analysis
    return state


def analyze_market(state: AgentState) -> AgentState:
    """节点4: 分析市场整体 + 投资组合总结"""
    print("\n" + "="*60)
    print("[4/5] AI分析市场 + 投资组合总结")
    print("="*60)
    
    llm = get_llm()
    
    market_overview = state.get("market_overview", {})
    general_news = state.get("news_data", {}).get("general_market_news", [])
    stock_data = state.get("stock_data", {})
    individual_analysis = state.get("individual_analysis", {})
    
    # 1. 市场分析
    today_str = datetime.now().strftime("%Y年%m月%d日")
    prompt = f"""作为资深市场分析师，请分析当前美股市场。

**今天是{today_str}**

## 主要指数
{json.dumps(market_overview, indent=2, ensure_ascii=False)}

## 市场新闻
{json.dumps(general_news[:15], indent=2, ensure_ascii=False)}

---

请用中文提供简洁的市场分析（控制在250字以内）:

1. **今日市场**: 主要指数表现
2. **热点板块**: 表现突出的板块
3. **市场情绪**: 投资者情绪评估
4. **风险提示**: 需要关注的风险
5. **短期展望**: 后市预判"""
    
    try:
        print("  分析市场...")
        response = llm.invoke([HumanMessage(content=prompt)])
        state["market_analysis"] = response.content
    except Exception as e:
        state["market_analysis"] = f"市场分析失败: {str(e)}"
        state["errors"].append(f"市场分析失败: {str(e)}")
    
    # 2. 投资组合总结
    # 构建股票摘要数据
    stocks_summary = []
    for symbol, data in stock_data.items():
        price = data.get("price", {})
        company = data.get("company", {})
        analyst = data.get("analyst", {})
        stocks_summary.append({
            "symbol": symbol,
            "name": company.get("name", symbol),
            "price": price.get("current", 0),
            "change_pct": price.get("change_percent", 0),
            "market_cap": company.get("market_cap_formatted", "N/A"),
            "pe": company.get("pe_ratio", "N/A"),
            "target_price": analyst.get("target_mean", "N/A"),
            "upside": analyst.get("upside_percent", "N/A"),
            "rating": analyst.get("recommendation", "N/A"),
        })
    
    current_date_str = datetime.now().strftime("%Y年%m月%d日")
    portfolio_prompt = f"""你是一位激进派投资组合经理，管理着一个专注于美股的投资组合。请对以下自选股票列表进行整体分析和总结。

**⚠️ 重要：今天是{current_date_str}，请基于当前时间点进行分析和预测，所有时间预测都应该从今天开始计算！**

## 自选股票列表
{json.dumps(stocks_summary, indent=2, ensure_ascii=False)}

## 各股票的AI分析摘要
{json.dumps({k: v[:200] + "..." for k, v in individual_analysis.items()}, indent=2, ensure_ascii=False)}

---

请提供投资组合总结（要大胆、有主见）:

**【投资组合整体评价】**
(对这个自选列表的整体质量进行评价，是否分散、是否有潜力)

**【板块分布分析】**
(分析这些股票涵盖哪些板块，是否过于集中)

**【同类股票对比】** ⚔️
(对比相似类型的股票，给出优劣排名，例如：
- 科技巨头：XXX > XXX > XXX
- 生物医药：XXX > XXX
- 其他：XXX)

**【持仓建议】** 💰
(给出具体的建议仓位分配，例如：
- 重仓(30%+): XXX, XXX
- 标配(10-20%): XXX, XXX  
- 轻仓(<10%): XXX
- 建议清仓: XXX)

**【未来3个月预测】** 🔮
(从今天{current_date_str}起未来3个月的预测，给出具体的收益预期)

**【最大风险警示】** ⚠️
(指出这个组合最需要警惕的风险)

**【操作优先级】** 🎯
(列出最应该优先操作的2-3只股票及其操作建议)

要求：观点鲜明，不要模棱两可，给出具体的股票代码和数字。控制在500字以内。"""
    
    try:
        print("  生成投资组合总结...")
        response = llm.invoke([HumanMessage(content=portfolio_prompt)])
        state["portfolio_summary"] = response.content
        print("  完成")
    except Exception as e:
        state["portfolio_summary"] = f"投资组合总结失败: {str(e)}"
        state["errors"].append(f"投资组合总结失败: {str(e)}")
        print(f"  [错误] {e}")
    
    return state


def generate_final_report(state: AgentState) -> AgentState:
    """节点5: 生成HTML报告"""
    print("\n" + "="*60)
    print("[5/5] 生成HTML报告")
    print("="*60)
    
    current_date = datetime.now().strftime("%Y年%m月%d日")
    current_time = datetime.now().strftime("%H:%M")
    
    print("  生成报告...")
    html_report = generate_html_report(state, current_date, current_time)
    state["final_report"] = html_report
    
    filepath = save_html_report(html_report)
    
    if AUTO_OPEN_BROWSER:
        print("  打开浏览器...")
        webbrowser.open(f"file://{os.path.abspath(filepath)}")
    
    return state


def generate_html_report(state: AgentState, date: str, time_str: str) -> str:
    """生成HTML格式的报告"""
    
    # 市场指数卡片
    market_cards = ""
    for name, data in state.get("market_overview", {}).items():
        if "error" not in data:
            change = data.get("change_percent", 0)
            color = "#10b981" if change > 0 else "#ef4444" if change < 0 else "#6b7280"
            arrow = "▲" if change > 0 else "▼" if change < 0 else "─"
            sign = "+" if change > 0 else ""
            market_cards += f"""
            <div class="market-card">
                <div class="market-name">{name}</div>
                <div class="market-value">{data.get('value', 'N/A'):,.2f}</div>
                <div class="market-change" style="color: {color}">{arrow} {sign}{change:.2f}%</div>
            </div>"""
    
    # 股票卡片（详细版）
    stock_cards = ""
    for symbol, data in state.get("stock_data", {}).items():
        price_info = data.get("price", {})
        company = data.get("company", {})
        analyst = data.get("analyst", {})
        financials = data.get("financials", {})
        analysis = state.get("individual_analysis", {}).get(symbol, "暂无分析")
        
        current = price_info.get("current", 0)
        change = price_info.get("change_percent", 0)
        color = "#10b981" if change > 0 else "#ef4444" if change < 0 else "#6b7280"
        bg_color = "#ecfdf5" if change > 0 else "#fef2f2" if change < 0 else "#f9fafb"
        sign = "+" if change > 0 else ""
        
        # 目标价和上涨空间
        target_mean = analyst.get("target_mean")
        upside = analyst.get("upside_percent")
        target_html = ""
        if target_mean:
            upside_color = "#10b981" if upside and upside > 0 else "#ef4444"
            upside_sign = "+" if upside and upside > 0 else ""
            target_html = f"""
            <div class="target-price">
                <span class="label">目标价:</span>
                <span class="value">${target_mean:.2f}</span>
                <span class="upside" style="color: {upside_color}">({upside_sign}{upside:.1f}%)</span>
            </div>"""
        
        # 估值指标 (从company中获取)
        pe = company.get("pe_ratio") or "N/A"
        ps = company.get("price_to_sales") or "N/A"
        mcap = company.get("market_cap_formatted", "N/A")
        
        # 分析内容格式化
        analysis_html = analysis.replace("\n", "<br>").replace("**", "").replace("【", "<strong>【").replace("】", "】</strong>")
        
        # 价格显示格式化
        price_display = f"${current:.2f}" if current and current > 0 else "N/A"
        change_display = f"{sign}{change:.2f}%" if change is not None else "0.00%"
        
        # 行业信息（如果有的话）
        sector = company.get('sector', '')
        industry = company.get('industry', '')
        sector_html = f'<div class="stock-sector">{sector} | {industry}</div>' if sector and sector != 'N/A' else ''
        
        stock_cards += f"""
        <div class="stock-card">
            <div class="stock-header" style="background: {bg_color}">
                <div class="header-left">
                    <div class="stock-symbol">{symbol}</div>
                    <div class="stock-name">{company.get('name', symbol)}</div>
                    {sector_html}
                </div>
                <div class="header-right">
                    <div class="stock-price">{price_display}</div>
                    <div class="stock-change" style="color: {color}">{change_display}</div>
                    {target_html}
                </div>
            </div>
            
            <div class="stock-metrics">
                <div class="metric"><span>市值</span><strong>{mcap}</strong></div>
                <div class="metric"><span>PE</span><strong>{pe}</strong></div>
                <div class="metric"><span>PS</span><strong>{ps}</strong></div>
                <div class="metric"><span>评级</span><strong>{analyst.get('recommendation', 'N/A').upper()}</strong></div>
                <div class="metric"><span>分析师</span><strong>{analyst.get('num_analysts', 0)}人</strong></div>
            </div>
            
            <div class="stock-analysis">
                <div class="analysis-content">{analysis_html}</div>
            </div>
        </div>"""
    
    # 市场分析
    market_analysis = state.get("market_analysis", "暂无分析")
    market_analysis_html = market_analysis.replace("\n", "<br>").replace("**", "")
    
    # 投资组合总结
    portfolio_summary = state.get("portfolio_summary", "")
    portfolio_html = portfolio_summary.replace("\n", "<br>").replace("**", "").replace("【", "<strong>【").replace("】", "】</strong>") if portfolio_summary else ""
    
    # 错误信息
    errors_html = ""
    if state.get("errors"):
        errors_html = "<div class='errors'><h4>⚠️ 运行警告</h4><ul>"
        for error in state["errors"][:5]:
            errors_html += f"<li>{error}</li>"
        errors_html += "</ul></div>"
    
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>美股分析报告 - {date}</title>
    <style>
        :root {{
            --primary: #1e40af;
            --success: #10b981;
            --danger: #ef4444;
            --warning: #f59e0b;
            --gray: #6b7280;
            --light: #f3f4f6;
            --dark: #1f2937;
        }}
        
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #1e3a5f 0%, #2d5a87 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        
        .container {{ max-width: 1600px; margin: 0 auto; }}
        
        .header {{
            background: white;
            border-radius: 16px;
            padding: 25px 30px;
            margin-bottom: 20px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.15);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        
        .header h1 {{ color: var(--dark); font-size: 1.8em; }}
        .header .meta {{ color: var(--gray); font-size: 0.9em; text-align: right; }}
        
        .section {{
            background: white;
            border-radius: 16px;
            padding: 25px;
            margin-bottom: 20px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.15);
        }}
        
        .section h2 {{
            color: var(--dark);
            font-size: 1.3em;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid var(--light);
        }}
        
        .market-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 15px;
        }}
        
        .market-card {{
            background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
            border-radius: 12px;
            padding: 20px;
            text-align: center;
        }}
        
        .market-name {{ color: var(--gray); font-size: 0.85em; margin-bottom: 5px; }}
        .market-value {{ font-size: 1.4em; font-weight: bold; color: var(--dark); }}
        .market-change {{ font-size: 1.1em; font-weight: 600; margin-top: 5px; }}
        
        .stock-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(500px, 1fr));
            gap: 20px;
        }}
        
        .stock-card {{
            background: white;
            border: 1px solid #e5e7eb;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }}
        
        .stock-header {{
            padding: 20px;
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
        }}
        
        .header-left {{ flex: 1; }}
        .header-right {{ text-align: right; }}
        
        .stock-symbol {{ font-size: 1.5em; font-weight: bold; color: var(--dark); }}
        .stock-name {{ color: var(--gray); font-size: 0.95em; margin-top: 2px; }}
        .stock-sector {{ color: #9ca3af; font-size: 0.8em; margin-top: 3px; }}
        
        .stock-price {{ font-size: 1.8em; font-weight: bold; }}
        .stock-change {{ font-weight: 600; font-size: 1.1em; }}
        
        .target-price {{
            margin-top: 8px;
            padding-top: 8px;
            border-top: 1px dashed #e5e7eb;
            font-size: 0.9em;
        }}
        .target-price .label {{ color: var(--gray); }}
        .target-price .value {{ font-weight: 600; margin-left: 5px; }}
        .target-price .upside {{ font-weight: 600; margin-left: 5px; }}
        
        .stock-metrics {{
            padding: 15px 20px;
            background: var(--light);
            display: flex;
            flex-wrap: wrap;
            gap: 15px;
        }}
        
        .metric {{
            display: flex;
            flex-direction: column;
            min-width: 80px;
        }}
        
        .metric span {{ color: var(--gray); font-size: 0.8em; }}
        .metric strong {{ color: var(--dark); font-size: 0.95em; margin-top: 2px; }}
        
        .stock-analysis {{ padding: 20px; }}
        
        .analysis-content {{
            color: #374151;
            line-height: 1.8;
            font-size: 0.9em;
            max-height: 400px;
            overflow-y: auto;
        }}
        
        .analysis-content strong {{ color: var(--primary); }}
        
        .market-analysis {{ line-height: 1.8; color: #374151; }}
        
        .portfolio-section {{
            background: linear-gradient(135deg, #fef3c7 0%, #fde68a 100%);
            border: 2px solid #f59e0b;
        }}
        
        .portfolio-summary {{
            line-height: 2;
            color: #1f2937;
            font-size: 0.95em;
        }}
        
        .portfolio-summary strong {{
            color: #b45309;
            font-size: 1.05em;
        }}
        
        .disclaimer {{
            background: #fef3c7;
            border: 1px solid #f59e0b;
            border-radius: 8px;
            padding: 15px;
            margin-top: 20px;
            color: #92400e;
            font-size: 0.9em;
        }}
        
        .errors {{
            background: #fef2f2;
            border: 1px solid #ef4444;
            border-radius: 8px;
            padding: 15px;
            margin-top: 15px;
        }}
        .errors h4 {{ color: #991b1b; margin-bottom: 10px; }}
        .errors ul {{ color: #991b1b; margin-left: 20px; font-size: 0.9em; }}
        
        .footer {{
            text-align: center;
            color: rgba(255,255,255,0.7);
            padding: 20px;
            font-size: 0.9em;
        }}
        
        @media (max-width: 768px) {{
            .stock-grid {{ grid-template-columns: 1fr; }}
            .stock-header {{ flex-direction: column; }}
            .header-right {{ text-align: left; margin-top: 15px; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>📈 美股分析报告</h1>
            </div>
            <div class="meta">
                <div>{date} {time_str}</div>
                <div>分析 {len(state['symbols'])} 只股票</div>
            </div>
        </div>
        
        <div class="section">
            <h2>🌐 市场概览</h2>
            <div class="market-grid">{market_cards}</div>
        </div>
        
        <div class="section">
            <h2>📊 市场分析</h2>
            <div class="market-analysis">{market_analysis_html}</div>
        </div>
        
        <div class="section">
            <h2>📋 个股分析</h2>
            <div class="stock-grid">{stock_cards}</div>
        </div>
        
        <div class="section portfolio-section">
            <h2>💼 投资组合总结</h2>
            <div class="portfolio-summary">{portfolio_html}</div>
        </div>
        
        <div class="section">
            <div class="disclaimer">
                <strong>⚠️ 免责声明:</strong> 本报告由AI自动生成，仅供参考，不构成任何投资建议。
                投资有风险，入市需谨慎。请在做出投资决策前咨询专业金融顾问。
            </div>
            {errors_html}
        </div>
        
        <div class="footer">
            Stock Agent | 数据来源: Yahoo Finance | 生成于 {date} {time_str}
        </div>
    </div>
</body>
</html>"""
    
    return html


def save_html_report(html: str) -> str:
    """保存HTML报告"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    filename = f"stock_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    filepath = os.path.join(OUTPUT_DIR, filename)
    
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(html)
    
    print(f"  报告已保存: {filepath}")
    return filepath


def build_stock_agent():
    """构建Agent工作流"""
    workflow = StateGraph(AgentState)
    
    workflow.add_node("fetch_stock_data", fetch_stock_data)
    workflow.add_node("fetch_news_data", fetch_news_data)
    workflow.add_node("analyze_individual_stocks", analyze_individual_stocks)
    workflow.add_node("analyze_market", analyze_market)
    workflow.add_node("generate_final_report", generate_final_report)
    
    workflow.set_entry_point("fetch_stock_data")
    workflow.add_edge("fetch_stock_data", "fetch_news_data")
    workflow.add_edge("fetch_news_data", "analyze_individual_stocks")
    workflow.add_edge("analyze_individual_stocks", "analyze_market")
    workflow.add_edge("analyze_market", "generate_final_report")
    workflow.add_edge("generate_final_report", END)
    
    return workflow.compile()


class StockAnalysisAgent:
    """股票分析Agent"""
    
    def __init__(self, symbols: List[str]):
        self.symbols = symbols
        self.agent = build_stock_agent()
    
    def run(self) -> Dict[str, Any]:
        print("\n" + "="*60)
        print("  Stock Agent - 美股分析系统")
        print("="*60)
        print(f"  待分析: {len(self.symbols)} 只股票")
        print(f"  股票: {', '.join(self.symbols[:5])}{'...' if len(self.symbols) > 5 else ''}")
        
        initial_state: AgentState = {
            "symbols": self.symbols,
            "stock_data": {},
            "news_data": {},
            "market_overview": {},
            "individual_analysis": {},
            "market_analysis": "",
            "portfolio_summary": "",
            "final_report": "",
            "recommendations": [],
            "errors": [],
        }
        
        start_time = datetime.now()
        final_state = self.agent.invoke(initial_state)
        duration = (datetime.now() - start_time).total_seconds()
        
        print("\n" + "="*60)
        print(f"  ✓ 分析完成！耗时: {duration:.1f}秒")
        print("="*60)
        
        if final_state.get("errors"):
            print(f"\n  警告: {len(final_state['errors'])} 个问题")
        
        return final_state


if __name__ == "__main__":
    from config import WATCHLIST
    agent = StockAnalysisAgent(WATCHLIST)
    agent.run()
