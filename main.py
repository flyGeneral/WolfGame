#!/usr/bin/env python3
"""Wolf Game — 狼人杀 12人局
1 human player + 11 AI players, text-based CLI interaction.
"""

import asyncio
import sys

# Fix encoding for Chinese input on macOS.
# errors='replace'：非法字节变成 � 而不是抛 UnicodeDecodeError。否则 input() 解码失败会
# 触发 _input_text 的兜底分支重新提示一次，导致"发言要输入两次"。
sys.stdin.reconfigure(encoding='utf-8', errors='replace')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from game.engine import GameEngine
from ui import cli


async def main():
    # Check API key
    from config import API_KEY, LLM_PROVIDER, PROVIDER_NAME, MODEL, ENV_VAR_NAME
    if not API_KEY:
        cli.console.print(f"[red]❌ 未配置 {PROVIDER_NAME} 的 API Key[/red]")
        cli.console.print(f"[dim]请设置环境变量 {ENV_VAR_NAME}，或在 config/{LLM_PROVIDER}.py 中直接填写[/dim]")
        cli.console.print(f"[dim]export {ENV_VAR_NAME}=your_key_here[/dim]")
        sys.exit(1)
    cli.console.print(f"[info]🤖 本局 AI: {PROVIDER_NAME} · {MODEL}[/info]")

    # Get player name
    cli.console.print("[bold]请输入你的名字:[/bold] ", end="")
    name = input().strip() or "玩家"

    # Create and run game
    engine = GameEngine(human_name=name)
    try:
        await engine.run()
    except KeyboardInterrupt:
        cli.console.print("\n[yellow]游戏已中断[/yellow]")
    except Exception as e:
        cli.console.print(f"[red]游戏出错: {e}[/red]")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
