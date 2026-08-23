from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from game.roles import RoleType, Team


class GamePhase(Enum):
    SETUP = "setup"
    SHERIFF_ELECTION = "sheriff_election"
    NIGHT = "night"
    DAY_DISCUSSION = "day_discussion"
    DAY_VOTE = "day_vote"
    GAME_OVER = "game_over"


@dataclass
class Player:
    player_id: int
    name: str
    role: RoleType
    team: Team
    alive: bool = True
    is_human: bool = False

    def __str__(self):
        return f"[{self.player_id}] {self.name}"


@dataclass
class Speech:
    day: int
    player_id: int
    player_name: str
    content: str


@dataclass
class Vote:
    day: int
    voter_id: int
    target_id: int  # 0 = skip


@dataclass
class NightRecord:
    night: int
    guard_target: Optional[int] = None
    werewolf_target: Optional[int] = None
    witch_action: Optional[str] = None  # "save", "poison", "none"
    witch_poison_target: Optional[int] = None
    seer_target: Optional[int] = None
    seer_result: Optional[str] = None  # "good" or "evil"
    deaths: list[int] = field(default_factory=list)

    @property
    def summary(self) -> str:
        parts = []
        if self.guard_target:
            parts.append(f"守卫守护了 {self.guard_target} 号玩家")
        if self.werewolf_target:
            parts.append(f"狼人击杀了 {self.werewolf_target} 号玩家")
        if self.seer_target is not None and self.seer_result:
            parts.append(f"预言家查验了 {self.seer_target} 号玩家（{self.seer_result}）")
        if self.witch_action == "save":
            parts.append(f"女巫使用了解药")
        elif self.witch_action == "poison":
            parts.append(f"女巫使用了毒药，毒杀了 {self.witch_poison_target} 号玩家")
        if self.deaths:
            parts.append(f"死亡: {self.deaths}")
        return " | ".join(parts) if parts else "无事发生"


@dataclass
class DayRecord:
    day: int
    speeches: list[Speech] = field(default_factory=list)
    votes: list[Vote] = field(default_factory=list)
    eliminated: Optional[int] = None
    hunter_shot: Optional[int] = None
    # LLM-generated per-player stance summary of this day's public discussion.
    # Carried into later days' AI context as cross-day memory (see _build_game_context).
    summary: Optional[str] = None


@dataclass
class GameState:
    players: list[Player] = field(default_factory=list)
    phase: GamePhase = GamePhase.SETUP
    day_number: int = 0  # increments each day+night cycle
    round_number: int = 0  # for tracking within a phase
    current_speaker: int = 0

    # Night state
    night_record: Optional[NightRecord] = None

    # Day state
    day_record: Optional[DayRecord] = None

    # History
    night_history: list[NightRecord] = field(default_factory=list)
    day_history: list[DayRecord] = field(default_factory=list)

    # Witch state
    witch_has_save: bool = True
    witch_has_poison: bool = True

    # Guard state
    guard_last_protected: Optional[int] = None

    # Hunter state
    hunter_can_shoot: bool = True

    # Sheriff
    sheriff_id: Optional[int] = None

    # Sheriff election speeches (day-1 campaign + PK), persisted for AI memory & 战报
    campaign_speeches: list[Speech] = field(default_factory=list)
    election_summary: Optional[str] = None

    # 竞选被单爆暂停后的续办状态（京城大师赛：单爆暂停竞选，次日续办；双爆吞警徽）
    election_suspended: bool = False
    election_pending_candidates: list[int] = field(default_factory=list)  # 仍在警上的候选人
    election_withdrawn: list[int] = field(default_factory=list)  # 已退水者（失去本环节投票权）

    # Werewolf self-detonation (自爆) tracking
    werewolf_exploded_count: int = 0  # count during sheriff election
    exploded_players: list[int] = field(default_factory=list)  # 自爆出局者（公开翻牌，确认为狼人）

    # Last words (遗言) tracking
    last_words_given: list[int] = field(default_factory=list)  # players who gave last words

    # First night death flag (for 遗言 rule)
    is_first_night: bool = True

    # Winner
    winner: Optional[Team] = None

    def get_player(self, player_id: int) -> Optional[Player]:
        for p in self.players:
            if p.player_id == player_id:
                return p
        return None

    def get_alive_players(self) -> list[Player]:
        return [p for p in self.players if p.alive]

    def get_alive_ids(self) -> list[int]:
        return [p.player_id for p in self.players if p.alive]

    def get_players_by_role(self, role: RoleType) -> list[Player]:
        return [p for p in self.players if p.role == role]

    def get_werewolves(self) -> list[Player]:
        return self.get_players_by_role(RoleType.WEREWOLF)

    def get_alive_werewolves(self) -> list[Player]:
        return [p for p in self.get_werewolves() if p.alive]

    def check_win(self) -> Optional[Team]:
        """Return winning team, or None if game continues.
        屠边规则: 狼人杀光所有神或所有民即赢; 好人放逐所有狼即赢."""
        alive = self.get_alive_players()
        alive_werewolves = [p for p in alive if p.team == Team.EVIL]

        # 好人胜利: 所有狼人被放逐
        if len(alive_werewolves) == 0:
            return Team.GOOD

        # 狼人屠边: 杀光所有神职 或 杀光所有平民
        alive_gods = [p for p in alive if p.team == Team.GOOD and p.role != RoleType.VILLAGER]
        alive_villagers = [p for p in alive if p.role == RoleType.VILLAGER]
        if len(alive_gods) == 0 or len(alive_villagers) == 0:
            return Team.EVIL

        return None

    def kill_player(self, player_id: int) -> bool:
        """Mark a player as dead. Returns True if successful."""
        player = self.get_player(player_id)
        if player and player.alive:
            player.alive = False
            return True
        return False

    def is_alive(self, player_id: int) -> bool:
        player = self.get_player(player_id)
        return player is not None and player.alive
