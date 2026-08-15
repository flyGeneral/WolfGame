"""FastAPI server: hosts one game in a background task, streams events over WS.

Run with:  python3 run_web.py
"""

from __future__ import annotations

import asyncio
import traceback
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from web.ui import WebUI, Connection

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="WolfGame")

# Single-game state (one human per game, one game per process)
webui: WebUI | None = None
game_task: asyncio.Task | None = None


def game_status() -> str:
    if game_task is None:
        return "idle"
    return "ended" if game_task.done() else "running"


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/state")
async def api_state():
    return JSONResponse({"status": game_status()})


def _start_game(name: str):
    """Spawn the game task. Idempotent: a second start is rejected."""
    global webui, game_task
    if game_status() == "running":
        if webui:
            webui.emit({"type": "error", "message": "游戏已在进行中，请继续当前对局"})
        return

    old_ui, webui = webui, WebUI()
    if old_ui is not None:
        # Carry connected browsers over to the new game's hub (restart flow)
        for conn in list(old_ui.clients):
            old_ui.remove_client(conn)
            webui.add_client(conn)

    async def _run():
        from game.engine import GameEngine
        engine = GameEngine(human_name=name, ui=webui)
        try:
            await engine.run()
        except Exception as e:  # noqa: BLE001 — surface game crashes to the page
            webui.emit({"type": "error", "message": f"游戏出错: {e}"})
            traceback.print_exc()
        finally:
            webui.emit({"type": "status", "status": "game_ended", "message": "对局已结束"})

    game_task = asyncio.create_task(_run())
    webui.emit({"type": "status", "status": "game_started", "message": f"游戏开始，玩家：{name}"})


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    global webui
    await ws.accept()
    conn = Connection(ws)

    # No game yet (fresh server): create a lightweight hub so late joiners can
    # still receive the error/status messages emitted by _start_game.
    if webui is None:
        webui = WebUI()

    webui.add_client(conn)
    sender = asyncio.create_task(conn.send_loop())

    # Replay everything this client missed (reconnect / second device / refresh)
    await ws.send_text(_json(webui.snapshot()))

    try:
        while True:
            msg = await ws.receive_json()
            mtype = msg.get("type")
            if mtype == "start":
                _start_game(str(msg.get("name") or "玩家").strip() or "玩家")
            elif mtype == "input":
                ok, err = webui.resolve_input(int(msg.get("request_id", 0)), msg.get("value"))
                if not ok:
                    webui.emit({"type": "input_error",
                                "request_id": msg.get("request_id"),
                                "message": err})
            # "ping" and anything else: ignored
    except WebSocketDisconnect:
        pass
    finally:
        webui.remove_client(conn)
        sender.cancel()


def _json(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)
