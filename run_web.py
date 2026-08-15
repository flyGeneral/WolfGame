#!/usr/bin/env python3
"""Wolf Game web 入口：python3 run_web.py [--port 8000]

启动后浏览器打开 http://localhost:8000；
同一局域网的 iPad / 手机 / 其他电脑访问 http://<本机IP>:8000 也能玩。
"""

import argparse
import sys

# CLI 版相同的编码兜底
sys.stdin.reconfigure(encoding="utf-8", errors="replace")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    parser = argparse.ArgumentParser(description="WolfGame 网页版")
    parser.add_argument("--port", type=int, default=8000, help="监听端口（默认 8000）")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址（默认 0.0.0.0，局域网可访问）")
    args = parser.parse_args()

    # Check API key before booting the server (same UX as main.py)
    from ui.cli import console
    from config import API_KEY, LLM_PROVIDER, PROVIDER_NAME, MODEL, ENV_VAR_NAME
    if not API_KEY:
        console.print(f"[red]❌ 未配置 {PROVIDER_NAME} 的 API Key[/red]")
        console.print(f"[dim]请设置环境变量 {ENV_VAR_NAME}，或在 config/{LLM_PROVIDER}.py 中直接填写[/dim]")
        sys.exit(1)

    import uvicorn
    from web.server import app

    console.print(f"[info]🤖 本局 AI: {PROVIDER_NAME} · {MODEL}[/info]")
    console.print(f"[bold green]🐺 网页版启动中: http://localhost:{args.port}[/bold green]")
    console.print("[dim]局域网设备（iPad/手机/其他电脑）访问: http://<本机IP>:" + str(args.port) + "[/dim]")
    console.print("[dim]按 Ctrl+C 退出[/dim]")

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
