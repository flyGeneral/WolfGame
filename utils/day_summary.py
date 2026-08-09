"""Day-discussion summarizer — cross-day memory for AI players.

Each completed day's public speeches are summarized ONCE (right after the day ends)
into a per-player stance summary and stored on ``DayRecord.summary``. Later days'
AI decisions read these summaries via ``_build_game_context``, giving AIs memory of
past discussions (who claimed what, who suspects whom, who sides with whom) without
re-injecting every raw speech — token-cheap and keeps the model focused.

The summarizer only ever sees PUBLIC information (speeches + vote tally), so it
cannot leak role-private data.
"""

from __future__ import annotations

from llm.client import get_llm_client
from game.state import DayRecord, GameState

# Allow longer output than the default player turn — a full day can have ~11 speakers.
_SUMMARY_MAX_TOKENS = 800

_SUMMARY_SYSTEM_PROMPT = (
    "你是狼人杀对局记录员，擅长把冗长的白天发言提炼成简洁客观的立场摘要。"
    "只基于发言内容总结玩家【公开表达】的信息，不要推测任何人的真实身份。用中文输出。"
)


def _format_votes(day_record: DayRecord) -> str:
    """Compact vote tally, or a note if voting did not happen."""
    if not day_record.votes:
        return "（本日未进行投票）"

    tally: dict[int, int] = {}
    for v in day_record.votes:
        if v.target_id > 0:
            tally[v.target_id] = tally.get(v.target_id, 0) + 1

    if not tally:
        return "全部弃票，无人出局"

    parts = [f"{tid}号{cnt}票" for tid, cnt in sorted(tally.items(), key=lambda x: -x[1])]
    text = ", ".join(parts)
    if day_record.eliminated:
        text += f" → {day_record.eliminated}号被放逐"
    return text


async def summarize_day(state: GameState, day_record: DayRecord) -> str | None:
    """Summarize one day's public discussion into a per-player stance summary.

    Returns the summary text, or ``None`` if there is nothing to summarize / generation
    failed (the caller treats ``None`` as "no memory for this day").
    """
    if not day_record.speeches:
        return None

    speech_text = "\n".join(
        f"{s.player_id}号 {s.player_name}: \"{s.content}\""
        for s in day_record.speeches
    )

    prompt = f"""你是狼人杀对局记录员。下面是第 {day_record.day} 天白天的公开发言与投票结果，请提炼成每个玩家的【立场摘要】，供后续天数回顾。

【第 {day_record.day} 天发言】
{speech_text}

【投票结果】
{_format_votes(day_record)}

要求：
- 按发言玩家的编号逐个总结，每个玩家一行，格式「<编号>号: <一句话立场>」
- 每行提炼该玩家公开发言中表达的关键信息（按出现的先后/重要性）：
  · 是否跳身份（跳预言家/女巫/猎人/守卫/村民），报了金水还是查杀、给了谁
  · 怀疑谁是狼人、认为谁是好人
  · 倾向站边谁、攻击/踩谁
- 只总结发言中【明确表达】的信息，绝不推测玩家真实身份
- 简短客观，每人一句话，不要复述原话

回复格式（只输出摘要，不要额外解释）:
DAY_SUMMARY:
<编号>号: <立场>
<编号>号: <立场>
..."""

    client = get_llm_client()
    response = await client.chat_async(_SUMMARY_SYSTEM_PROMPT, prompt, max_tokens=_SUMMARY_MAX_TOKENS)
    return _extract_block(response, "DAY_SUMMARY")


async def summarize_sheriff_election(state: GameState) -> str | None:
    """Summarize the day-1 sheriff election speeches into a per-player stance summary.

    Election speeches are information-dense (who jumped seer, badge flow, who withdrew), so they
    get their own summary rather than being mixed into the day-1 discussion summary. Only public
    info is used (speeches + the known sheriff result).
    """
    if not state.campaign_speeches:
        return None

    speech_text = "\n".join(
        f"{s.player_id}号 {s.player_name}: \"{s.content}\""
        for s in state.campaign_speeches
    )

    if state.sheriff_id:
        sheriff = state.get_player(state.sheriff_id)
        result_text = f"{state.sheriff_id}号{sheriff.name if sheriff else ''} 当选警长"
    else:
        result_text = "无人当选警长（全员退水 / 双爆吞警徽 / 平票流失）"

    prompt = f"""你是狼人杀对局记录员。下面是第1天早上【警长竞选】环节的公开发言与结果，请提炼成每个上警玩家的【立场摘要】，供后续天数回顾。

【竞选发言】
{speech_text}

【竞选结果】
{result_text}

要求：
- 按发言玩家编号逐个总结，每个玩家一行，格式「<编号>号: <一句话立场>」
- 每行提炼该玩家竞选发言中表达的关键信息（按重要性）：
  · 是否跳身份（尤其是跳预言家），报了金水还是查杀、给了谁
  · 是否报了警徽流（今晚验谁、明晚验谁）
  · 怀疑谁是狼、站边谁、攻击/踩谁
  · 是否后来退水
- 只总结发言中【明确表达】的信息，绝不推测真实身份
- 简短客观，每人一句话，不要复述原话

回复格式（只输出摘要，不要额外解释）:
ELECTION_SUMMARY:
<编号>号: <立场>
<编号>号: <立场>
..."""

    client = get_llm_client()
    response = await client.chat_async(_SUMMARY_SYSTEM_PROMPT, prompt, max_tokens=_SUMMARY_MAX_TOKENS)
    return _extract_block(response, "ELECTION_SUMMARY")


def _extract_block(response: str, marker: str) -> str | None:
    """Pull a ``MARKER:`` block out of the model response. Lenient: falls back to raw text."""
    if not response:
        return None
    idx = response.lower().find(marker.lower())
    if idx != -1:
        rest = response[idx + len(marker):]
        rest = rest.lstrip(":： \t\r\n")  # drop the colon after the marker
        return rest.strip() or None
    return response.strip() or None
