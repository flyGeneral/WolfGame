from __future__ import annotations

from game.state import Player, GameState
from game.roles import RoleType


class BasePlayer:
    """Base class for all players (human and AI)."""

    def __init__(self, player: Player, state: GameState):
        self.player = player
        self.state = state

    @property
    def player_id(self) -> int:
        return self.player.player_id

    @property
    def role(self) -> RoleType:
        return self.player.role

    @property
    def is_alive(self) -> bool:
        return self.player.alive

    # ——— Night ———
    async def act_at_night(self) -> dict:
        raise NotImplementedError

    # ——— Werewolf night discussion (狼队讨论/定刀，两阶段) ———
    async def wolf_suggest(self, suggestions: list[dict]) -> dict:
        """Discussion round: propose a kill target + reasoning.
        suggestions = teammates' takes so far: [{"player_id", "target", "reasoning"}].
        Return {"target": int | None, "reasoning": str}."""
        raise NotImplementedError

    async def wolf_vote_kill(self, suggestions: list[dict]) -> int:
        """Final knife vote AFTER the discussion round (all suggestions visible).
        Return target player_id, or 0 for no strong opinion."""
        raise NotImplementedError

    # ——— Day ———
    async def speak_at_day(self, previous_speeches: list) -> str:
        raise NotImplementedError

    async def vote_at_day(self, speeches: list) -> int:
        raise NotImplementedError

    # ——— Sheriff election ———
    async def run_for_sheriff(self) -> bool:
        """Return True = 上警 (run), False = 警下 (don't run)."""
        raise NotImplementedError

    async def speak_for_sheriff(self, previous_speeches: list) -> str:
        """Return sheriff campaign speech."""
        raise NotImplementedError

    async def withdraw_from_sheriff(self, speeches: list) -> bool:
        """Return True = 退水 (withdraw from election)."""
        raise NotImplementedError

    async def vote_for_sheriff(self, speeches: list, candidates: list[int]) -> int:
        """Vote for sheriff. Only called for 警下 players."""
        raise NotImplementedError

    # ——— Werewolf self-detonation (自爆) ———
    async def decide_explode(self) -> bool:
        """Return True to self-detonate. Werewolf only."""
        return False

    # ——— Last words (遗言) ———
    async def give_last_words(self) -> str:
        """Give last words when eliminated."""
        raise NotImplementedError

    # ——— Sheriff badge passing ———
    async def pass_sheriff_badge(self) -> int:
        """Pass badge to player_id, or 0 to tear up (撕警徽)."""
        raise NotImplementedError

    # ——— Sheriff: choose speaking direction ———
    async def choose_speak_direction(self, death_player_id: int | None) -> str:
        """Return 'left' (死左) or 'right' (死右)."""
        raise NotImplementedError
