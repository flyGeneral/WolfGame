"""CLI interface using rich library for colorful output."""

from __future__ import annotations

from rich.console import Console
from rich.theme import Theme
from rich.panel import Panel
from rich.table import Table
from rich.rule import Rule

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

console = Console(theme=theme)


def print_welcome():
    console.print()
    console.print(Panel.fit(
        "[bold yellow]🐺 狼人杀 — 12人局[/bold yellow]\n"
        "[dim]1名真人玩家 + 11名AI玩家[/dim]\n"
        "[dim]角色: 4狼人 | 4村民 | 1预言家 | 1女巫 | 1猎人 | 1守卫[/dim]",
        border_style="yellow"
    ))
    console.print()


def print_roles(players: list, human_id: int):
    """Print all player names and the human's role."""
    table = Table(title="🏷️  玩家列表", border_style="dim")
    table.add_column("编号", style="dim")
    table.add_column("名字")
    table.add_column("类型")

    for p in players:
        type_str = "[bold cyan]👤 你[/bold cyan]" if p.player_id == human_id else "[dim]🤖 AI[/dim]"
        table.add_row(str(p.player_id), p.name, type_str)

    console.print(table)


def print_role_reveal(player):
    """Reveal the human player's role."""
    from game.roles import ROLE_DISPLAY, TEAM_DISPLAY
    role_name = ROLE_DISPLAY.get(player.role, player.role.value)
    team_name = TEAM_DISPLAY.get(player.team, "")

    team_color = "red" if player.team.value == "evil" else "green"

    console.print()
    console.print(Panel(
        f"你的身份是: [bold yellow]{role_name}[/bold yellow]\n"
        f"你的阵营: [bold {team_color}]{team_name}[/bold {team_color}]",
        title="🎴 发牌",
        border_style="yellow"
    ))
    console.print()


def print_werewolf_info(werewolves: list):
    """Show werewolf teammates (only for werewolf human)."""
    wolf_ids = [str(p.player_id) for p in werewolves]
    console.print(f"[red]🐺 你的狼队友: {', '.join(wolf_ids)} 号[/red]")


def print_night_start(day: int):
    console.rule(f"[phase]🌙 第 {day} 夜[/phase]")


def print_day_start(day: int):
    console.rule(f"[phase]☀️  第 {day} 天[/phase]")


def print_night_result(record):
    """Print night results to all players."""
    console.print()
    if not record.deaths:
        console.print("[info]💤 昨晚是平安夜，没有人死亡。[/info]")
    else:
        for death_id in record.deaths:
            console.print(f"[death]💀 {death_id} 号玩家在昨晚死亡[/death]")
    console.print()


def print_speech(speech):
    """Print a player's speech."""
    console.print(f"[speech]  {speech.player_name}: \"{speech.content}\"[/speech]")


def print_vote_result(vote_counts: dict, eliminated: int | None):
    """Print voting results."""
    console.print()
    console.print("[phase]📊 投票结果:[/phase]")
    for pid, count in sorted(vote_counts.items(), key=lambda x: -x[1]):
        count_str = f"{int(count)} 票" if count == int(count) else f"{count} 票"
        console.print(f"  {pid} 号: {count_str}")

    if eliminated is not None:
        console.print(f"\n[death]🗳️  {eliminated} 号玩家被投票淘汰！[/death]")
    else:
        console.print("\n[info]🤝 平票或无人得票，没有人被淘汰。[/info]")


def print_player_eliminated(player_id: int, reason: str = ""):
    console.print(f"[death]🚫 {player_id} 号玩家被淘汰{reason}[/death]")


def print_game_over(winner):
    """Print game over message."""
    from game.roles import Team
    if winner == Team.GOOD:
        msg = "[good]🎉 游戏结束！好人阵营获胜！[/good]"
    else:
        msg = "[red]🐺 游戏结束！狼人阵营获胜！[/red]"

    console.print()
    console.print(Panel(msg, border_style="bold yellow"))


def print_role_reveal_all(players):
    """Reveal all players' roles at game end."""
    from game.roles import ROLE_DISPLAY
    console.print()
    console.print("[phase]📋 身份揭晓:[/phase]")
    for p in players:
        role_name = ROLE_DISPLAY.get(p.role, p.role.value)
        status = "💀" if not p.alive else "✅"
        console.print(f"  {status} {p.player_id} 号 {p.name}: {role_name}")


def print_sheriff_election_start():
    console.rule("[phase]🏅 警长竞选[/phase]")
    console.print("[info]现在进行警长竞选环节。候选人将发表竞选宣言，然后所有玩家投票。[/info]")
    console.print("[info]警长在白天最后发言，投票时算 1.5 票。[/info]")


def print_sheriff_candidates(candidates: list):
    console.print(f"\n[yellow]参加竞选的玩家: {[p.player_id for p in candidates]}[/yellow]")


def print_sheriff_result(winner_id: int | None, winner_name: str = ""):
    if winner_id:
        console.print(f"\n[bold yellow]🏅 {winner_id} 号 {winner_name} 当选为警长！[/bold yellow]")
    else:
        console.print("\n[info]无人当选警长。[/info]")


def print_system(msg: str):
    console.print(f"[system]{msg}[/system]")
