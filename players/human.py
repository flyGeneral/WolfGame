"""Human player: interactive input via the injected UI (CLI or web)."""

from __future__ import annotations

from players.base import BasePlayer
from ui.base import UI
from game.state import Player, GameState, Speech
from game.roles import RoleType, ROLE_DISPLAY


class HumanPlayer(BasePlayer):
    """Human player controlled via the injected UI."""

    def __init__(self, player: Player, state: GameState, ui: UI | None = None):
        super().__init__(player, state)
        # Fall back to CLI so the class stays usable standalone (tests etc.)
        if ui is None:
            from ui.cli import CliUI
            ui = CliUI()
        self._ui = ui

    def _separator(self):
        self._ui.text("─" * 40, style="system")

    # ==================== Night ====================

    async def act_at_night(self) -> dict:
        self._separator()
        self._ui.text(f"🌙 第 {self.state.day_number} 夜", style="phase")
        self._ui.text(f"你的身份: {ROLE_DISPLAY.get(self.role)}", style="warn")

        alive_ids = self.state.get_alive_ids()

        if self.role == RoleType.WEREWOLF:
            werewolves = [p.player_id for p in self.state.get_alive_werewolves() if p.player_id != self.player_id]
            self._ui.text(f"你的狼队友: {werewolves}")
            valid_targets = [i for i in alive_ids if i not in [p.player_id for p in self.state.get_alive_werewolves()]]
            self._ui.text(f"可击杀目标: {valid_targets}")
            target = await self._ui.input_int(
                "请选择要击杀的目标编号 (输入 0 表示不击杀): ",
                valid=valid_targets, allow_zero=True, context="夜晚 · 狼人击杀",
            )
            return {"action": "kill", "target": target if target > 0 else None}

        elif self.role == RoleType.SEER:
            valid_targets = [i for i in alive_ids if i != self.player_id]
            # Exclude already-checked
            already = set()
            for nr in self.state.night_history:
                if nr.seer_target is not None:
                    already.add(nr.seer_target)
            valid_targets = [i for i in valid_targets if i not in already]
            self._ui.text(f"可查验目标: {valid_targets}")
            target = await self._ui.input_int(
                "请选择要查验的目标编号: ",
                valid=valid_targets, context="夜晚 · 预言家查验",
            )
            return {"action": "check", "target": target}

        elif self.role == RoleType.WITCH:
            werewolf_target = None
            if self.state.night_record:
                werewolf_target = self.state.night_record.werewolf_target

            self._ui.text(f"今晚狼人击杀了 {werewolf_target} 号玩家", style="death")
            self._ui.text(f"解药: {'✅ 可用' if self.state.witch_has_save else '❌ 已用'}")
            self._ui.text(f"毒药: {'✅ 可用' if self.state.witch_has_poison else '❌ 已用'}")
            self._ui.text("⚠️ 12人局女巫全程不可自救！", style="info")

            action = await self._ui.input_choice(
                "请选择行动:",
                [
                    ("save", "使用解药救人"),
                    ("poison", "使用毒药杀人"),
                    ("none", "不使用药"),
                ],
                context="夜晚 · 女巫用药",
            )

            if action == "poison":
                target = await self._ui.input_int(
                    f"请选择毒杀目标 (从 {[i for i in alive_ids if i != self.player_id]} 中选择): ",
                    valid=[i for i in alive_ids if i != self.player_id],
                    context="夜晚 · 女巫毒杀",
                )
                return {"action": "poison", "poison_target": target}
            elif action == "save":
                return {"action": "save", "poison_target": None}
            else:
                return {"action": "none", "poison_target": None}

        elif self.role == RoleType.GUARD:
            if self.state.is_first_night and self.state.day_number == 1:
                self._ui.text("首夜守卫应空守（避免奶穿）", style="info")
                return {"action": "protect", "target": None}

            last = self.state.guard_last_protected
            valid_targets = [i for i in alive_ids if i != last]
            self._ui.text(f"可守护目标: {valid_targets}")
            if last:
                self._ui.text(f"⚠️  不能守护上一晚守护过的 {last} 号玩家", style="warn")
            self._ui.text("注意：如果你守护的人和女巫解药同一人，该玩家会死亡（奶穿）！", style="info")
            target = await self._ui.input_int(
                "请选择要守护的目标编号 (输入 0 表示空守): ",
                valid=valid_targets, allow_zero=True, context="夜晚 · 守卫守护",
            )
            return {"action": "protect", "target": target if target > 0 else None}

        else:
            self._ui.text("你是村民，夜晚不需要行动。")
            return {"action": "none"}

    # ==================== Werewolf Night Discussion ====================

    async def wolf_suggest(self, suggestions: list[dict]) -> dict:
        self._separator()
        self._ui.text(f"🌙 第 {self.state.day_number} 夜 · 狼队讨论轮", style="phase")
        self._ui.text(f"你的身份: {ROLE_DISPLAY.get(self.role)}", style="warn")

        teammates = [p.player_id for p in self.state.get_alive_werewolves() if p.player_id != self.player_id]
        self._ui.text(f"你的狼队友: {teammates}", style="red")

        if suggestions:
            self._ui.text("队友的意见:", style="red")
            for s in suggestions:
                if s.get("target"):
                    self._ui.text(f"  {s['player_id']} 号建议刀 {s['target']} 号: {s['reasoning'] or '（未给理由）'}", style="red")
                else:
                    self._ui.text(f"  {s['player_id']} 号暂无倾向: {s['reasoning'] or ''}", style="red")
        else:
            self._ui.text("你是第一个表态的，还没有队友意见。", style="red")

        alive_ids = self.state.get_alive_ids()
        valid_targets = [i for i in alive_ids if i not in [p.player_id for p in self.state.get_alive_werewolves()]]
        self._ui.text(f"可击杀目标: {valid_targets}")

        target = await self._ui.input_int(
            "你建议刀几号 (输入 0 表示暂无倾向): ",
            valid=valid_targets, allow_zero=True,
            context="夜晚 · 狼队讨论（建议）",
        )
        reasoning = await self._ui.input_text(
            "一句话说明理由 (直接回车跳过): ",
            context="夜晚 · 狼队讨论（理由）",
        )
        return {"target": target if target > 0 else None, "reasoning": reasoning}

    async def wolf_vote_kill(self, suggestions: list[int]) -> int:
        self._separator()
        self._ui.text(f"🌙 第 {self.state.day_number} 夜 · 狼队定刀轮", style="phase")
        self._ui.text("讨论结束，全部意见如下:", style="red")
        for s in suggestions:
            if s.get("target"):
                self._ui.text(f"  {s['player_id']} 号建议刀 {s['target']} 号: {s['reasoning'] or '（未给理由）'}", style="red")
            else:
                self._ui.text(f"  {s['player_id']} 号暂无倾向", style="red")

        alive_ids = self.state.get_alive_ids()
        valid_targets = [i for i in alive_ids if i not in [p.player_id for p in self.state.get_alive_werewolves()]]
        self._ui.text(f"可击杀目标: {valid_targets}")

        target = await self._ui.input_int(
            "请投出你最终想刀的目标 (输入 0 表示跟随多数): ",
            valid=valid_targets, allow_zero=True,
            context="夜晚 · 狼队定刀",
        )
        return target

    # ==================== Day ====================

    async def speak_at_day(self, previous_speeches: list[Speech]) -> str:
        self._separator()
        self._ui.text(f"☀️  第 {self.state.day_number} 天 — 发言环节", style="phase")
        self._ui.text(f"你的身份: {ROLE_DISPLAY.get(self.role)}", style="warn")

        if self.state.sheriff_id == self.player_id:
            self._ui.text("🏅 你是警长，你将在最后发言（归票）", style="warn")

        if previous_speeches:
            self._ui.text("之前的发言:", style="system")
            for s in previous_speeches:
                self._ui.text(f"  {s.player_id} 号 {s.player_name}: \"{s.content}\"", style="system")

        self._ui.text("现在轮到你发言了！", style="info")
        speech = await self._ui.input_text("你的发言: ", context=f"第 {self.state.day_number} 天 · 发言")
        return speech

    async def vote_at_day(self, speeches: list[Speech]) -> int:
        self._separator()
        self._ui.text(f"☀️  第 {self.state.day_number} 天 — 投票环节", style="phase")
        if self.state.sheriff_id == self.player_id:
            self._ui.text("🏅 你是警长，你的投票算 1.5 票", style="warn")

        alive_ids = self.state.get_alive_ids()
        self._ui.text(f"可投票目标: {alive_ids} (弃票请选 0)")

        target = await self._ui.input_int(
            "请投票给: ",
            valid=alive_ids, allow_zero=True,
            context=f"第 {self.state.day_number} 天 · 投票",
        )
        return target

    # ==================== Sheriff Election ====================

    async def run_for_sheriff(self) -> bool:
        self._separator()
        self._ui.text("🏅 警长竞选环节", style="warn")
        self._ui.text("选择【上警】参加警长竞选，或者【警下】负责投票。")
        self._ui.text("警长权力: 决定发言顺序 + 归票(最后发言) + 1.5票 + 死后可移交警徽")

        choice = await self._ui.input_choice(
            "你的选择:",
            [("yes", "上警（参加竞选）"), ("no", "警下（负责投票）")],
            context="警长竞选 · 上警",
        )
        return choice == "yes"

    async def speak_for_sheriff(self, previous_speeches: list[Speech]) -> str:
        self._separator()
        self._ui.text("🏅 警长竞选发言", style="warn")

        if previous_speeches:
            self._ui.text("之前候选人的发言:", style="system")
            for s in previous_speeches:
                self._ui.text(f"  {s.player_id} 号 {s.player_name}: \"{s.content}\"", style="system")

        if self.role == RoleType.SEER:
            self._ui.text("作为预言家，建议在发言中报查验结果和警徽流", style="info")

        self._ui.text("发表你的竞选宣言：", style="info")
        speech = await self._ui.input_text("你的发言: ", context="警长竞选 · 发言")
        return speech

    async def withdraw_from_sheriff(self, speeches: list[Speech]) -> bool:
        self._separator()
        self._ui.text("🏅 退水环节", style="warn")
        self._ui.text("你可以选择退水（退出竞选）。退水后你失去投票权。")

        choice = await self._ui.input_choice(
            "是否退水？",
            [("yes", "退水（退出竞选）"), ("no", "不退水（继续竞选）")],
            context="警长竞选 · 退水",
        )
        return choice == "yes"

    async def vote_for_sheriff(self, speeches: list[Speech], candidates: list[int]) -> int:
        self._separator()
        self._ui.text("🏅 警长竞选投票（警下投票）", style="warn")
        self._ui.text(f"候选人: {candidates}")

        target = await self._ui.input_int(
            f"请投票给 (从 {candidates} 中选择): ",
            valid=candidates, allow_zero=True,
            context="警长竞选 · 投票",
        )
        return target

    async def choose_speak_direction(self, death_player_id: int | None) -> str:
        self._separator()
        self._ui.text("🏅 选择发言方向", style="warn")
        if death_player_id:
            self._ui.text(f"昨夜死亡: {death_player_id} 号", style="death")
            self._ui.text("死左: 从死者左边开始发言 | 死右: 从死者右边开始发言")
            choices = [("left", "死左"), ("right", "死右")]
        else:
            self._ui.text("昨晚是平安夜，发言顺序以你（警长）为锚")
            self._ui.text("警左: 从你左边开始发言 | 警右: 从你右边开始发言")
            choices = [("left", "警左"), ("right", "警右")]

        choice = await self._ui.input_choice(
            "选择发言方向:",
            choices,
            context="警长 · 发言方向",
        )
        return choice

    # ==================== Werewolf Self-detonation ====================

    async def decide_explode(self) -> bool:
        if self.role != RoleType.WEREWOLF:
            return False

        self._separator()
        self._ui.text("💥 你是狼人，可以选择自爆！", style="death")
        self._ui.text("自爆: 翻牌出局，跳过白天直接进入黑夜")
        self._ui.text("在警上阶段自爆可吞警徽（单爆暂停、双爆无警徽）")

        choice = await self._ui.input_choice(
            "是否自爆？",
            [("yes", "自爆"), ("no", "不自爆")],
            context="狼人 · 自爆",
        )
        return choice == "yes"

    # ==================== Last Words ====================

    async def give_last_words(self) -> str:
        self._separator()
        self._ui.text("💀 你出局了，请留遗言", style="death")
        self._ui.text(f"你的身份: {ROLE_DISPLAY.get(self.role)}", style="warn")
        self._ui.text("你可以公布身份、指认狼人、给好人建议")

        words = await self._ui.input_text("你的遗言: ", context="遗言")
        return words

    # ==================== Sheriff Badge Passing ====================

    async def pass_sheriff_badge(self) -> int:
        self._separator()
        self._ui.text("🏅 警徽移交", style="warn")
        self._ui.text("你即将出局，请决定将警徽移交给谁（或撕掉）")

        alive_ids = self.state.get_alive_ids()
        valid = [i for i in alive_ids if i != self.player_id]
        self._ui.text(f"可移交目标: {valid} (选 0 撕警徽)")

        target = await self._ui.input_int(
            "移交给: ",
            valid=valid, allow_zero=True,
            context="警徽移交",
        )
        return target

    # ==================== Hunter Shoot ====================

    async def hunter_shoot(self) -> int | None:
        self._separator()
        self._ui.text("🔫 你是猎人！你被淘汰了，可以开枪！", style="death")

        alive_ids = self.state.get_alive_ids()
        self._ui.text(f"可射击目标: {alive_ids} (选 0 不开枪)")

        target = await self._ui.input_int(
            "请选择射击目标: ",
            valid=alive_ids, allow_zero=True,
            context="猎人 · 开枪",
        )
        return target if target > 0 else None
