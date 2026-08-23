"""Judge module: handles resolution of night actions and win condition checks."""

from __future__ import annotations

from game.state import GameState, NightRecord, DayRecord, Player
from game.roles import RoleType, Team


class Judge:
    """The Judge resolves game actions and determines outcomes."""

    def __init__(self, state: GameState):
        self.state = state

    def resolve_night(
        self,
        guard_target: int | None,
        werewolf_target: int | None,
        seer_target: int | None,
        witch_action: str | None,  # "save", "poison", "none"
        witch_poison_target: int | None,
    ) -> NightRecord:
        """Resolve all night actions and determine deaths."""
        record = NightRecord(
            night=self.state.day_number,
            guard_target=guard_target,
            werewolf_target=werewolf_target,
            witch_action=witch_action or "none",
            witch_poison_target=witch_poison_target,
            seer_target=seer_target,
        )

        # Update guard state
        if guard_target is not None:
            self.state.guard_last_protected = guard_target

        # Determine werewolf kill death
        # Guard protects against werewolf kill
        werewolf_kill = set()
        if werewolf_target is not None:
            if werewolf_target != guard_target:
                werewolf_kill.add(werewolf_target)
                self.state.kill_player(werewolf_target)

        # Witch save (解药) — 12人局女巫全程不可自救（京城大师赛规则）
        witch_save_target = None
        if witch_action == "save" and self.state.witch_has_save:
            self.state.witch_has_save = False
            if werewolf_target is not None:
                # 检查是否自救
                witch_player = self.state.get_players_by_role(RoleType.WITCH)
                witch_id = witch_player[0].player_id if witch_player else None
                if witch_id == werewolf_target:
                    # 不可自救，解药浪费
                    record.witch_action = "none"
                else:
                    witch_save_target = werewolf_target
                    # Revive if killed by werewolves
                    if werewolf_target in werewolf_kill:
                        werewolf_kill.discard(werewolf_target)
                        player = self.state.get_player(werewolf_target)
                        if player:
                            player.alive = True

        # 奶穿: 守卫守护 + 女巫解药同目标 → 该玩家死亡
        if guard_target is not None and witch_save_target is not None and guard_target == witch_save_target:
            self.state.kill_player(guard_target)
            werewolf_kill.add(guard_target)

        # Witch poison (毒药) — 目标必须是存活玩家（含女巫自己），否则视为未用药不扣药
        if witch_action == "poison" and self.state.witch_has_poison:
            if witch_poison_target is not None and self.state.is_alive(witch_poison_target):
                self.state.witch_has_poison = False
                self.state.kill_player(witch_poison_target)
                if witch_poison_target not in record.deaths:
                    record.deaths.append(witch_poison_target)
                # Hunter poisoned by witch cannot shoot
                target = self.state.get_player(witch_poison_target)
                if target and target.role == RoleType.HUNTER:
                    self.state.hunter_can_shoot = False

        # Add werewolf kills to deaths
        for pid in werewolf_kill:
            if pid in record.deaths:
                continue  # 毒刀同目标/奶穿已计入，去重避免死讯公布两遍
            record.deaths.append(pid)
            # Hunter killed by werewolves CAN shoot (unless also poisoned by witch)
            target = self.state.get_player(pid)
            if target and target.role == RoleType.HUNTER:
                if not (witch_action == "poison" and witch_poison_target == pid):
                    self.state.hunter_can_shoot = True

        # Seer result
        if seer_target is not None:
            target = self.state.get_player(seer_target)
            if target:
                record.seer_result = "evil" if target.team == Team.EVIL else "good"

        self.state.night_history.append(record)
        self.state.night_record = record
        return record

    def resolve_day_vote(self, votes: dict[int, int]) -> tuple[int | None, int | None]:
        """
        Resolve day voting. Returns (eliminated_id, hunter_shot_id).
        votes: {voter_id: target_id}  target_id=0 means skip
        """
        # Count votes for each target
        vote_counts: dict[int, int] = {}
        for target_id in votes.values():
            if target_id > 0:  # skip the "skip" votes
                vote_counts[target_id] = vote_counts.get(target_id, 0) + 1

        if not vote_counts:
            return None, None  # all skipped

        # Find the player with most votes
        max_votes = max(vote_counts.values())
        top_candidates = [pid for pid, count in vote_counts.items() if count == max_votes]

        # If tie, no elimination (or pick randomly; we choose no elimination for simplicity)
        if len(top_candidates) != 1:
            return None, None

        eliminated_id = top_candidates[0]
        self.state.kill_player(eliminated_id)

        record = self.state.day_record
        if record:
            record.eliminated = eliminated_id

        # Hunter ability: if hunter is eliminated by vote, they can shoot
        eliminated_player = self.state.get_player(eliminated_id)
        hunter_shot = None
        if eliminated_player and eliminated_player.role == RoleType.HUNTER and self.state.hunter_can_shoot:
            # Hunter will shoot (handled externally by asking the hunter player)
            pass

        # Check if hunter died and can shoot
        # This is returned so the engine can handle the hunter's shot
        if eliminated_player and eliminated_player.role == RoleType.HUNTER and self.state.hunter_can_shoot:
            return eliminated_id, "hunter_shoot_needed"  # type: ignore

        return eliminated_id, None

    def check_game_over(self) -> Team | None:
        return self.state.check_win()
