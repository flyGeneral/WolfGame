"""AI Player: each instance is an independent AI with its own LLM context."""

from __future__ import annotations

import re

from llm.client import get_llm_client
from players.base import BasePlayer
from game.state import Player, GameState, Speech, Vote
from game.roles import RoleType, Team, ROLE_DISPLAY, TEAM_DISPLAY


def _build_game_context(state: GameState, player: Player) -> str:
    """Build game context visible to this player."""
    lines = []
    lines.append(f"当前是第 {state.day_number} 天")
    alive_ids = state.get_alive_ids()
    lines.append(f"存活玩家（共{len(alive_ids)}人，只有他们能发言/投票/被投票）: {alive_ids}")

    # 出局记录：逐人标明出局方式，避免 AI 搞错"谁走了"
    out_notes: list[str] = []
    seen_out: set[int] = set()
    for nr in state.night_history:
        for pid in nr.deaths:
            if pid not in seen_out:
                seen_out.add(pid)
                out_notes.append(f"{pid}号(第{nr.night}夜死亡)")
    for dr in state.day_history:
        if dr.eliminated and dr.eliminated not in seen_out:
            seen_out.add(dr.eliminated)
            out_notes.append(f"{dr.eliminated}号(第{dr.day}天被投票放逐)")
    for pid in state.exploded_players:
        if pid not in seen_out:
            seen_out.add(pid)
            out_notes.append(f"{pid}号(自爆出局,已翻牌确认狼人)")
    if out_notes:
        lines.append("已出局: " + "、".join(out_notes))
        lines.append(f"⚠️ 以上 {sorted(seen_out)} 号均已出局：严禁再投他们的票、严禁把他们当作存活玩家讨论")

    # 最近一夜死讯单列：这是唯一事实，防止臆测"某重要角色昨晚被刀"的剧本
    if state.night_history:
        last_night = state.night_history[-1]
        if last_night.deaths:
            lines.append(
                f"第{last_night.night}夜死讯（已公布）: {last_night.deaths}"
                "——昨夜死者以此名单为准，不在此名单上的玩家昨夜都没有死"
            )

    # Per-voter 放逐票型：AI 核对"谁投了谁"类陈述的事实依据，避免凭印象争吵
    for dr in state.day_history:
        if dr.votes:
            detail = "、".join(
                f"{v.voter_id}→{v.target_id if v.target_id > 0 else '弃票'}" for v in dr.votes
            )
            lines.append(f"第{dr.day}天放逐票型（投票者→对象）: {detail}")

    # Cross-day memory #1: day-1 sheriff election (who jumped seer, badge flow, withdrawals).
    if state.election_summary:
        lines.append(f"警长竞选发言摘要:\n{state.election_summary}")

    # Cross-day memory #2: per-player stance summaries of past days' discussions.
    # These are generated once at the end of each day (see engine._finalize_day_record)
    # so later days can recall who claimed what / suspects whom without re-injecting
    # every raw speech (token-cheap). The current day's speeches are still passed
    # separately via _build_speech_context, so they are not duplicated here.
    for dr in state.day_history:
        if dr.summary:
            lines.append(f"第{dr.day}天发言立场摘要:\n{dr.summary}")

    return "\n".join(lines)


