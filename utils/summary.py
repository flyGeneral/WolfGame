"""Generate game summary document in Markdown format."""

from __future__ import annotations

import os
from datetime import datetime

from game.roles import RoleType, Team, ROLE_DISPLAY, TEAM_DISPLAY
from game.state import GameState, Player
from utils.logger import GameLogger


def generate_summary(state: GameState, logger: GameLogger, output_dir: str = "data/game_logs") -> str:
    """Generate a Markdown summary of the game and save to file."""
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"game_{timestamp}.md"
    filepath = os.path.join(output_dir, filename)

    lines = []
    lines.append(f"# 🐺 狼人杀对局总结")
    lines.append(f"")
    lines.append(f"**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"**局数**: 12人局")
    lines.append(f"**结果**: {TEAM_DISPLAY.get(state.winner, '未知')}获胜" if state.winner else "**结果**: 未知")
    lines.append(f"")

    # Player list
    lines.append(f"## 📋 玩家身份")
    lines.append(f"")
    lines.append(f"| 编号 | 名字 | 身份 | 阵营 | 状态 | 警长 |")
    lines.append(f"|------|------|------|------|------|------|")
    for p in state.players:
        role_name = ROLE_DISPLAY.get(p.role, p.role.value)
        team_name = TEAM_DISPLAY.get(p.team, "")
        status = "存活" if p.alive else "死亡"
        human = " 🧑" if p.is_human else ""
        is_sheriff = "🏅" if p.player_id == state.sheriff_id else ""
        lines.append(f"| {p.player_id} | {p.name}{human} | {role_name} | {team_name} | {status} | {is_sheriff} |")
    lines.append(f"")

    # Game timeline
    lines.append(f"## 📜 游戏流程")
    lines.append(f"")

    current_day = -1
    for event in logger.events:
        if event.day != current_day:
            if event.day == 0:
                lines.append(f"### 游戏开始 — 发牌")
            elif event.day == 99:
                lines.append(f"### 游戏结束")
            else:
                if event.phase == "night":
                    lines.append(f"### 🌙 第 {event.day} 夜")
                elif event.phase in ("day", "vote"):
                    if event.phase == "day" and current_day != event.day:
                        pass  # Don't create a new section for day speeches
            current_day = event.day

        if event.phase == "day":
            lines.append(f"- 🗣️ {event.description}")
        elif event.phase == "vote":
            lines.append(f"- 🗳️ {event.description}")
        elif event.phase == "night":
            lines.append(f"- 🌙 {event.description}")
        elif event.phase == "setup":
            lines.append(f"- 🎴 {event.description}")
        elif event.phase == "sheriff":
            lines.append(f"- 🏅 {event.description}")
        elif event.phase == "end":
            lines.append(f"- 🏁 {event.description}")
    lines.append(f"")

    # Night history detail
    lines.append(f"## 🌙 夜晚行动详情")
    lines.append(f"")
    for nr in state.night_history:
        lines.append(f"### 第 {nr.night} 夜")
        lines.append(f"")
        if nr.guard_target:
            lines.append(f"- 守卫守护了 **{nr.guard_target} 号**")
        if nr.werewolf_target:
            lines.append(f"- 狼人击杀了 **{nr.werewolf_target} 号**")
        if nr.seer_target is not None and nr.seer_result:
            lines.append(f"- 预言家查验了 **{nr.seer_target} 号**，结果为 **{nr.seer_result}**")
        if nr.witch_action == "save":
            lines.append(f"- 女巫使用了解药")
        elif nr.witch_action == "poison":
            lines.append(f"- 女巫使用了毒药，毒杀了 **{nr.witch_poison_target} 号**")
        if nr.deaths:
            lines.append(f"- ☠️ 死亡: {', '.join(f'**{d} 号**' for d in nr.deaths)}")
        else:
            lines.append(f"- 💤 平安夜")
        lines.append(f"")

    # Sheriff election detail (day 1)
    if state.campaign_speeches:
        lines.append(f"## 🏅 警长竞选（第1天）")
        lines.append(f"")
        lines.append(f"#### 竞选发言")
        for s in state.campaign_speeches:
            lines.append(f"- **{s.player_name}**: \"{s.content}\"")
        lines.append(f"")
        if state.election_summary:
            lines.append(f"#### 🧠 AI 记忆摘要（供后续天数回顾）")
            lines.append(f"")
            for ln in state.election_summary.splitlines():
                lines.append(f"> {ln}")
            lines.append(f"")

    # Day history detail
    lines.append(f"## ☀️ 白天详情")
    lines.append(f"")
    for dr in state.day_history:
        lines.append(f"### 第 {dr.day} 天")
        lines.append(f"")
        if dr.speeches:
            lines.append(f"#### 发言")
            for s in dr.speeches:
                lines.append(f"- **{s.player_name}**: \"{s.content}\"")
            lines.append(f"")
        if dr.summary:
            lines.append(f"#### 🧠 AI 记忆摘要（供后续天数回顾）")
            lines.append(f"")
            for ln in dr.summary.splitlines():
                lines.append(f"> {ln}")
            lines.append(f"")
        if dr.votes:
            lines.append(f"#### 投票")
            for v in dr.votes:
                target = f"{v.target_id} 号" if v.target_id > 0 else "弃票"
                lines.append(f"- {v.voter_id} 号 → {target}")
            if dr.eliminated:
                lines.append(f"- 🗳️ **{dr.eliminated} 号被投票淘汰**")
            if dr.hunter_shot:
                lines.append(f"- 🔫 猎人开枪带走了 **{dr.hunter_shot} 号**")
        lines.append(f"")

    # Write to file
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return filepath
