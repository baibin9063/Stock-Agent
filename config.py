"""
Stock Agent 配置文件
从环境变量加载敏感配置，保护 API 密钥安全
"""
import os
from dotenv import load_dotenv

# 加载 .env 文件中的环境变量
load_dotenv()

# ==================== API 配置（从环境变量读取） ====================

# DeepSeek API (推荐，中国用户友好，价格便宜)
# 获取地址: https://platform.deepseek.com/
# 费用: 约￥1/1M tokens
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")

# OpenAI API (备选)
# 获取地址: https://platform.openai.com/api-keys
# 费用: GPT-4o-mini 约 $0.15/1M输入 + $0.60/1M输出
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# NewsAPI (新闻聚合，可选)
# 获取地址: https://newsapi.org/
# 免费额度: 100次/天
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# Alpha Vantage (更详细的股票数据，可选)
# 获取地址: https://www.alphavantage.co/support/#api-key
# 免费额度: 25次/天
ALPHA_VANTAGE_API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY", "")

# Financial Modeling Prep API (可选)
# 获取地址: https://site.financialmodelingprep.com/developer/docs/
# 免费额度: 250次/天
FMP_API_KEY = os.getenv("FMP_API_KEY", "")

# Finnhub API (免费，获取PE/评级/目标价)
# 获取地址: https://finnhub.io/register
# 免费额度: 60次/分钟
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "")

# Tavily API (AI联网搜索)
# 获取地址: https://tavily.com
# 免费额度: 1000次/月
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

# ==================== 股票关注列表 ====================
# 在这里添加你关注的股票代码
WATCHLIST = [
    # 科技巨头
    "GOOGL",  # 谷歌
    "NVDA",   # 英伟达
    "META",   # Meta (Facebook)
    "TSLA",   # 特斯拉
    
    # 生物科技
    "RXRX",   # Recursion Pharmaceuticals
    "ABCL",   # AbCellera Biologics
    "DNLI",   # Denali Therapeutics
    "ILMN",   # Illumina
    
    # 中概股
    "BABA",   # 阿里巴巴
    
    # 其他
    "DXYZ",   # Destiny Tech100
    "CRWV",   # Crowdstrike
    "RKLB",   # Rocket Lab
    "OKLO",   # Oklo
    "BLSH",   # Blesh
    "INTC",   # Intel
    
    # 可以继续添加更多...
]

# ==================== 输出配置 ====================
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./reports")
OUTPUT_FORMAT = "html"  # html 或 markdown

# ==================== 网络配置 ====================
# 代理配置 (如果需要翻墙访问外部API)
HTTP_PROXY = os.getenv("HTTP_PROXY", "")
HTTPS_PROXY = os.getenv("HTTPS_PROXY", "")

# 请求重试配置
MAX_RETRIES = 3        # 最大重试次数
RETRY_DELAY = 2        # 重试间隔（秒）
REQUEST_TIMEOUT = 30   # 请求超时时间（秒）

# 请求延迟配置（避免被限速）
REQUEST_DELAY = 3.0    # 每次请求之间的延迟（秒）- 增加到3秒避免yfinance限速

# ==================== 新闻源配置 ====================
# RSS新闻源（免费）
RSS_FEEDS = {
    "yahoo_finance": "https://finance.yahoo.com/news/rssindex",
    "cnbc": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "bloomberg": "https://feeds.bloomberg.com/markets/news.rss",
    "marketwatch": "https://feeds.marketwatch.com/marketwatch/topstories/",
    "seeking_alpha": "https://seekingalpha.com/market_currents.xml",
    "investopedia": "https://www.investopedia.com/feedbuilder/feed/getfeed?feedName=rss_headline",
}

# ==================== 报告配置 ====================
# 是否自动在浏览器中打开报告
AUTO_OPEN_BROWSER = True

# 报告服务器端口（用于本地预览）
REPORT_SERVER_PORT = 8888