def _build_role_context(state: GameState, player: Player) -> str:
    """Build role-specific context that only this player should know."""
    lines = []

    if player.role == RoleType.WEREWOLF:
        fellow_wolves = [p.player_id for p in state.get_alive_werewolves() if p.player_id != player.player_id]
        all_wolves = [p.player_id for p in state.get_werewolves()]
        lines.append(f"你所在的狼队成员: {all_wolves}（其中 {player.player_id} 号就是你自己，不要把自己当成队友去讨论）")
        lines.append(f"除你以外的存活狼队友: {fellow_wolves}")

    elif player.role == RoleType.SEER:
        checks = []
        for nr in state.night_history:
            if nr.seer_target is not None and nr.seer_result:
                checks.append(f"第{nr.night}夜查验 {nr.seer_target} 号 → {nr.seer_result}")
        if checks:
            lines.append("你的查验记录:")
            for c in checks:
                lines.append(f"  - {c}")

    elif player.role == RoleType.WITCH:
        lines.append(f"解药: {'有' if state.witch_has_save else '已用'}")
        lines.append(f"毒药: {'有' if state.witch_has_poison else '已用'}")

    elif player.role == RoleType.GUARD:
        if state.guard_last_protected is not None:
            lines.append(f"上一晚守护的玩家: {state.guard_last_protected} 号（不能连续两晚守护同一人）")

    # 好人阵营：确认狼的背书要反噬（盘狼坑），避免从众锁死错误站边
    if player.role != RoleType.WEREWOLF and state.exploded_players:
        lines.append(
            f"盘狼坑提醒: {state.exploded_players} 号自爆翻牌，确认是狼人。"
            "狼通常只会给狼做身份——回顾这些狼生前力保过谁、给谁发过金水、谁又从他们的死中获利，"
            "被狼力保过的\"好人\"有重大狼面。不要因为多数人站边同一人就放弃独立怀疑。"
        )

    return "\n".join(lines)


def _build_speech_context(speeches: list[Speech]) -> str:
    """Build context from previous speeches (seat numbers only, never names)."""
    if not speeches:
        return "（还没有人发言）"
    lines = []
    for s in speeches:
        lines.append(f"{s.player_id} 号: \"{s.content}\"")
    return "\n".join(lines)


def _parse_response(text: str, key: str) -> str | None:
    """Parse a KEY: value line from AI response (tolerates full-width colons)."""
    # Try multiline value
    pattern = rf'{key}\s*[：:]\s*(.+?)(?:\n\w+\s*[：:]|$)'
    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    # Try single line (half- or full-width colon)
    for line in text.split("\n"):
        stripped = line.strip().lower()
        if stripped.startswith(f"{key.lower()}:"):
            return line.split(":", 1)[1].strip()
        if stripped.startswith(f"{key.lower()}："):
            return line.split("：", 1)[1].strip()
    return None


