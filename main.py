# -*- coding: utf-8 -*-
"""
Stock Agent 主程序
每天运行，自动分析美股并生成网页报告
"""
import sys
import os

# 设置编码
if sys.platform == 'win32':
    os.system('chcp 65001 >nul 2>&1')
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'replace')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'replace')

from datetime import datetime
from config import WATCHLIST, DEEPSEEK_API_KEY, OPENAI_API_KEY
from stock_agent import StockAnalysisAgent


def print_banner():
    """打印横幅"""
    print("""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║   📈 Stock Agent - 美股分析系统                               ║
║                                                              ║
║   • 自动获取股票数据和新闻                                     ║
║   • AI智能分析基本面/估值/风险                                 ║
║   • 生成精美网页报告                                           ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """)
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Python: {sys.version.split()[0]}")


def check_config():
    """检查配置"""
    print("\n" + "="*60)
    print("检查配置")
    print("="*60)
    
    # 检查API
    if not DEEPSEEK_API_KEY and not OPENAI_API_KEY:
        print("\n  ❌ 错误: 未配置AI API密钥!")
        print("  请在 config.py 中配置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY")
        return False
    
    api_name = "DeepSeek" if DEEPSEEK_API_KEY else "OpenAI"
    print(f"  ✓ API: {api_name}")
    
    # 检查股票列表
    if not WATCHLIST:
        print("\n  ❌ 错误: 股票列表为空!")
        return False
    
    print(f"  ✓ 股票: {len(WATCHLIST)} 只")
    
    # 预估时间
    est_time = len(WATCHLIST) * 15 + 60  # 每只股票约15秒 + 60秒固定开销
    print(f"  ✓ 预估时间: {est_time // 60}分{est_time % 60}秒")
    
    return True


def show_watchlist():
    """显示股票列表"""
    print("\n" + "="*60)
    print("股票列表")
    print("="*60)
    
    # 分列显示
    cols = 3
    for i in range(0, len(WATCHLIST), cols):
        row = WATCHLIST[i:i+cols]
        print("  " + "  ".join(f"{j+1:2}. {s:<8}" for j, s in enumerate(row, i)))


def main():
    """主函数"""
    print_banner()
    
    if not check_config():
        sys.exit(1)
    
    show_watchlist()
    
    print("\n" + "="*60)
    print("开始分析...")
    print("="*60)
    
    try:
        agent = StockAnalysisAgent(WATCHLIST)
        result = agent.run()
        
        # 完成信息
        print("\n" + "="*60)
        print("运行结果")
        print("="*60)
        print(f"  ✓ 分析股票: {len(WATCHLIST)} 只")
        print(f"  ✓ 报告位置: reports/ 目录")
        
        errors = result.get('errors', [])
        if errors:
            print(f"  ⚠ 警告: {len(errors)} 个问题")
            for e in errors[:3]:
                print(f"    - {e[:60]}...")
        
        print("\n  📊 报告已在浏览器中打开")
        print("="*60)
        
    except KeyboardInterrupt:
        print("\n\n  用户取消")
        sys.exit(0)
    except Exception as e:
        print(f"\n  ❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
