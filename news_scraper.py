"""
新闻和资讯爬取模块
从多个来源获取股票相关新闻和分析
带有重试机制确保数据完整性
"""
import feedparser
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import time
import re
import random

from config import (
    RSS_FEEDS, NEWS_API_KEY, HTTP_PROXY, HTTPS_PROXY,
    MAX_RETRIES, RETRY_DELAY, REQUEST_TIMEOUT, REQUEST_DELAY
)

def print_progress(current: int, total: int, prefix: str = "", suffix: str = "", width: int = 20):
    """打印进度条"""
    import sys
    percent = current / total
    filled = int(width * percent)
    bar = "█" * filled + "░" * (width - filled)
    sys.stdout.write(f"\r    {prefix} [{bar}] {current}/{total} {suffix}    ")
    sys.stdout.flush()
    if current == total:
        print()


class NewsScraper:
    """新闻爬取器（带重试机制）"""
    
    def __init__(self):
        """初始化爬取器"""
        self.session = requests.Session()
        
        # 设置代理（如果配置了）
        if HTTP_PROXY or HTTPS_PROXY:
            self.session.proxies = {
                "http": HTTP_PROXY,
                "https": HTTPS_PROXY,
            }
        
        # 设置请求头，模拟浏览器
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        })
    
    def _retry_request(self, func, *args, **kwargs):
        """通用重试包装器"""
        last_exception = None
        
        for attempt in range(MAX_RETRIES):
            try:
                result = func(*args, **kwargs)
                if result is not None:
                    return result
            except Exception as e:
                last_exception = e
                if attempt < MAX_RETRIES - 1:
                    wait_time = RETRY_DELAY * (attempt + 1) + random.uniform(0, 1)
                    print(f"      [重试 {attempt + 1}/{MAX_RETRIES}] 等待 {wait_time:.1f}秒...")
                    time.sleep(wait_time)
        
        if last_exception:
            print(f"      [警告] 最终失败: {last_exception}")
        return None
    
    def fetch_rss_news(self, max_items: int = 20) -> List[Dict[str, Any]]:
        """
        从RSS源获取新闻（带重试）
        
        Args:
            max_items: 每个源最多获取的条目数
            
        Returns:
            新闻列表
        """
        all_news = []
        
        for source_name, feed_url in RSS_FEEDS.items():
            print(f"    获取 {source_name}...")
            
            def fetch_feed():
                feed = feedparser.parse(feed_url)
                if feed.bozo and not feed.entries:
                    raise Exception("RSS解析失败")
                return feed.entries
            
            try:
                entries = self._retry_request(fetch_feed)
                
                if entries:
                    for entry in entries[:max_items]:
                        published = entry.get("published_parsed") or entry.get("updated_parsed")
                        if published:
                            pub_date = datetime(*published[:6]).strftime("%Y-%m-%d %H:%M")
                        else:
                            pub_date = datetime.now().strftime("%Y-%m-%d %H:%M")
                        
                        all_news.append({
                            "source": source_name,
                            "title": entry.get("title", ""),
                            "summary": self._clean_html(entry.get("summary", ""))[:300],
                            "link": entry.get("link", ""),
                            "published": pub_date,
                        })
                    print(f"      [OK] 获取 {len(entries[:max_items])} 条")
                else:
                    print(f"      [警告] 无数据")
                    
            except Exception as e:
                print(f"      [错误] {e}")
            
            time.sleep(REQUEST_DELAY)
        
        return all_news
    
    def fetch_newsapi(self, query: str, days: int = 1) -> List[Dict[str, Any]]:
        """
        使用NewsAPI获取新闻（带重试）
        
        Args:
            query: 搜索关键词
            days: 获取过去多少天的新闻
            
        Returns:
            新闻列表
        """
        if not NEWS_API_KEY:
            return []
        
        def do_request():
            from_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
            
            url = "https://newsapi.org/v2/everything"
            params = {
                "q": query,
                "from": from_date,
                "sortBy": "publishedAt",
                "language": "en",
                "apiKey": NEWS_API_KEY,
            }
            
            response = self.session.get(url, params=params, timeout=REQUEST_TIMEOUT)
            data = response.json()
            
            if data.get("status") == "ok":
                return data.get("articles", [])
            return None
        
        try:
            articles = self._retry_request(do_request)
            
            if articles:
                return [
                    {
                        "source": article.get("source", {}).get("name", "NewsAPI"),
                        "title": article.get("title", ""),
                        "summary": article.get("description", ""),
                        "link": article.get("url", ""),
                        "published": article.get("publishedAt", "")[:16].replace("T", " "),
                        "author": article.get("author", ""),
                    }
                    for article in articles[:20]
                ]
        except Exception as e:
            print(f"      [NewsAPI错误] {e}")
        
        return []
    
    def fetch_finviz_news(self, symbol: str) -> List[Dict[str, Any]]:
        """
        从Finviz获取股票新闻（带重试）
        
        Args:
            symbol: 股票代码
            
        Returns:
            新闻列表
        """
        def do_request():
            url = f"https://finviz.com/quote.ashx?t={symbol}"
            response = self.session.get(url, timeout=REQUEST_TIMEOUT)
            return response.text
        
        try:
            html = self._retry_request(do_request)
            
            if not html:
                return []
            
            soup = BeautifulSoup(html, 'html.parser')
            news_table = soup.find(id='news-table')
            
            if not news_table:
                return []
            
            news_list = []
            rows = news_table.find_all('tr')
            current_date = datetime.now().strftime("%Y-%m-%d")
            
            for row in rows[:15]:
                cells = row.find_all('td')
                if len(cells) >= 2:
                    time_cell = cells[0].text.strip()
                    link_cell = cells[1].find('a')
                    
                    if link_cell:
                        if len(time_cell) > 10:
                            current_date = time_cell[:10]
                            time_str = time_cell[10:].strip()
                        else:
                            time_str = time_cell
                        
                        news_list.append({
                            "source": "Finviz",
                            "title": link_cell.text.strip(),
                            "link": link_cell.get('href', ''),
                            "published": f"{current_date} {time_str}".strip(),
                        })
            
            return news_list
            
        except Exception as e:
            print(f"      [Finviz错误] {e}")
            return []
    
    def search_stock_news(self, symbols: List[str]) -> Dict[str, List[Dict[str, Any]]]:
        """
        搜索多个股票的新闻（带重试）
        
        Args:
            symbols: 股票代码列表
            
        Returns:
            按股票分组的新闻字典
        """
        results = {}
        
        for i, symbol in enumerate(symbols):
            print(f"  [{i+1}/{len(symbols)}] 搜索 {symbol} 新闻...")
            
            news = []
            
            # 从Finviz获取
            finviz_news = self.fetch_finviz_news(symbol)
            if finviz_news:
                news.extend(finviz_news)
                print(f"    Finviz: {len(finviz_news)} 条")
            
            # 从NewsAPI获取（如果有密钥）
            if NEWS_API_KEY:
                api_news = self.fetch_newsapi(f"{symbol} stock", days=2)
                if api_news:
                    news.extend(api_news)
                    print(f"    NewsAPI: {len(api_news)} 条")
            
            results[symbol] = news
            
            # 请求间延迟
            if i < len(symbols) - 1:
                time.sleep(REQUEST_DELAY)
        
        return results
    
    def get_market_sentiment(self) -> Dict[str, Any]:
        """
        获取市场情绪指标
        
        Returns:
            市场情绪数据
        """
        sentiment = {
            "fear_greed_index": None,
            "market_headlines": [],
            "trending_topics": [],
        }
        
        # 获取主要财经头条
        rss_news = self.fetch_rss_news(max_items=10)
        sentiment["market_headlines"] = rss_news[:20]
        
        return sentiment
    
    def _clean_html(self, text: str) -> str:
        """清理HTML标签"""
        if not text:
            return ""
        clean = re.sub(r'<[^>]+>', '', text)
        clean = re.sub(r'\s+', ' ', clean)
        return clean.strip()
    
    def get_comprehensive_news(self, symbols: List[str]) -> Dict[str, Any]:
        """
        获取综合新闻数据（带重试）
        
        Args:
            symbols: 股票代码列表
            
        Returns:
            综合新闻数据
        """
        print("开始获取新闻资讯...")
        
        # 市场总体新闻
        print("\n获取市场总体新闻:")
        general_news = self.fetch_rss_news(max_items=15)
        
        # 个股新闻
        print("\n获取个股新闻:")
        stock_news = self.search_stock_news(symbols)
        
        # 市场情绪
        market_sentiment = {
            "market_headlines": general_news[:20],
        }
        
        total_stock_news = sum(len(v) for v in stock_news.values())
        print(f"\n[汇总] 市场新闻: {len(general_news)} 条, 个股新闻: {total_stock_news} 条")
        
        return {
            "general_market_news": general_news[:30],
            "stock_specific_news": stock_news,
            "market_sentiment": market_sentiment,
            "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }


    def fetch_google_news(self, query: str, max_items: int = 10) -> List[Dict[str, Any]]:
        """从Google News RSS获取相关新闻"""
        try:
            import urllib.parse
            encoded_query = urllib.parse.quote(query)
            url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-US&gl=US&ceid=US:en"
            
            feed = feedparser.parse(url)
            
            if not feed.entries:
                return []
            
            news_list = []
            for entry in feed.entries[:max_items]:
                news_list.append({
                    "source": "Google News",
                    "title": entry.get("title", ""),
                    "link": entry.get("link", ""),
                    "published": entry.get("published", "")[:20] if entry.get("published") else "",
                })
            
            return news_list
        except:
            return []
    
    def fetch_stock_news(self, symbol: str, company_name: str = "") -> List[Dict[str, Any]]:
        """获取特定股票的新闻（多来源）"""
        all_news = []
        
        # 1. Finviz新闻
        try:
            finviz = self.fetch_finviz_news(symbol)
            all_news.extend(finviz[:5])
        except:
            pass
        
        # 2. Google News搜索
        try:
            query = f"{symbol} stock"
            if company_name:
                query = f"{company_name} OR {symbol} stock"
            google = self.fetch_google_news(query, max_items=5)
            all_news.extend(google)
        except:
            pass
        
        # 去重（基于标题前30个字符）
        seen = set()
        unique_news = []
        for news in all_news:
            key = news.get("title", "")[:30].lower()
            if key not in seen:
                seen.add(key)
                unique_news.append(news)
        
        return unique_news[:8]


if __name__ == "__main__":
    # 测试代码
    scraper = NewsScraper()
    
    print("\n测试RSS新闻获取:")
    rss_news = scraper.fetch_rss_news(max_items=5)
    for news in rss_news[:5]:
        print(f"  [{news['source']}] {news['title'][:60]}...")
    
    print("\n测试个股新闻 (AAPL):")
    finviz_news = scraper.fetch_finviz_news("AAPL")
    for news in finviz_news[:5]:
        print(f"  {news['title'][:60]}...")
    
    print("\n测试Google News (GOOGL):")
    google_news = scraper.fetch_google_news("GOOGL stock", 5)
    for news in google_news[:5]:
        print(f"  {news['title'][:60]}...")