class AIPlayer(BasePlayer):
    """An AI player driven by Claude API with independent context."""

    async def _chat(self, system: str, message: str) -> str:
        client = get_llm_client()
        return await client.chat_async(system, message)

    def _get_system_prompt(self) -> str:
        role_name = ROLE_DISPLAY.get(self.role, self.role.value)
        team_name = TEAM_DISPLAY.get(self.player.team, "")
        return (
            f"你是狼人杀游戏中的 {self.player.player_id} 号玩家，你的身份是【{role_name}】，属于{team_name}。\n"
            f"你需要根据自己的身份和已知信息做出决策。\n"
            f"请像一个真实的狼人杀玩家一样思考和发言，不要说自己是AI。\n"
            f"发言要简短（2-5句话），用中文。\n"
            f"【重要】发言和推理中提到任何玩家，一律用座位编号称呼（如「3号」「7号」），"
            f"绝对不要使用玩家的中文姓名——大家只记编号，用名字听众无法对应。\n"
            f"【事实核对】涉及「谁投了谁」「谁已出局」的陈述，必须以上下文中的放逐票型和出局记录为准，"
            f"先核对再下结论；别人发言与此矛盾时指出矛盾，而不是跟风复读错误的\"事实\"。\n"
            f"【存活状态】谁活着、谁死了只能以上下文「存活玩家」名单、出局记录和夜死讯为准："
            f"名单里的一定活着（哪怕所有人都说他\"昨晚走了\"，那也是谣言，你应当场指出）；"
            f"名单外的一定已出局。夜里谁死了以死讯名单为准，不要臆测\"预言家/神职昨晚被刀\"之类的剧本。\n"
            f"【逻辑边界】只有预言家本人知道自己查验过谁；普通玩家不可能知道「自己是否被查验过」这类信息，"
            f"严禁把不可能知道的信息当作论据。\n"
            f"严格按照要求的格式输出回复。"
        )

    # ==================== Night Actions ====================

    async def act_at_night(self) -> dict:
        if self.role == RoleType.WEREWOLF:
            return await self._werewolf_night()  # 引擎已改走 wolf_suggest/wolf_vote_kill，此分支仅兜底
        elif self.role == RoleType.SEER:
            return await self._seer_night()
        elif self.role == RoleType.WITCH:
            return await self._witch_night()
        elif self.role == RoleType.GUARD:
            return await self._guard_night()
        else:
            return {"action": "none"}

    # ==================== Werewolf Night Discussion ====================

    async def wolf_suggest(self, suggestions: list[dict]) -> dict:
        """Discussion round: propose a knife target with reasoning, visible to the wolf team."""
        alive_ids = self.state.get_alive_ids()
        werewolf_ids = [p.player_id for p in self.state.get_alive_werewolves()]
        valid_targets = [i for i in alive_ids if i not in werewolf_ids]

        if not valid_targets:
            return {"target": None, "reasoning": ""}

        teammate_takes = "\n".join(
            f"狼队友 {s['player_id']} 号建议刀 {s['target']} 号: {s['reasoning'] or '（未给理由）'}"
            for s in suggestions if s.get("target")
        ) or "（你是第一个表态的，还没有队友意见）"

        prompt = f"""你是狼人，现在是第 {self.state.day_number} 夜 · 狼队讨论轮。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

可以击杀的目标: {valid_targets}

队友意见:
{teammate_takes}

请给出你的建议刀口和理由（和队友意见不一致时可以讨论、反驳）。也可以暂无倾向。

回复格式:
REASONING: <你的分析>
SUGGEST: <建议刀的目标编号，或 0 表示暂无倾向>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        suggest_str = _parse_response(response, "SUGGEST")
        reasoning = _parse_response(response, "REASONING") or ""
        try:
            target = int(suggest_str) if suggest_str else None
        except ValueError:
            target = None
        if target not in valid_targets:
            target = None
        return {"target": target, "reasoning": reasoning}

    async def wolf_vote_kill(self, suggestions: list[dict]) -> int:
        """Final knife vote after the full discussion."""
        alive_ids = self.state.get_alive_ids()
        werewolf_ids = [p.player_id for p in self.state.get_alive_werewolves()]
        valid_targets = [i for i in alive_ids if i not in werewolf_ids]

        if not valid_targets:
            return 0

        all_takes = "\n".join(
            f"- {s['player_id']} 号: {'建议刀 ' + str(s['target']) + ' 号' if s.get('target') else '暂无倾向'} — {s['reasoning'] or '（未给理由）'}"
            for s in suggestions
        )

        prompt = f"""你是狼人，现在是第 {self.state.day_number} 夜 · 狼队定刀轮。讨论结束，全部意见如下:
{all_takes}

