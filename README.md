# 📈 Stock Agent - 美股资讯AI分析系统

每天运行一次，自动获取股票数据、新闻资讯，使用 AI 智能分析，生成精美的网页报告。

## ✨ 功能特点

- 🔍 **多数据源**: Yahoo Finance、Finnhub、Alpha Vantage 等多个数据源聚合
- 📰 **新闻聚合**: RSS 新闻源、Finviz、Google News、Tavily AI搜索
- 🤖 **AI 分析**: 支持 DeepSeek / OpenAI，基本面+消息面智能分析
- 📊 **精美报告**: 生成可分享的 HTML 网页报告
- 💼 **投资组合**: 整体持仓分析和操作建议

## 🚀 快速开始

### 1. 安装依赖

```bash
# 创建虚拟环境（推荐）
python -m venv venv

# 激活虚拟环境
# Windows:
.\venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置 API 密钥

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，填入你的 API 密钥
```

**必须配置（至少一个）:**
| API | 用途 | 获取地址 |
|-----|------|----------|
| `DEEPSEEK_API_KEY` | AI分析 (推荐，便宜) | https://platform.deepseek.com/ |
| `OPENAI_API_KEY` | AI分析 (备选) | https://platform.openai.com/api-keys |

**推荐配置（提升数据质量）:**
| API | 用途 | 免费额度 | 获取地址 |
|-----|------|---------|----------|
| `FINNHUB_API_KEY` | PE/评级/目标价 | 60次/分钟 | https://finnhub.io/register |
| `TAVILY_API_KEY` | AI联网搜索 | 1000次/月 | https://tavily.com |
| `NEWS_API_KEY` | 新闻聚合 | 100次/天 | https://newsapi.org/ |
| `ALPHA_VANTAGE_API_KEY` | 股票数据 | 25次/天 | https://www.alphavantage.co/ |

### 3. 自定义股票列表

编辑 `config.py` 中的 `WATCHLIST`:

```python
WATCHLIST = [
    "GOOGL",  # 谷歌
    "NVDA",   # 英伟达
    "TSLA",   # 特斯拉
    # 添加更多...
]
```

### 4. 运行

**方式一：双击运行（Windows）**
```
直接双击 run.bat 文件
```

**方式二：命令行运行**
```bash
python main.py
```

## 📁 项目结构

```
Stock Agent/
├── main.py              # 主程序入口
├── config.py            # 配置文件（股票列表等）
├── stock_agent.py       # Agent 核心逻辑
├── data_fetcher.py      # 股票数据获取（多数据源）
├── news_scraper.py      # 新闻爬取
├── .env.example         # 环境变量模板
├── .env                 # 你的 API 密钥（不要提交到Git！）
├── .gitignore           # Git 忽略规则
├── requirements.txt     # Python 依赖
├── run.bat              # Windows 快捷运行脚本
└── reports/             # 生成的报告目录
    └── stock_report_xxx.html
```

## 💰 费用估算

| 项目 | 费用 |
|------|------|
| DeepSeek API | 分析15只股票约 ¥0.05（5分钱） |
| OpenAI GPT-4o-mini | 分析15只股票约 $0.01 |
| 其他数据源 | 免费 |

## 📋 运行效果

1. ✅ 自动获取所有关注股票的实时数据
2. ✅ 自动抓取相关新闻（RSS + Finviz + 联网搜索）
3. ✅ AI 分析每只股票的基本面、估值、风险
4. ✅ 生成投资组合整体分析和建议
5. ✅ 生成精美 HTML 网页报告
6. ✅ 自动在浏览器中打开报告

## ⏰ 每日使用建议

1. 每天早上 8-9 点运行（美股收盘后）
2. 查看生成的 HTML 报告
3. 根据 AI 建议做出投资决策

## 🔧 设置定时任务（可选）

### Windows 任务计划程序

1. 打开「任务计划程序」
2. 创建基本任务
3. 设置每天早上 8:00 触发
4. 操作：启动程序
   - 程序：`python.exe` 或虚拟环境中的 python
   - 参数：`main.py`
   - 起始于：项目目录路径

### macOS/Linux (cron)

```bash
# 编辑 crontab
crontab -e

# 添加定时任务（每天早上8点运行）
0 8 * * * cd /path/to/stock-agent && ./venv/bin/python main.py
```

## 🔒 安全说明

- ⚠️ **永远不要**将 `.env` 文件提交到 Git
- ⚠️ **永远不要**在代码中硬编码 API 密钥
- ✅ 已配置 `.gitignore` 自动排除敏感文件
- ✅ 使用 `.env.example` 作为模板分享配置结构

## ⚠️ 免责声明

本工具生成的分析报告仅供参考，**不构成任何投资建议**。
股市有风险，投资需谨慎。请在做出投资决策前咨询专业金融顾问。

---

**Happy Investing!** 🚀
