"""Human player: CLI-based interaction."""

from __future__ import annotations

import sys

from players.base import BasePlayer
from game.state import Player, GameState, Speech
from game.roles import RoleType, ROLE_DISPLAY
from ui.cli import console


class HumanPlayer(BasePlayer):
    """Human player controlled via CLI input."""

    def _separator(self):
        console.rule()

    # ==================== Night ====================

    async def act_at_night(self) -> dict:
        self._separator()
        console.print(f"\n[bold cyan]🌙 第 {self.state.day_number} 夜[/bold cyan]")
        console.print(f"你的身份: [bold yellow]{ROLE_DISPLAY.get(self.role)}[/bold yellow]")

        alive_ids = self.state.get_alive_ids()

        if self.role == RoleType.WEREWOLF:
            werewolves = [p.player_id for p in self.state.get_alive_werewolves() if p.player_id != self.player_id]
            console.print(f"你的狼队友: {werewolves}")
            valid_targets = [i for i in alive_ids if i not in [p.player_id for p in self.state.get_alive_werewolves()]]
            console.print(f"可击杀目标: {valid_targets}")
            target = self._input_int("请选择要击杀的目标编号 (输入 0 表示不击杀): ")
            return {"action": "kill", "target": target if target > 0 else None}

        elif self.role == RoleType.SEER:
            valid_targets = [i for i in alive_ids if i != self.player_id]
            # Exclude already-checked
            already = set()
            for nr in self.state.night_history:
                if nr.seer_target is not None:
                    already.add(nr.seer_target)
            valid_targets = [i for i in valid_targets if i not in already]
            console.print(f"可查验目标: {valid_targets}")
            target = self._input_int("请选择要查验的目标编号: ")
            return {"action": "check", "target": target}

        elif self.role == RoleType.WITCH:
            werewolf_target = None
            if self.state.night_record:
                werewolf_target = self.state.night_record.werewolf_target

            console.print(f"今晚狼人击杀了 [red]{werewolf_target}[/red] 号玩家")
            console.print(f"解药: {'✅ 可用' if self.state.witch_has_save else '❌ 已用'}")
            console.print(f"毒药: {'✅ 可用' if self.state.witch_has_poison else '❌ 已用'}")
            console.print("[info]⚠️ 12人局女巫全程不可自救！[/info]")

            action = await self._input_choice(
                "请选择行动:",
                [
                    ("save", "使用解药救人"),
                    ("poison", "使用毒药杀人"),
                    ("none", "不使用药"),
                ]
            )

            if action == "poison":
                target = self._input_int(f"请选择毒杀目标 (从 {[i for i in alive_ids if i != self.player_id]} 中选择): ")
                return {"action": "poison", "poison_target": target}
            elif action == "save":
                return {"action": "save", "poison_target": None}
            else:
                return {"action": "none", "poison_target": None}

        elif self.role == RoleType.GUARD:
            if self.state.is_first_night and self.state.day_number == 1:
                console.print("[info]首夜守卫应空守（避免奶穿）[/info]")
                return {"action": "protect", "target": None}

            last = self.state.guard_last_protected
            valid_targets = [i for i in alive_ids if i != last]
            console.print(f"可守护目标: {valid_targets}")
            if last:
                console.print(f"⚠️  不能守护上一晚守护过的 {last} 号玩家")
            console.print("[info]注意：如果你守护的人和女巫解药同一人，该玩家会死亡（奶穿）！[/info]")
            target = self._input_int("请选择要守护的目标编号: ")
            return {"action": "protect", "target": target}

        else:
            console.print("你是村民，夜晚不需要行动。")
            return {"action": "none"}

    # ==================== Day ====================

    async def speak_at_day(self, previous_speeches: list[Speech]) -> str:
        self._separator()
        console.print(f"\n[bold cyan]☀️  第 {self.state.day_number} 天 — 发言环节[/bold cyan]")
        console.print(f"你的身份: [bold yellow]{ROLE_DISPLAY.get(self.role)}[/bold yellow]")

        if self.state.sheriff_id == self.player_id:
            console.print("[yellow]🏅 你是警长，你将在最后发言（归票）[/yellow]")

        if previous_speeches:
            console.print("\n[dim]之前的发言:[/dim]")
            for s in previous_speeches:
                console.print(f"  {s.player_name}: \"{s.content}\"")

        console.print(f"\n现在轮到你发言了！")
        speech = self._input_text("你的发言: ")
        return speech

    async def vote_at_day(self, speeches: list[Speech]) -> int:
        self._separator()
        console.print(f"\n[bold cyan]☀️  第 {self.state.day_number} 天 — 投票环节[/bold cyan]")
        if self.state.sheriff_id == self.player_id:
            console.print("[yellow]🏅 你是警长，你的投票算 1.5 票[/yellow]")

        alive_ids = self.state.get_alive_ids()
        console.print(f"可投票目标: {alive_ids} (输入 0 弃票)")

        target = self._input_int("请投票给: ")
        return target

    # ==================== Sheriff Election ====================

    async def run_for_sheriff(self) -> bool:
        self._separator()
        console.print("\n[bold yellow]🏅 警长竞选环节[/bold yellow]")
        console.print("选择【上警】参加警长竞选，或者【警下】负责投票。")
        console.print("警长权力: 决定发言顺序 + 归票(最后发言) + 1.5票 + 死后可移交警徽")

        choice = await self._input_choice(
            "你的选择:",
            [("yes", "上警（参加竞选）"), ("no", "警下（负责投票）")]
        )
        return choice == "yes"

    async def speak_for_sheriff(self, previous_speeches: list[Speech]) -> str:
        self._separator()
        console.print("\n[bold yellow]🏅 警长竞选发言[/bold yellow]")

        if previous_speeches:
            console.print("\n[dim]之前候选人的发言:[/dim]")
            for s in previous_speeches:
                console.print(f"  {s.player_name}: \"{s.content}\"")

        if self.role == RoleType.SEER:
            console.print("[info]作为预言家，建议在发言中报查验结果和警徽流[/info]")

        console.print(f"\n发表你的竞选宣言：")
        speech = self._input_text("你的发言: ")
        return speech

    async def withdraw_from_sheriff(self, speeches: list[Speech]) -> bool:
        self._separator()
        console.print("\n[bold yellow]🏅 退水环节[/bold yellow]")
        console.print("你可以选择退水（退出竞选）。退水后你失去投票权。")

        choice = await self._input_choice(
            "是否退水？",
            [("yes", "退水（退出竞选）"), ("no", "不退水（继续竞选）")]
        )
        return choice == "yes"

    async def vote_for_sheriff(self, speeches: list[Speech], candidates: list[int]) -> int:
        self._separator()
        console.print("\n[bold yellow]🏅 警长竞选投票（警下投票）[/bold yellow]")
        console.print(f"候选人: {candidates}")

        target = self._input_int(f"请投票给 (从 {candidates} 中选择): ")
        return target

    async def choose_speak_direction(self, death_player_id: int | None) -> str:
        self._separator()
        console.print("\n[bold yellow]🏅 选择发言方向[/bold yellow]")
        if death_player_id:
            console.print(f"昨夜死亡: {death_player_id} 号")
        else:
            console.print("昨晚是平安夜")
        console.print("死左: 从死者左边开始发言 | 死右: 从死者右边开始发言")

        choice = await self._input_choice(
            "选择发言方向:",
            [("left", "死左"), ("right", "死右")]
        )
        return choice

    # ==================== Werewolf Self-detonation ====================

    async def decide_explode(self) -> bool:
        if self.role != RoleType.WEREWOLF:
            return False

        self._separator()
        console.print("\n[bold red]💥 你是狼人，可以选择自爆！[/bold red]")
        console.print("自爆: 翻牌出局，跳过白天直接进入黑夜")
        console.print("在警上阶段自爆可吞警徽（单爆暂停、双爆无警徽）")

        choice = await self._input_choice(
            "是否自爆？",
            [("yes", "自爆"), ("no", "不自爆")]
        )
        return choice == "yes"

    # ==================== Last Words ====================

    async def give_last_words(self) -> str:
        self._separator()
        console.print("\n[bold red]💀 你出局了，请留遗言[/bold red]")
        console.print(f"你的身份: [bold yellow]{ROLE_DISPLAY.get(self.role)}[/bold yellow]")
        console.print("你可以公布身份、指认狼人、给好人建议")

        words = self._input_text("你的遗言: ")
        return words

    # ==================== Sheriff Badge Passing ====================

    async def pass_sheriff_badge(self) -> int:
        self._separator()
        console.print("\n[bold yellow]🏅 警徽移交[/bold yellow]")
        console.print("你即将出局，请决定将警徽移交给谁（或撕掉）")

        alive_ids = self.state.get_alive_ids()
        valid = [i for i in alive_ids if i != self.player_id]
        console.print(f"可移交目标: {valid} (输入 0 撕警徽)")

        target = self._input_int("移交给: ")
        return target

    # ==================== Hunter Shoot ====================

    async def hunter_shoot(self) -> int | None:
        self._separator()
        console.print("\n[bold red]🔫 你是猎人！你被淘汰了，可以开枪！[/bold red]")

        alive_ids = self.state.get_alive_ids()
        console.print(f"可射击目标: {alive_ids} (输入 0 不开枪)")

        target = self._input_int("请选择射击目标: ")
        return target if target > 0 else None

    # ==================== Input Helpers ====================

    @staticmethod
    def _input_int(prompt: str) -> int:
        while True:
            try:
                return int(input(prompt).strip())
            except ValueError:
                console.print("[red]请输入有效的数字[/red]")

    @staticmethod
    def _input_text(prompt: str) -> str:
        # stdin 已在 main.py 用 errors='replace' 重配置，正常不会抛 UnicodeDecodeError。
        # 这里只做兜底：万一仍抛错就返回空串——绝不再次提示输入。曾经的"发言要输入两次"
        # 就是因为这里 except 又 write(prompt)+buffer.readline() 重新要了一次，
        # 且混用 sys.stdin(文本层) 与 sys.stdin.buffer(字节层) 会让缓冲错位。
        try:
            return input(prompt).strip()
        except UnicodeDecodeError:
            return ""

    @staticmethod
    async def _input_choice(prompt: str, choices: list[tuple[str, str]]) -> str:
        console.print(prompt)
        for i, (value, desc) in enumerate(choices, 1):
            console.print(f"  {i}. {desc}")
        while True:
            try:
                idx = int(input("请输入选项编号: ").strip()) - 1
                if 0 <= idx < len(choices):
                    return choices[idx][0]
                console.print("[red]无效选项[/red]")
            except ValueError:
                console.print("[red]请输入有效的数字[/red]")