{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

可以击杀的目标: {valid_targets}

请投出你最终想刀的目标。综合队友意见，选择对狼队最有利的目标（0 表示跟随多数）。

回复格式:
REASONING: <你的分析>
VOTE: <目标玩家编号，或 0>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        vote_str = _parse_response(response, "VOTE")
        reasoning = _parse_response(response, "REASONING") or ""
        if reasoning:
            self._last_vote_reasoning = reasoning
        try:
            vote = int(vote_str) if vote_str else 0
        except ValueError:
            vote = 0
        return vote if vote in valid_targets else 0

    async def _werewolf_night(self) -> dict:
        alive_ids = self.state.get_alive_ids()
        werewolf_ids = [p.player_id for p in self.state.get_alive_werewolves()]
        valid_targets = [i for i in alive_ids if i not in werewolf_ids]

        if not valid_targets:
            return {"action": "kill", "target": None}

        # Include previous werewolf suggestions made this night
        prev_suggestions = ""
        if hasattr(self, '_night_suggestions'):
            prev_suggestions = "\n".join(
                f"狼队友 {s['player_id']} 号建议击杀 {s['target']} 号: {s['reason']}"
                for s in self._night_suggestions
            )

        prompt = f"""你是狼人，现在是第 {self.state.day_number} 夜。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

可以击杀的目标: {valid_targets}
{prev_suggestions if prev_suggestions else ""}

请选择今夜要击杀的目标。考虑:
- 谁可能是神职（预言家、女巫、守卫）？
- 谁在白天发言中比较可疑（可能是神职在带节奏）？
- 避免暴露狼队友

回复格式:
REASONING: <你的分析>
TARGET: <目标玩家编号>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        target_str = _parse_response(response, "TARGET")
        reasoning = _parse_response(response, "REASONING") or ""

        try:
            target = int(target_str) if target_str else None
        except ValueError:
            target = None

        return {"action": "kill", "target": target, "reasoning": reasoning, "response": response}

    async def _seer_night(self) -> dict:
        alive_ids = self.state.get_alive_ids()
        # Don't check self
        valid_targets = [i for i in alive_ids if i != self.player_id]

        # Exclude already-checked players
        already_checked = set()
        for nr in self.state.night_history:
            if nr.seer_target is not None:
                already_checked.add(nr.seer_target)
        valid_targets = [i for i in valid_targets if i not in already_checked]

        if not valid_targets:
            return {"action": "check", "target": None}

        prompt = f"""你是预言家，现在是第 {self.state.day_number} 夜。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

可以查验的目标: {valid_targets}

请选择今夜要查验的目标。考虑:
- 谁在白天发言最可疑？
- 优先查验那些身份不明的玩家

回复格式:
REASONING: <你的分析>
CHECK: <目标玩家编号>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        check_str = _parse_response(response, "CHECK")
        reasoning = _parse_response(response, "REASONING") or ""

        try:
            target = int(check_str) if check_str else None
        except ValueError:
            target = None

        return {"action": "check", "target": target, "reasoning": reasoning, "response": response}

    async def _witch_night(self) -> dict:
        werewolf_target = None
        if self.state.night_record:
            werewolf_target = self.state.night_record.werewolf_target

        prompt = f"""你是女巫，现在是第 {self.state.day_number} 夜。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

今晚狼人击杀了 {werewolf_target} 号玩家。

你可以选择:
- 使用解药救活 {werewolf_target} 号（如果你还有解药）
- 使用毒药毒杀任意一名存活玩家（如果你还有毒药）
- 不使用任何药
- ⚠️ 重要：12人局女巫全程不可自救！如果狼人击杀了你，你不能使用解药救自己。
- 注意：一晚上最多使用一瓶药

回复格式:
REASONING: <你的分析>
ACTION: SAVE / POISON / NOTHING
{'POISON_TARGET: <目标玩家编号>' if self.state.witch_has_poison else ''}
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        action_str = _parse_response(response, "ACTION") or "NOTHING"
        reasoning = _parse_response(response, "REASONING") or ""

        action = action_str.upper().strip()
        poison_target = None
        if "POISON" in action:
            action = "poison"
            poison_str = _parse_response(response, "POISON_TARGET")
            try:
                poison_target = int(poison_str) if poison_str else None
            except ValueError:
                poison_target = None
        elif "SAVE" in action:
            action = "save"
        else:
            action = "none"

        return {
            "action": action,
            "poison_target": poison_target,
            "reasoning": reasoning,
            "response": response,
        }

    async def _guard_night(self) -> dict:
        alive_ids = self.state.get_alive_ids()
        last = self.state.guard_last_protected
        valid_targets = [i for i in alive_ids if i != last]

        prompt = f"""你是守卫，现在是第 {self.state.day_number} 夜。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

可以守护的目标: {valid_targets}
（不能连续两晚守护同一人）

请选择今夜要守护的目标。考虑:
- 谁最可能是狼人的击杀目标（预言家、女巫等重要的神职）？
- 可以守护自己
- 注意：如果你守护的目标与女巫解药为同一人，该玩家会死亡（奶穿）！首夜空守可以规避这一风险，但也会放弃守护

回复格式:
REASONING: <你的分析>
PROTECT: <目标玩家编号，或 0 表示空守>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        protect_str = _parse_response(response, "PROTECT")
        reasoning = _parse_response(response, "REASONING") or ""

        try:
            target = int(protect_str) if protect_str else 0
        except ValueError:
            target = 0
        if target not in valid_targets:
            target = None  # 非法目标（幻觉/连守）按空守处理

        return {"action": "protect", "target": target, "reasoning": reasoning, "response": response}

    # ==================== Day Actions ====================

    async def speak_at_day(self, previous_speeches: list[Speech]) -> str:
        role_hint = self._get_speak_role_hint()
        prompt = f"""你是{ROLE_DISPLAY.get(self.role, '')}，现在是第 {self.state.day_number} 天白天发言环节。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

之前的发言:
{_build_speech_context(previous_speeches)}

现在轮到你发言。{role_hint}

回复格式:
REASONING: <你为什么这样说，你的策略是什么>
SPEECH: <你的发言内容>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        speech = _parse_response(response, "SPEECH")
        if not speech:
            speech = response.strip()
        # Store reasoning for logging
        self._last_reasoning = _parse_response(response, "REASONING") or ""
        return speech or "（我没有特别想说的，先听大家的发言。）"

    def _get_speak_role_hint(self) -> str:
        """Get role-specific speaking instructions."""
        if self.role == RoleType.SEER:
            # Build explicit check report
            checks = []
            for nr in self.state.night_history:
                if nr.seer_target is not None and nr.seer_result:
                    result_cn = "狼人（查杀）" if nr.seer_result == "evil" else "好人（金水）"
                    checks.append(f"第{nr.night}夜查验了 {nr.seer_target} 号 → {result_cn}")
            check_text = "\n".join(checks) if checks else "（你还没有查验过任何人）"

            return f"""你是预言家，游戏系统给你的查验结果是绝对真实的，你必须如实报告！

你的查验记录（系统提供，100%准确）：
{check_text}

发言要求：
- 必须准确报出你查验了谁、结果是金水还是查杀
- 报清楚你的警徽流（今晚验谁、明晚验谁）
- 说明你选验这个人的理由
- 如果有人跟你对跳预言家，要指出对方的逻辑漏洞
- 不要伪造查验信息！你说的话必须和系统提供的查验记录一致"""

        elif self.role == RoleType.WEREWOLF:
            return """你是狼人，要伪装成好人。
- 像村民一样分析局势，可以适度踩别人（包括狼队友）
- 可以假装怀疑真预言家，帮悍跳狼队友拉票
- 不要暴露狼队友身份
- 发言要自然，2-5句话"""

        elif self.role == RoleType.WITCH:
            return """你是女巫。
- 根据局势决定是否暴露身份
- 如果用了药（救人或毒人），可以适当透露信息帮助好人
- 如果有人跳女巫，要判断真假并考虑是否对跳
- 2-5句话"""

        elif self.role == RoleType.HUNTER:
            return """你是猎人。
- 前期可以暗示身份来威慑狼人（但不要明跳以免被刀）
- 分析局势，帮好人找狼
- 2-5句话"""

        elif self.role == RoleType.GUARD:
            return """你是守卫，不要暴露身份。
- 伪装成村民分析局势
- 不能透露你守护了谁
- 2-5句话"""

        else:
            return """你是村民，没有特殊能力。
- 认真分析每个人的发言，找出逻辑漏洞
- 分辨真假预言家是最重要的任务
- 投票要有自己的判断，不要盲目跟风
- 2-5句话"""

    def _get_last_reasoning(self) -> str:
        return getattr(self, '_last_reasoning', '')

    async def vote_at_day(self, speeches: list[Speech]) -> int:
        alive_ids = self.state.get_alive_ids()

        prompt = f"""你是{ROLE_DISPLAY.get(self.role, '')}，现在是第 {self.state.day_number} 天投票环节。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

今天的发言:
{_build_speech_context(speeches)}

可以投票的目标: {alive_ids}（输入 0 表示弃票）

请根据发言内容和你的身份决定投票给谁（2-3句话说明理由）。

回复格式:
REASONING: <你为什么投给这个人>
VOTE: <目标玩家编号，或 0 弃票>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        vote_str = _parse_response(response, "VOTE")
        self._last_vote_reasoning = _parse_response(response, "REASONING") or ""

        try:
            vote = int(vote_str) if vote_str else 0
        except ValueError:
            vote = 0

        if vote != 0 and vote not in self.state.get_alive_ids():
            vote = await self._revote_with_feedback(vote, self.state.get_alive_ids(), "白天放逐投票")
        return vote

    async def _revote_with_feedback(self, bad_vote: int, valid: list[int], scene: str) -> int:
        """LLM 投了已出局/非法目标时，带纠错反馈重问一次；仍非法则弃票。"""
        prompt = f"""你刚才在{scene}中投给了 {bad_vote} 号，但该玩家已经出局或不在可选范围内，这是废票。
当前可投目标: {valid}（0 表示弃票）
请重新投票，只能从上面的可投目标中选择。

回复格式:
VOTE: <目标玩家编号，或 0 弃票>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        vote_str = _parse_response(response, "VOTE")
        try:
            vote = int(vote_str) if vote_str else 0
        except ValueError:
            vote = 0
        return vote if (vote == 0 or vote in valid) else 0

    def _get_last_vote_reasoning(self) -> str:
        return getattr(self, '_last_vote_reasoning', '')

    # ==================== Sheriff Election ====================

    async def run_for_sheriff(self) -> bool:
        """Decide whether to 上警 (run) or 警下 (not run). Role-weighted random."""
        import random
        weights = {
            RoleType.WEREWOLF: 0.50,   # 狼人积极上警（悍跳）
            RoleType.SEER: 0.80,       # 预言家几乎必须上警
            RoleType.WITCH: 0.30,
            RoleType.HUNTER: 0.25,
            RoleType.GUARD: 0.15,
            RoleType.VILLAGER: 0.20,
        }
        chance = weights.get(self.role, 0.2)
        return random.random() < chance

    async def speak_for_sheriff(self, previous_speeches: list[Speech]) -> str:
        """Give a sheriff campaign speech."""
        badge_flow_hint = ""
        if self.role == RoleType.SEER:
            badge_flow_hint = (
                "\n你作为预言家，请在发言中包含警徽流（例如：先验A号再验B号）。"
                "\n警徽流规则：死后给金水=验的好人，撕警徽=验的狼人。"
            )

        prompt = f"""你是{ROLE_DISPLAY.get(self.role, '')}，现在是警长竞选环节。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

之前的竞选发言:
{_build_speech_context(previous_speeches)}

你正在竞选警长。请发表你的竞选宣言（2-4句话，用中文）：
- 说明你为什么适合当警长
- 暗示你的身份（如果是预言家应该明确跳出来报查验结果）
- 说明你当选后会怎么带领大家找狼人
{badge_flow_hint}

回复格式:
SPEECH: <你的发言内容>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        speech = _parse_response(response, "SPEECH")
        if not speech:
            speech = response.strip()
        return speech or "（请大家多发言，我会认真听。）"

    async def withdraw_from_sheriff(self, speeches: list[Speech]) -> bool:
        """Decide whether to 退水 (withdraw from sheriff election)."""
        prompt = f"""你是{ROLE_DISPLAY.get(self.role, '')}，现在是警长竞选退水环节。
你刚才参加了警长竞选并发了言。

竞选发言:
{_build_speech_context(speeches)}

你可以选择退水（退出竞选）。退水后你失去投票权。
- 如果你是狼人悍跳，被真预言家压制了，可以考虑退水
- 如果你是好人诈身份，达到了目的就可以退水
- 如果你是预言家，一般不应退水

回复格式:
WITHDRAW: YES / NO
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        withdraw_str = _parse_response(response, "WITHDRAW")
        return (withdraw_str or "").upper().startswith("Y")

    async def vote_for_sheriff(self, speeches: list[Speech], candidates: list[int]) -> int:
        """Vote for a sheriff candidate. Only 警下 players vote."""
        prompt = f"""你是{ROLE_DISPLAY.get(self.role, '')}，现在是警长竞选投票环节。
你是警下玩家，负责投票选警长。
{_build_game_context(self.state, self.player)}

候选人发言:
{_build_speech_context(speeches)}

候选人: {candidates}

请投票选出一位警长。考虑谁的发言最可信，谁最像真预言家。

回复格式:
REASONING: <你的分析>
VOTE: <目标玩家编号>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        vote_str = _parse_response(response, "VOTE")
        try:
            vote = int(vote_str) if vote_str else 0
        except ValueError:
            vote = 0
        if vote not in candidates:
            vote = await self._revote_with_feedback(vote if vote else 0, candidates, "警长竞选投票")
        return vote

    # ==================== Self-detonation (自爆) ====================

    async def decide_explode(self) -> bool:
        """Werewolf decides whether to self-detonate (自爆)."""
        if self.role != RoleType.WEREWOLF:
            return False

        alive_wolves = self.state.get_alive_werewolves()
        # 硬止损：最后一匹狼绝不自爆——自爆=0狼=当场认输，永远没有收益。
        if len(alive_wolves) <= 1:
            return False

        fellow = "、".join(str(w.player_id) for w in alive_wolves if w.player_id != self.player_id)
        prompt = f"""你是狼人，现在可以考虑自爆（翻牌出局，跳过白天直接进入黑夜）。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

当前场上存活的狼人共 {len(alive_wolves)} 匹：你和队友 {fellow} 号。

⚠️ 自爆 = 你必定出局、离开本局，不能再发言/投票/夜里刀人。这是"用一条命换掉一个白天"的牺牲战术，不是免费操作，请慎重。

只有同时满足以下两点，才应该自爆（YES）：
1. 你判断【今天白天你或某位队友一定会被投票出局】，且已经没有别的办法挽救；
2. 自爆能吞掉这个白天，把被查杀/被针对的队友救下来。
典型场景：队友悍跳预言家快被识破、或队友吃查杀要被归票，自爆救他。

下列情况【不要自爆】（选 NO）：
- 你这轮大概率不会被票出（好人没聚焦你）——继续潜伏价值更大。
- 仅仅想"跳过白天"——白天对你未必不利，别无谓送命。
- 人数/局势对狼队有利——稳扎稳打，不需要送命。
（你是最后一匹狼的情况，系统已自动禁止自爆。）

默认倾向：不自爆（NO）。只有确信"不自爆今天必丢一匹关键狼、且自爆能挽回"时才 YES。

现在是否自爆？

回复格式:
EXPLODE: YES / NO
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        explode_str = _parse_response(response, "EXPLODE")
        return (explode_str or "").upper().startswith("Y")

    # ==================== Last Words (遗言) ====================

    async def give_last_words(self) -> str:
        """Give last words when eliminated."""
        prompt = f"""你被淘汰了！这是你的遗言。
你的身份是{ROLE_DISPLAY.get(self.role, '')}。
{_build_game_context(self.state, self.player)}

请留下遗言（2-4句话，用中文）。你可以：
- 公布自己的身份
- 指出你怀疑的狼人
- 给好人阵营建议
- 如果你是预言家，通报你的查验结果

回复格式:
LAST_WORDS: <你的遗言>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        words = _parse_response(response, "LAST_WORDS")
        if not words:
            words = response.strip()
        return words or "（……）"

    # ==================== Sheriff Badge Passing ====================

    async def pass_sheriff_badge(self) -> int:
        """Pass sheriff badge when dying. Returns player_id or 0 to tear up."""
        alive_ids = self.state.get_alive_ids()
        # Cannot pass to self
        valid = [i for i in alive_ids if i != self.player_id]

        prompt = f"""你是警长，即将出局。你需要决定将警徽移交给谁（或撕掉警徽）。
{_build_game_context(self.state, self.player)}
{_build_role_context(self.state, self.player)}

可以移交的目标: {valid}
输入 0 表示撕掉警徽（本局不再有警长）。

如果你有验人信息，可以通过警徽传递：
- 验的好人（金水）→ 把警徽给他
- 验的狼人（查杀）→ 撕警徽或给外置位好人

回复格式:
REASONING: <你的分析>
PASS_TO: <目标玩家编号，或 0 撕警徽>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        pass_str = _parse_response(response, "PASS_TO")
        try:
            target = int(pass_str) if pass_str else 0
        except ValueError:
            target = 0
        return target

    # ==================== Sheriff Speaking Direction ====================

    async def choose_speak_direction(self, death_player_id: int | None) -> str:
        """Choose speaking direction. Anchor is the published death (死左/死右);
        on a peaceful night it's the sheriff themself (警左/警右). Never the knife target."""
        if death_player_id is not None:
            anchor_text = f"昨夜死亡: {death_player_id} 号。发言顺序以死者为锚。"
            options_text = "- 死左: 从死者左手边（编号小的一侧）开始发言\n- 死右: 从死者右手边（编号大的一侧）开始发言"
        else:
            anchor_text = "昨晚是平安夜，无人死亡。发言顺序以你（警长）为锚。"
            options_text = "- 警左: 从你左手边（编号小的一侧）开始发言\n- 警右: 从你右手边（编号大的一侧）开始发言"

        prompt = f"""你是警长，现在是第 {self.state.day_number} 天白天。
{_build_game_context(self.state, self.player)}
{anchor_text}

请决定发言顺序：
{options_text}

回复格式:
DIRECTION: LEFT / RIGHT
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        direction_str = _parse_response(response, "DIRECTION")
        return "left" if (direction_str or "").upper().startswith("L") else "right"

    # ==================== Hunter Special ====================

    async def hunter_shoot(self) -> int | None:
        """Hunter chooses a target to shoot when eliminated."""
        alive_ids = self.state.get_alive_ids()

        prompt = f"""你是猎人，你出局了！现在可以开枪带走一名玩家（被刀、被投票出局都能开枪）。
{_build_game_context(self.state, self.player)}

可以选择的目标: {alive_ids}

请选择开枪带走的目标。开枪是猎人的职责：你死后狼人会继续利用你的枪口沉默，只要场上有明显狼面或你生前最怀疑的人，就应该果断开枪带走他。只有在完全无法判断时才选择不开枪（输入 0）。

回复格式:
REASONING: <你的分析>
SHOOT: <目标玩家编号，或 0 不开枪>
"""
        response = await self._chat(self._get_system_prompt(), prompt)
        shoot_str = _parse_response(response, "SHOOT")

        try:
            target = int(shoot_str) if shoot_str else None
        except ValueError:
            target = None

        if target is not None and target != 0 and target not in alive_ids:
            target = None  # 非法目标（幻觉）视为不开枪，交给引擎兜底

        return target
