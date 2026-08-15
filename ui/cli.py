"""CLI interface using rich library for colorful output."""

from __future__ import annotations

import asyncio

from rich.console import Console
from rich.theme import Theme
from rich.panel import Panel
from rich.table import Table

from ui.base import UI

# Custom theme
theme = Theme({
    "werewolf": "red",
    "good": "green",
    "info": "cyan",
    "warn": "yellow",
    "death": "red bold",
    "phase": "bold magenta",
    "speech": "white",
    "system": "dim",
})

# Kept as a module-level export: main.py's startup hints print directly to it.
console = Console(theme=theme)


def _vote_detail_lines(votes: dict[int, int], sheriff_id: int | None = None) -> list[str]:
    """Group ballots by target: "5 号 ← 2 号, 7 号（1.5票）"; abstentions on their own line."""
    by_target: dict[int, list[int]] = {}
    abstained: list[int] = []
    for voter, target in votes.items():
        if target and target > 0:
            by_target.setdefault(target, []).append(voter)
        else:
            abstained.append(voter)

    lines = []
    for target, voters_ in sorted(by_target.items(), key=lambda x: -len(x[1])):
        names = ", ".join(f"{v} 号" + ("（1.5票）" if v == sheriff_id else "") for v in sorted(voters_))
        lines.append(f"{target} 号 ← {names}")
    if abstained:
        lines.append("弃票: " + ", ".join(f"{v} 号" for v in sorted(abstained)))
    return lines


def _readline(prompt: str) -> str:
    """Blocking line read; EOF (Ctrl+D) or decode errors degrade to ''. """
    try:
        return input(prompt)
    except (EOFError, UnicodeDecodeError):
        return ""


