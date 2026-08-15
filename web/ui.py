"""Web UI implementation: game events streamed to browsers over WebSocket.

One WebUI instance per game. All output methods serialize into JSON messages
appended to ``event_log`` (for reconnect snapshots) and broadcast to every
connected client. Human input becomes an ``input_request`` message; the
browser answers it, ``resolve_input()`` validates and completes the Future.

Single-pending assumption: the engine awaits each agent sequentially, so at
most one input Future exists at any time.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from ui.base import UI
from game.roles import ROLE_DISPLAY, TEAM_DISPLAY, Team


class Connection:
    """One browser WebSocket: an outbox queue drained by a sender task."""

    def __init__(self, websocket):
        self.websocket = websocket
        self.outbox: asyncio.Queue = asyncio.Queue()

    async def send_loop(self):
        import json
        while True:
            msg = await self.outbox.get()
            await self.websocket.send_text(json.dumps(msg, ensure_ascii=False))


@dataclass
class PendingRequest:
    id: int
    kind: str                      # "int" | "text" | "choice"
    prompt: str
    context: str = ""
    valid: list[int] | None = None
    allow_zero: bool = False
    choices: list[tuple[str, str]] = field(default_factory=list)
    future: asyncio.Future = field(default=None)  # type: ignore[assignment]

    def as_message(self) -> dict:
        msg = {
            "type": "input_request",
            "request_id": self.id,
            "kind": self.kind,
            "prompt": self.prompt,
            "context": self.context,
        }
        if self.kind == "int":
            msg["valid"] = self.valid
            msg["allow_zero"] = self.allow_zero
        elif self.kind == "choice":
            msg["choices"] = [{"value": v, "label": label} for v, label in self.choices]
        return msg


class WebUI(UI):
    def __init__(self):
        self.clients: set[Connection] = set()
        self.event_log: list[dict] = []
        self._req_seq = 0
        self.pending: PendingRequest | None = None

    # ==================== plumbing ====================

    def emit(self, msg: dict):
        """Append to the replay log and broadcast to every client."""
        msg = dict(msg)
        msg.setdefault("ts", round(time.time() * 1000))
        self.event_log.append(msg)
        for conn in self.clients:
            conn.outbox.put_nowait(msg)

    def add_client(self, conn: Connection):
        self.clients.add(conn)

    def remove_client(self, conn: Connection):
        self.clients.discard(conn)

    def snapshot(self) -> dict:
        """Full history + current pending input, for (re)connecting browsers."""
        snap = {"type": "snapshot", "events": list(self.event_log)}
        if self.pending is not None:
            snap["pending"] = self.pending.as_message()
        return snap

    # ==================== output ====================

    def text(self, msg: str, style: str = ""):
        self.emit({"type": "text", "style": style, "text": msg})

    def print_welcome(self):
        self.emit({"type": "event", "event": "welcome", "data": {}})

    def print_roles(self, players, human_id):
        self.emit({"type": "event", "event": "roles", "data": {
            "human_id": human_id,
            "players": [{"id": p.player_id, "name": p.name, "is_human": p.is_human} for p in players],
        }})

    def print_role_reveal(self, player):
        self.emit({"type": "event", "event": "role_reveal", "data": {
            "player_id": player.player_id,
            "role": player.role.value,
            "role_display": ROLE_DISPLAY.get(player.role, player.role.value),
            "team": player.team.value,
            "team_display": TEAM_DISPLAY.get(player.team, ""),
        }})

    def print_werewolf_info(self, werewolves):
        self.emit({"type": "event", "event": "werewolf_info", "data": {
            "ids": [p.player_id for p in werewolves],
        }})

    def print_night_start(self, day):
        self.emit({"type": "event", "event": "night_start", "data": {"night": day}})

    def print_day_start(self, day):
        self.emit({"type": "event", "event": "day_start", "data": {"day": day}})

    def print_night_result(self, record):
        self.emit({"type": "event", "event": "night_result", "data": {"deaths": list(record.deaths)}})

    def print_speech(self, speech):
        self.emit({"type": "event", "event": "speech", "data": {
            "day": speech.day,
            "player_id": speech.player_id,
            "player_name": speech.player_name,
            "content": speech.content,
        }})

    def print_vote_result(self, vote_counts, eliminated, votes=None, sheriff_id=None):
        data = {
            "counts": {str(pid): count for pid, count in vote_counts.items()},
            "eliminated": eliminated,
        }
        if votes is not None:
            data["votes"] = [{"voter": v, "target": t} for v, t in sorted(votes.items())]
            data["sheriff_id"] = sheriff_id
        self.emit({"type": "event", "event": "vote_result", "data": data})

    def print_vote_detail(self, votes, sheriff_id=None):
        self.emit({"type": "event", "event": "vote_detail", "data": {
            "votes": [{"voter": v, "target": t} for v, t in sorted(votes.items())],
            "sheriff_id": sheriff_id,
        }})

    def print_player_eliminated(self, player_id, reason=""):
        self.emit({"type": "event", "event": "player_eliminated", "data": {
            "player_id": player_id, "reason": reason,
        }})

    def print_game_over(self, winner):
        self.emit({"type": "event", "event": "game_over", "data": {
            "winner": winner.value if isinstance(winner, Team) else str(winner),
        }})

    def print_role_reveal_all(self, players):
        self.emit({"type": "event", "event": "role_reveal_all", "data": {
            "players": [{
                "id": p.player_id, "name": p.name,
                "role_display": ROLE_DISPLAY.get(p.role, p.role.value),
                "role": p.role.value, "team": p.team.value, "alive": p.alive,
            } for p in players],
        }})

    def print_sheriff_election_start(self):
        self.emit({"type": "event", "event": "sheriff_election_start", "data": {}})

    def print_sheriff_candidates(self, candidates):
        self.emit({"type": "event", "event": "sheriff_candidates", "data": {
            "ids": [p.player_id for p in candidates],
        }})

    def print_sheriff_result(self, winner_id, winner_name=""):
        self.emit({"type": "event", "event": "sheriff_result", "data": {
            "winner_id": winner_id, "winner_name": winner_name,
        }})

    # ==================== flow control ====================

    async def wait_start(self):
        # On the web, clicking "开始游戏" IS the confirmation — nothing to wait for.
        return

    # ==================== input primitives ====================

    async def _request(self, pending: PendingRequest):
        loop = asyncio.get_running_loop()
        pending.future = loop.create_future()
        self._req_seq += 1
        pending.id = self._req_seq
        self.pending = pending
        self.emit(pending.as_message())
        try:
            return await pending.future
        finally:
            if self.pending is pending:
                self.pending = None

    async def input_int(self, prompt, valid=None, allow_zero=False, context=""):
        if valid is not None and not valid:
            valid = None  # empty candidate list: accept any number instead of looping forever
        return await self._request(PendingRequest(
            id=0, kind="int", prompt=prompt, context=context,
            valid=valid, allow_zero=allow_zero,
        ))

    async def input_text(self, prompt, context=""):
        return await self._request(PendingRequest(id=0, kind="text", prompt=prompt, context=context))

    async def input_choice(self, prompt, choices, context=""):
        return await self._request(PendingRequest(
            id=0, kind="choice", prompt=prompt, context=context, choices=choices,
        ))

    # ==================== browser -> game ====================

    def resolve_input(self, request_id: int, value) -> tuple[bool, str]:
        """Answer the pending input_request. Returns (ok, error_message)."""
        p = self.pending
        if p is None or p.id != request_id or p.future.done():
            return False, "没有等待中的输入，或请求编号不匹配"

        if p.kind == "int":
            try:
                num = int(value)
            except (TypeError, ValueError):
                return False, "请输入有效的数字"
            if num == 0 and p.allow_zero:
                resolved: object = num
            elif p.valid is None or num in p.valid:
                resolved = num
            else:
                return False, f"无效选项，可选编号: {p.valid}"
            p.future.set_result(resolved)

        elif p.kind == "choice":
            valid_values = [v for v, _ in p.choices]
            if value not in valid_values:
                return False, "无效选项"
            p.future.set_result(value)

        else:  # text
            p.future.set_result(str(value).strip())

        self.emit({"type": "input_ack", "request_id": request_id})
        return True, ""
