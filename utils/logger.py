"""Game event logger: records all events for summary generation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from game.roles import RoleType, ROLE_DISPLAY


@dataclass
class GameEvent:
    """A single game event."""
    day: int  # 0 = setup, 1+ = day/night cycle
    phase: str  # "setup", "night", "day", "vote", "end"
    description: str
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


class GameLogger:
    """Records all game events for later summary generation."""

    def __init__(self):
        self.events: list[GameEvent] = []
        self.start_time = datetime.now()

    def log(self, day: int, phase: str, description: str):
        self.events.append(GameEvent(day=day, phase=phase, description=description))

    def log_setup(self, players: list):
        """Log initial role distribution."""
        for p in players:
            role_name = ROLE_DISPLAY.get(p.role, p.role.value)
            self.log(0, "setup", f"{p.player_id} 号 {p.name} 的身份是【{role_name}】{'（人类玩家）' if p.is_human else ''}")

    def log_night_action(self, day: int, player_id: int, action: str, detail: str = ""):
        self.log(day, "night", f"{player_id} 号 {action}{' — ' + detail if detail else ''}")

    def log_night_result(self, day: int, deaths: list[int]):
        if deaths:
            for d in deaths:
                self.log(day, "night", f"{d} 号玩家在夜晚死亡")
        else:
            self.log(day, "night", "平安夜，没有人死亡")

    def log_day_speech(self, day: int, player_id: int, player_name: str, content: str):
        self.log(day, "day", f"{player_name} 发言: \"{content}\"")

    def log_day_vote(self, day: int, voter_id: int, target_id: int):
        if target_id == 0:
            self.log(day, "vote", f"{voter_id} 号投了弃票")
        else:
            self.log(day, "vote", f"{voter_id} 号投票给 {target_id} 号")

    def log_day_elimination(self, day: int, player_id: int):
        self.log(day, "vote", f"{player_id} 号玩家被投票淘汰")

    def log_hunter_shoot(self, day: int, hunter_id: int, target_id: int):
        self.log(day, "vote", f"猎人 {hunter_id} 号开枪带走了 {target_id} 号")

    def log_game_end(self, winner: str, players: list):
        self.log(99, "end", f"游戏结束，{winner}获胜")
        for p in players:
            role_name = ROLE_DISPLAY.get(p.role, p.role.value)
            self.log(99, "end", f"{p.player_id} 号 {p.name}: 【{role_name}】{'存活' if p.alive else '死亡'}")

    def get_summary_data(self) -> dict:
        """Return all data needed for summary generation."""
        return {
            "start_time": self.start_time.isoformat(),
            "events": [{"day": e.day, "phase": e.phase, "desc": e.description, "time": e.timestamp}
                        for e in self.events],
        }