class CliUI(UI):
    """Terminal UI: rich output + blocking input wrapped in threads."""

    def __init__(self, out: Console | None = None):
        self.console = out or Console(theme=theme)

    # ==================== ad-hoc output ====================

    def text(self, msg: str, style: str = ""):
        if style:
            self.console.print(f"[{style}]{msg}[/{style}]")
        else:
            self.console.print(msg)

    # ==================== structured game events ====================

    def print_welcome(self):
        self.console.print()
        self.console.print(Panel.fit(
            "[bold yellow]🐺 狼人杀 — 12人局[/bold yellow]\n"
            "[dim]1名真人玩家 + 11名AI玩家[/dim]\n"
            "[dim]角色: 4狼人 | 4村民 | 1预言家 | 1女巫 | 1猎人 | 1守卫[/dim]",
            border_style="yellow"
        ))
        self.console.print()

    def print_roles(self, players: list, human_id: int):
        """Print all player names and the human's role."""
        table = Table(title="🏷️  玩家列表", border_style="dim")
        table.add_column("编号", style="dim")
        table.add_column("名字")
        table.add_column("类型")

        for p in players:
            type_str = "[bold cyan]👤 你[/bold cyan]" if p.player_id == human_id else "[dim]🤖 AI[/dim]"
            table.add_row(str(p.player_id), p.name, type_str)

        self.console.print(table)

    def print_role_reveal(self, player):
        """Reveal the human player's role."""
        from game.roles import ROLE_DISPLAY, TEAM_DISPLAY
        role_name = ROLE_DISPLAY.get(player.role, player.role.value)
        team_name = TEAM_DISPLAY.get(player.team, "")

        team_color = "red" if player.team.value == "evil" else "green"

        self.console.print()
        self.console.print(Panel(
            f"你的身份是: [bold yellow]{role_name}[/bold yellow]\n"
            f"你的阵营: [bold {team_color}]{team_name}[/bold {team_color}]",
            title="🎴 发牌",
            border_style="yellow"
        ))
        self.console.print()

    def print_werewolf_info(self, werewolves: list):
        """Show werewolf teammates (only for werewolf human)."""
        wolf_ids = [str(p.player_id) for p in werewolves]
        self.console.print(f"[red]🐺 你的狼队友: {', '.join(wolf_ids)} 号[/red]")

    def print_night_start(self, day: int):
        self.console.rule(f"[phase]🌙 第 {day} 夜[/phase]")

    def print_day_start(self, day: int):
        self.console.rule(f"[phase]☀️  第 {day} 天[/phase]")

    def print_night_result(self, record):
        """Print night results to all players."""
        self.console.print()
        if not record.deaths:
            self.console.print("[info]💤 昨晚是平安夜，没有人死亡。[/info]")
        else:
            for death_id in record.deaths:
                self.console.print(f"[death]💀 {death_id} 号玩家在昨晚死亡[/death]")
        self.console.print()

    def print_speech(self, speech):
        """Print a player's speech."""
        self.console.print(f"[speech]  {speech.player_id} 号 {speech.player_name}: \"{speech.content}\"[/speech]")

    def print_vote_result(self, vote_counts: dict, eliminated: int | None,
                          votes: dict[int, int] | None = None, sheriff_id: int | None = None):
        """Print voting results."""
        self.console.print()
        self.console.print("[phase]📊 投票结果:[/phase]")
        for pid, count in sorted(vote_counts.items(), key=lambda x: -x[1]):
            count_str = f"{int(count)} 票" if count == int(count) else f"{count} 票"
            self.console.print(f"  {pid} 号: {count_str}")

        if votes:
            for line in _vote_detail_lines(votes, sheriff_id):
                self.console.print(f"[dim]{line}[/dim]")

        if eliminated is not None:
            self.console.print(f"\n[death]🗳️  {eliminated} 号玩家被投票淘汰！[/death]")
        else:
            self.console.print("\n[info]🤝 平票或无人得票，没有人被淘汰。[/info]")

    def print_vote_detail(self, votes: dict[int, int], sheriff_id: int | None = None):
        """Print the full ballot (who voted whom, including abstentions)."""
        self.console.print("\n[phase]🗳️  投票明细:[/phase]")
        for line in _vote_detail_lines(votes, sheriff_id):
            self.console.print(f"[dim]{line}[/dim]")

    def print_player_eliminated(self, player_id: int, reason: str = ""):
        self.console.print(f"[death]🚫 {player_id} 号玩家被淘汰{reason}[/death]")

    def print_game_over(self, winner):
        """Print game over message."""
        from game.roles import Team
        if winner == Team.GOOD:
            msg = "[good]🎉 游戏结束！好人阵营获胜！[/good]"
        else:
            msg = "[red]🐺 游戏结束！狼人阵营获胜！[/red]"

        self.console.print()
        self.console.print(Panel(msg, border_style="bold yellow"))

    def print_role_reveal_all(self, players: list):
        """Reveal all players' roles at game end."""
        from game.roles import ROLE_DISPLAY
        self.console.print()
        self.console.print("[phase]📋 身份揭晓:[/phase]")
        for p in players:
            role_name = ROLE_DISPLAY.get(p.role, p.role.value)
            status = "💀" if not p.alive else "✅"
            self.console.print(f"  {status} {p.player_id} 号 {p.name}: {role_name}")

    def print_sheriff_election_start(self):
        self.console.rule("[phase]🏅 警长竞选[/phase]")
        self.console.print("[info]现在进行警长竞选环节。候选人将发表竞选宣言，然后所有玩家投票。[/info]")
        self.console.print("[info]警长在白天最后发言，投票时算 1.5 票。[/info]")

    def print_sheriff_candidates(self, candidates: list):
        self.console.print(f"\n[yellow]参加竞选的玩家: {[p.player_id for p in candidates]}[/yellow]")

    def print_sheriff_result(self, winner_id: int | None, winner_name: str = ""):
        if winner_id:
            self.console.print(f"\n[bold yellow]🏅 {winner_id} 号 {winner_name} 当选为警长！[/bold yellow]")
        else:
            self.console.print("\n[info]无人当选警长。[/info]")

    # ==================== flow control ====================

    async def wait_start(self):
        self.console.print("\n[dim]按 Enter 开始游戏...[/dim]")
        await asyncio.to_thread(_readline, "")

    # ==================== input primitives ====================

    async def input_int(self, prompt: str, valid: list[int] | None = None,
                        allow_zero: bool = False, context: str = "") -> int:
        if valid is not None and not valid:
            valid = None  # empty candidate list: accept any number instead of looping forever
        while True:
            raw = await asyncio.to_thread(_readline, prompt)
            try:
                value = int(raw.strip())
            except ValueError:
                self.text("请输入有效的数字", style="red")
                continue
            if value == 0 and allow_zero:
                return value
            if valid is None or value in valid:
                return value
            self.text(f"无效选项，可选编号: {valid}", style="red")

    async def input_text(self, prompt: str, context: str = "") -> str:
        raw = await asyncio.to_thread(_readline, prompt)
        return raw.strip()

    async def input_choice(self, prompt: str, choices: list[tuple[str, str]],
                           context: str = "") -> str:
        self.console.print(prompt)
        for i, (value, desc) in enumerate(choices, 1):
            self.console.print(f"  {i}. {desc}")
        while True:
            raw = await asyncio.to_thread(_readline, "请输入选项编号: ")
            try:
                idx = int(raw.strip()) - 1
            except ValueError:
                self.text("请输入有效的数字", style="red")
                continue
            if 0 <= idx < len(choices):
                return choices[idx][0]
            self.text("无效选项", style="red")
