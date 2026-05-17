#!/usr/bin/env python3
"""Wolf Game — 狼人杀 12人局
1 human player + 11 AI players, text-based CLI interaction.
"""

import asyncio
import sys

# Fix encoding for Chinese input on macOS
sys.stdin.reconfigure(encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')

from game.engine import GameEngine
from ui import cli


async def main():
    # Check API key
    from config import DEEPSEEK_API_KEY
    if not DEEPSEEK_API_KEY:
        cli.console.print("[red]❌ 请设置环境变量 DEEPSEEK_API_KEY[/red]")
        cli.console.print("[dim]export DEEPSEEK_API_KEY=your_key_here[/dim]")
        sys.exit(1)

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
