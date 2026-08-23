"""Game engine: orchestrates the full game flow."""

from __future__ import annotations

import asyncio
import random

from game.state import GameState, Player, GamePhase, Speech, Vote, NightRecord, DayRecord
from game.roles import RoleType, Team, ROLE_DISPLAY, TEAM_DISPLAY
from game.judge import Judge
from players.ai_player import AIPlayer
from players.human import HumanPlayer
from players.base import BasePlayer
from utils.logger import GameLogger
from utils.summary import generate_summary
from utils.day_summary import summarize_day, summarize_sheriff_election
from ui.base import UI
from ui.cli import CliUI
from config import ROLE_DISTRIBUTION, TOTAL_PLAYERS, LOG_DIR

AI_NAMES = [
    "李明", "王芳", "张伟", "赵丽", "陈强",
    "刘洋", "杨静", "周杰", "吴敏", "黄磊",
    "孙悦", "马超", "林涛", "何雪", "郑宇",
]


class GameEngine:
    def __init__(self, human_name: str = "玩家", ui: UI | None = None):
        self.state = GameState()
        self.judge = Judge(self.state)
        self.logger = GameLogger()
        self.human_name = human_name
        self.ui = ui or CliUI()
        self.player_agents: dict[int, BasePlayer] = {}

    # ==================== Setup ====================

    async def setup(self):
        self.ui.print_welcome()

        role_pool = []
        for role_name, count in ROLE_DISTRIBUTION.items():
            role_pool.extend([RoleType(role_name)] * count)
        random.shuffle(role_pool)

        human_id = random.randint(1, TOTAL_PLAYERS)
        used_names: set[str] = {self.human_name} if self.human_name else set()

        players = []
        for i in range(1, TOTAL_PLAYERS + 1):
            if i == human_id:
                name = self.human_name
            else:
                available = [n for n in AI_NAMES if n not in used_names]
                name = available[0] if available else f"玩家{i}"
                used_names.add(name)

            role = role_pool[i - 1]
            team = Team.EVIL if role == RoleType.WEREWOLF else Team.GOOD
            player = Player(player_id=i, name=name, role=role, team=team, is_human=(i == human_id))
            players.append(player)

        self.state.players = players

        for p in players:
            if p.is_human:
                self.player_agents[p.player_id] = HumanPlayer(p, self.state, ui=self.ui)
            else:
                self.player_agents[p.player_id] = AIPlayer(p, self.state)

        self.logger.log_setup(players)
        self.ui.print_roles(players, human_id)

        human_player = next(p for p in players if p.is_human)
        self.ui.print_role_reveal(human_player)

        if human_player.role == RoleType.WEREWOLF:
            self.ui.print_werewolf_info(self.state.get_werewolves())

        role_info = {
            RoleType.WITCH: "解药（救人）+ 毒药（杀人）每夜只用一瓶，12人局全程不可自救",
            RoleType.SEER: "每夜查验一名玩家的身份（好人/狼人）",
            RoleType.GUARD: "每夜可守护一名玩家（含首夜、含守自己），不能连守同一人，同守同救=奶穿死亡",
            RoleType.HUNTER: "被刀/被票出局时可开枪带走一人（被毒不能开枪）",
        }
        if human_player.role in role_info:
            self.ui.text(f"你的能力: {role_info[human_player.role]}", style="info")

        await self.ui.wait_start()

    # ==================== Main Loop ====================

    async def run(self):
        await self.setup()

        while True:
            self.state.day_number += 1

            # Night phase (Night 1 happens first, Seer gets to check)
            await self.night_phase()

            winner = self.state.check_win()
            if winner:
                self.state.winner = winner
                break

            # Day phase (Day 1 includes sheriff election 上警)
            await self.day_phase()

            winner = self.state.check_win()
            if winner:
                self.state.winner = winner
                break

        self.end_game()

    # ==================== Sheriff Election (上警) ====================

    async def sheriff_election(self) -> bool:
        """警长竞选: 上警→发言→退水→警下投票→PK→结果.

        Returns True if a werewolf self-detonated during the election
        (the day must be swallowed → go straight to night).
        """
        self.state.phase = GamePhase.SHERIFF_ELECTION
        self.ui.print_sheriff_election_start()

        # ① 选择上警/警下（只让存活玩家参与；夜里已死的玩家不能上警/投票/当选）
        on_stage: list[Player] = []   # 警上
        off_stage: list[Player] = []  # 警下

        for p in self.state.get_alive_players():
            agent = self.player_agents[p.player_id]
            will_run = await agent.run_for_sheriff()
            if will_run:
                on_stage.append(p)
                self.logger.log(0, "sheriff", f"{p.name} 上警")
            else:
                off_stage.append(p)
                self.logger.log(0, "sheriff", f"{p.name} 警下")

        # Ensure at least 2 on stage
        if len(on_stage) < 2:
            remaining = [p for p in off_stage if not p.is_human]
            needed = 2 - len(on_stage)
            if remaining:
                forced = random.sample(remaining, min(needed, len(remaining)))
                for p in forced:
                    on_stage.append(p)
                    off_stage.remove(p)
                    self.logger.log(0, "sheriff", f"{p.name} 被系统补上警")

        if len(on_stage) > 6:
            on_stage = random.sample(on_stage, 6)

        self.ui.print_sheriff_candidates(on_stage)

        # ② 警上发言 (persisted on state.campaign_speeches for AI memory & 战报)
        campaign_speeches = self.state.campaign_speeches
        random.shuffle(on_stage)

        for candidate in on_stage:
            agent = self.player_agents[candidate.player_id]
            speech_content = await agent.speak_for_sheriff(campaign_speeches)
            speech = Speech(day=0, player_id=candidate.player_id, player_name=candidate.name, content=speech_content)
            campaign_speeches.append(speech)
            self.logger.log(0, "sheriff", f"{candidate.name} 竞选发言: \"{speech_content}\"")
            if not candidate.is_human:
                self.ui.print_speech(speech)

        # ③ 退水（退水者失去本环节投票权，不再进入警下投票名单）
        remaining_candidates: list[Player] = []
        withdrawn_ids: list[int] = []
        for candidate in on_stage:
            agent = self.player_agents[candidate.player_id]
            withdrew = await agent.withdraw_from_sheriff(campaign_speeches)
            if withdrew:
                withdrawn_ids.append(candidate.player_id)
                self.logger.log(0, "sheriff", f"{candidate.name} 退水（失去投票权）")
            else:
                remaining_candidates.append(candidate)
        self.state.election_withdrawn = withdrawn_ids

        # If <1 remaining, nobody wins
        if len(remaining_candidates) < 1:
            self.ui.print_sheriff_result(None)
            self.logger.log(0, "sheriff", "所有候选人退水，无人当选警长")
            return False

        # ④ 警下投票（只有警下玩家投票；退水者无投票权）
        # Check werewolf self-detonation before voting
        if await self._check_werewolf_explode(is_sheriff_phase=True):
            self._handle_election_explosion(remaining_candidates)
            return True  # 自爆吞白天：死讯公布后直接进黑夜

        await self._run_sheriff_ballot(remaining_candidates, campaign_speeches)
        await asyncio.sleep(0.5)
        return False

    def _handle_election_explosion(self, remaining_candidates: list[Player]):
        """警上自爆后的竞选处置（京城大师赛规则）：
        - 双爆（本局第二狼自爆）→ 吞警徽，本局无警长
        - 单爆后仅剩一名候选人 → 自动当选
        - 单爆后仍有 ≥2 候选人 → 竞选暂停，次日天亮公布死讯后续办
        """
        if self.state.werewolf_exploded_count >= 2:
            self.ui.text("双爆吞警徽！本局无警长", style="death")
            self.state.sheriff_id = None
            self.state.election_suspended = False
            self.logger.log(0, "sheriff", "双爆吞警徽，本局无警长")
            return

        pending_ids = [c.player_id for c in remaining_candidates if c.alive]
        if len(pending_ids) == 1:
            self.state.sheriff_id = pending_ids[0]
            w = self.state.get_player(pending_ids[0])
            self.ui.print_sheriff_result(pending_ids[0], w.name if w else "")
            self.logger.log(0, "sheriff", f"自爆后仅剩一名候选人，{w.name if w else pending_ids[0]} 自动当选警长")
        elif len(pending_ids) == 0:
            self.state.sheriff_id = None
            self.logger.log(0, "sheriff", "自爆后无候选人存活，本局无警长")
        else:
            self.state.election_suspended = True
            self.state.election_pending_candidates = pending_ids
            self.ui.text("狼人自爆，竞选暂停，白天被吞掉进入黑夜；次日天亮公布死讯后竞选继续", style="death")
            self.logger.log(0, "sheriff", f"狼人自爆，竞选暂停（剩余候选人: {pending_ids}），次日续办")

    async def _resume_sheriff_election(self) -> bool:
        """续办被单爆暂停的警长竞选（次日天亮、死讯公布之后调用）。
        不补新上警，直接进入警下投票。返回是否又有狼自爆（吞白天进黑夜）。"""
        pending_ids = [pid for pid in self.state.election_pending_candidates if self.state.is_alive(pid)]

        if len(pending_ids) <= 1:
            self.state.election_suspended = False
            if len(pending_ids) == 1:
                self.state.sheriff_id = pending_ids[0]
                w = self.state.get_player(pending_ids[0])
                self.ui.print_sheriff_result(pending_ids[0], w.name if w else "")
                self.logger.log(self.state.day_number, "sheriff",
                                f"竞选续办时仅剩一名候选人，{w.name if w else pending_ids[0]} 自动当选警长")
            else:
                self.state.sheriff_id = None
                self.ui.print_sheriff_result(None)
                self.logger.log(self.state.day_number, "sheriff", "候选人全部出局，本局无警长")
            return False

        self.ui.text(f"📢 昨日竞选被自爆暂停，今日竞选继续（候选人: {pending_ids}，不补新上警）", style="warn")
        self.logger.log(self.state.day_number, "sheriff", f"竞选续办，候选人: {pending_ids}")

        if await self._check_werewolf_explode(is_sheriff_phase=True):
            candidates = [self.state.get_player(pid) for pid in pending_ids if self.state.is_alive(pid)]
            self._handle_election_explosion(candidates)
            return True

        candidates = [self.state.get_player(pid) for pid in pending_ids if self.state.is_alive(pid)]
        self.state.election_suspended = False
        await self._run_sheriff_ballot(candidates, self.state.campaign_speeches)
        return False

    async def _run_sheriff_ballot(self, remaining_candidates: list[Player], speeches: list[Speech]):
        """警下投票 + 平票 PK，产出警长。竞选初选与续办共用。"""
        candidate_ids = [c.player_id for c in remaining_candidates]
        voters = [p for p in self.state.get_alive_players()
                  if p.player_id not in candidate_ids
                  and p.player_id not in self.state.election_withdrawn]
        self.ui.text(f"警下玩家投票（{len(voters)} 人）...", style="warn")

        def _validate(voter: Player, target: int, valid: list[int]) -> int:
            if target not in valid:
                self.logger.log(0, "vote", f"{voter.name} 投票 {target} 号非法（合法: {valid}），转弃票")
                return 0
            return target

        sheriff_votes: dict[int, int] = {}
        for p in voters:
            agent = self.player_agents[p.player_id]
            vote_target = _validate(p, await agent.vote_for_sheriff(speeches, candidate_ids), candidate_ids)
            sheriff_votes[p.player_id] = vote_target
            self.logger.log(0, "sheriff", f"{p.name} 投票给 {vote_target} 号")

        self.ui.print_vote_detail(sheriff_votes)

        vote_counts: dict[int, int] = {}
        for tid in sheriff_votes.values():
            if tid > 0:
                vote_counts[tid] = vote_counts.get(tid, 0) + 1

        if not vote_counts:
            self.ui.print_sheriff_result(None)
            return

        max_votes = max(vote_counts.values())
        top = [pid for pid, v in vote_counts.items() if v == max_votes]

        if len(top) == 1:
            self.state.sheriff_id = top[0]
            winner = self.state.get_player(top[0])
            self.ui.print_sheriff_result(top[0], winner.name if winner else "")
            self.logger.log(0, "sheriff", f"{winner.name if winner else top[0]} 当选警长")
            return

        # PK: tie → PK speeches → revote
        self.ui.text("平票！进入PK发言...", style="warn")
        pk_candidates = [c for c in remaining_candidates if c.player_id in top]
        pk_speeches: list[Speech] = []
        for c in pk_candidates:
            agent = self.player_agents[c.player_id]
            content = await agent.speak_for_sheriff(pk_speeches)
            s = Speech(day=0, player_id=c.player_id, player_name=c.name, content=content)
            pk_speeches.append(s)
            speeches.append(s)  # also persist PK speeches for AI memory
            if not c.is_human:
                self.ui.print_speech(s)

        pk_votes: dict[int, int] = {}
        for p in voters:
            agent = self.player_agents[p.player_id]
            vt = _validate(p, await agent.vote_for_sheriff(pk_speeches, top), top)
            pk_votes[p.player_id] = vt
        self.ui.print_vote_detail(pk_votes)

        pk_counts: dict[int, int] = {}
        for tid in pk_votes.values():
            if tid > 0:
                pk_counts[tid] = pk_counts.get(tid, 0) + 1

        if pk_counts:
            pk_max = max(pk_counts.values())
            pk_top = [pid for pid, v in pk_counts.items() if v == pk_max]
            if len(pk_top) == 1:
                self.state.sheriff_id = pk_top[0]
                w = self.state.get_player(pk_top[0])
                self.ui.print_sheriff_result(pk_top[0], w.name if w else "")
                self.logger.log(0, "sheriff", f"{w.name if w else pk_top[0]} 当选警长（PK）")
                return
        self.ui.print_sheriff_result(None)
        self.logger.log(0, "sheriff", "PK再次平票，警徽流失")

    # ==================== Night Phase ====================

    async def night_phase(self):
        night_num = self.state.day_number
        self.ui.print_night_start(night_num)

        guard_target = None
        werewolf_target = None
        seer_target = None
        witch_action = None
        witch_poison_target = None

        # ① Werewolves (狼人) — 京城大师赛顺序第一，两阶段：讨论轮 → 定刀轮
        werewolves = self.state.get_alive_werewolves()
        if werewolves:
            self.ui.print_system("狼人正在讨论击杀目标...")

            # 讨论轮：按座次逐个表态（建议+理由），互相可见
            suggestions: list[dict] = []
            for wolf in werewolves:
                agent = self.player_agents[wolf.player_id]
                result = await agent.wolf_suggest(suggestions)
                target = result.get("target")
                reasoning = result.get("reasoning", "")
                suggestions.append({"player_id": wolf.player_id, "target": target, "reasoning": reasoning})
                reason_text = f" — 理由: {reasoning}" if reasoning else ""
                self.logger.log_night_action(night_num, wolf.player_id, "狼人讨论",
                                              f"建议刀 {target} 号{reason_text}" if target else f"暂无倾向{reason_text}")

            # 定刀轮：看完所有意见后各自投票，多数决（平票随机）
            werewolf_votes: dict[int, int] = {}
            for wolf in werewolves:
                agent = self.player_agents[wolf.player_id]
                t = await agent.wolf_vote_kill(suggestions)
                if t and t > 0:
                    werewolf_votes[t] = werewolf_votes.get(t, 0) + 1
                    self.logger.log_night_action(night_num, wolf.player_id, "狼人定刀", f"投刀 {t} 号")

            if werewolf_votes:
                max_votes = max(werewolf_votes.values())
                top = [t for t, v in werewolf_votes.items() if v == max_votes]
                werewolf_target = random.choice(top) if top else None
            else:
                # 规则上狼人必须刀人：全员弃刀时随机定刀兜底
                prey = [p.player_id for p in self.state.get_alive_players() if p.team != Team.EVIL]
                if prey:
                    werewolf_target = random.choice(prey)
                    self.logger.log_night_action(night_num, 0, "狼人定刀",
                                                  f"狼队全员弃刀，系统随机定刀 {werewolf_target} 号兜底")

        # ② Witch (女巫) — 京城大师赛顺序第二
        self.state.night_record = NightRecord(night=night_num, werewolf_target=werewolf_target)
        witch_player = self._get_player_by_role(RoleType.WITCH)
        if witch_player and witch_player.alive:
            agent = self.player_agents[witch_player.player_id]
            self.ui.print_system("女巫正在行动...")
            result = await agent.act_at_night()
            witch_action = result.get("action", "none")
            witch_poison_target = result.get("poison_target")
            witch_reasoning = result.get("reasoning", "")
            detail = self._witch_detail(witch_action, witch_poison_target)
            if witch_reasoning:
                detail += f" — 理由: {witch_reasoning}"
            self.logger.log_night_action(night_num, witch_player.player_id, "女巫行动", detail)

        # ③ Seer (预言家) — 京城大师赛顺序第三
        seer_player = self._get_player_by_role(RoleType.SEER)
        if seer_player and seer_player.alive:
            agent = self.player_agents[seer_player.player_id]
            self.ui.print_system("预言家正在查验...")
            result = await agent.act_at_night()
            seer_target = result.get("target")
            seer_reasoning = result.get("reasoning", "")
            self.logger.log_night_action(night_num, seer_player.player_id,
                                          "预言家行动", f"查验 {seer_target} 号 — 理由: {seer_reasoning}" if seer_target and seer_reasoning else f"查验 {seer_target} 号" if seer_target else "未查验")

        # ④ Guard (守卫) — 京城大师赛顺序第四
        guard_player = self._get_player_by_role(RoleType.GUARD)
        if guard_player and guard_player.alive:
            agent = self.player_agents[guard_player.player_id]
            self.ui.print_system("守卫正在行动...")
            result = await agent.act_at_night()
            guard_target = result.get("target")
            guard_reasoning = result.get("reasoning", "")
            self.logger.log_night_action(night_num, guard_player.player_id,
                                          "守卫行动", f"守护 {guard_target} 号" if guard_target else f"空守 — 理由: {guard_reasoning}" if guard_reasoning else "空守")

        # ⑤ Resolve
        record = self.judge.resolve_night(guard_target=guard_target, werewolf_target=werewolf_target,
                                           seer_target=seer_target, witch_action=witch_action,
                                           witch_poison_target=witch_poison_target)
        self.logger.log_night_result(night_num, record.deaths)
        self.state.is_first_night = False

        # 死讯不在天亮立即公布：第 1 天先进行警长竞选，之后再公布（京城大师赛规则）。
        # 公布统一放在 day_phase 里。

        # Show seer result to human
        human = self._get_human_player()
        if human and human.role == RoleType.SEER and seer_target is not None:
            target = self.state.get_player(seer_target)
            if target:
                result_text = "狼人" if target.team == Team.EVIL else "好人"
                self.ui.text(f"🔍 查验结果: {seer_target} 号是【{result_text}】", style="info")

        await asyncio.sleep(0.5)

    # ==================== Day Phase ====================

    async def day_phase(self):
        day_num = self.state.day_number
        self.ui.print_day_start(day_num)

        # Day 1: 上警竞选（京城大师赛: 天亮先竞选警长，不直接宣布死讯）
        exploded_in_election = False
        if day_num == 1:
            exploded_in_election = await self.sheriff_election()
            await self._finalize_election()  # summarize election speeches for AI memory
            if self.state.check_win():
                return

        # Show sheriff
        sheriff = None
        if self.state.sheriff_id:
            sheriff = self.state.get_player(self.state.sheriff_id)
            if sheriff and sheriff.alive:
                self.ui.text(f"🏅 警长: {sheriff.player_id} 号 {sheriff.name}（1.5票）", style="info")

        # Announce night deaths（第 1 天在警长竞选之后才公布）
        night_deaths = self.state.night_record.deaths if self.state.night_record else []
        self.ui.print_night_result(self.state.night_record)

        # Process night deaths: last words, hunter, badge
        for death_id in night_deaths:
            dead_player = self.state.get_player(death_id)

            # 首夜死者有遗言（京城大师赛规则；第 2 夜起夜间死亡无遗言）
            if day_num == 1 or self.state.is_first_night:
                if dead_player and death_id not in self.state.last_words_given:
                    await self._give_last_words(death_id)
                    self.state.last_words_given.append(death_id)

            # Hunter killed at night
            if dead_player and dead_player.role == RoleType.HUNTER and self.state.hunter_can_shoot:
                await self._hunter_shoot(death_id)

            # Sheriff died → pass badge
            if self.state.sheriff_id == death_id:
                await self._pass_sheriff_badge(death_id)

        if self.state.check_win():
            return

        # 竞选阶段自爆：死讯与遗言处理完毕后，吞掉白天直接进黑夜
        if exploded_in_election:
            self.ui.text("💥 白天被自爆吞掉，跳过发言与投票，直接进入黑夜", style="warn")
            self.logger.log(day_num, "day", "竞选阶段狼人自爆，白天被吞掉，直接进入黑夜")
            return

        # 竞选被单爆暂停 → 今日续办（京城大师赛：次日天亮公布死讯后竞选继续）
        if self.state.election_suspended:
            if await self._resume_sheriff_election():
                await self._finalize_election()
                if self.state.check_win():
                    return
                self.ui.text("💥 白天被自爆吞掉，跳过发言与投票，直接进入黑夜", style="warn")
                self.logger.log(day_num, "day", "竞选续办中狼人自爆，白天被吞掉，直接进入黑夜")
                return
            await self._finalize_election()
            if self.state.check_win():
                return
            sheriff = None
            if self.state.sheriff_id:
                sheriff = self.state.get_player(self.state.sheriff_id)
                if sheriff and sheriff.alive:
                    self.ui.text(f"🏅 警长: {sheriff.player_id} 号 {sheriff.name}（1.5票）", style="info")

        # Self-detonation check before discussion
        if await self._check_werewolf_explode(is_sheriff_phase=False):
            return

        day_record = DayRecord(day=day_num)
        self.state.day_record = day_record

        # Speaking order: 有死者以死者为锚（死左/死右）；平安夜以警长为锚（警左/警右）。
        # 永远不用刀口做锚——那会泄露狼人的目标。
        alive_players = self.state.get_alive_players()
        death_id_for_order = night_deaths[-1] if night_deaths else None

        anchor_id = death_id_for_order
        direction = "right"
        if sheriff and sheriff.alive:
            direction = await self.player_agents[sheriff.player_id].choose_speak_direction(death_id_for_order)
            if anchor_id is None:
                anchor_id = sheriff.player_id
                self.ui.text(f"警长选择发言方向: {'警左' if direction == 'left' else '警右'}（平安夜，以警长为锚）", style="info")
            else:
                self.ui.text(f"警长选择发言方向: {'死左' if direction == 'left' else '死右'}", style="info")

        speak_order = self._build_speak_order(alive_players, anchor_id, direction)

        # Sheriff speaks last (归票)
        if sheriff and sheriff.alive and sheriff in speak_order:
            speak_order.remove(sheriff)
            speak_order.append(sheriff)

        self.ui.print_system(f"发言顺序: {[p.player_id for p in speak_order]}")

        # Speeches
        for speaker in speak_order:
            agent = self.player_agents[speaker.player_id]
            speech_content = await agent.speak_at_day(day_record.speeches)
            speech = Speech(day=day_num, player_id=speaker.player_id, player_name=speaker.name, content=speech_content)
            day_record.speeches.append(speech)
            reasoning = getattr(agent, '_get_last_reasoning', lambda: '')()
            log_detail = f"{speaker.name} 发言: \"{speech_content}\""
            if reasoning:
                log_detail += f" [💭 {reasoning}]"
            self.logger.log(day_num, "day", log_detail)
            if not speaker.is_human:
                self.ui.print_speech(speech)

        # Self-detonation before voting
        if await self._check_werewolf_explode(is_sheriff_phase=False):
            # The discussion still happened publicly — persist it for AI memory before ending the day.
            await self._finalize_day_record(day_record)
            return

        # Voting
        self.ui.text("🗳️  开始投票", style="phase")
        if sheriff and sheriff.alive:
            self.ui.text(f"（警长 {sheriff.player_id} 号投票算 1.5 票）", style="info")

        votes: dict[int, int] = {}
        alive_ids = {p.player_id for p in alive_players}
        for voter in alive_players:
            agent = self.player_agents[voter.player_id]
            vote_target = await agent.vote_at_day(day_record.speeches)
            if vote_target not in alive_ids:
                self.logger.log(day_num, "vote", f"{voter.player_id} 号投票 {vote_target} 号非法（不在存活名单），转弃票")
                vote_target = 0
            vote = Vote(day=day_num, voter_id=voter.player_id, target_id=vote_target)
            day_record.votes.append(vote)
            votes[voter.player_id] = vote_target
            voting_reasoning = getattr(agent, '_get_last_vote_reasoning', lambda: '')()
            vote_log = f"{voter.player_id} 号投票给 {vote_target} 号" if vote_target > 0 else f"{voter.player_id} 号投了弃票"
            if voting_reasoning:
                vote_log += f" [💭 {voting_reasoning}]"
            self.logger.log(day_num, "vote", vote_log)

        def _tally(votes: dict[int, int]) -> dict[int, float]:
            counts: dict[int, float] = {}
            for voter_id, target_id in votes.items():
                if target_id > 0:
                    weight = 1.5 if (voter_id == self.state.sheriff_id) else 1
                    counts[target_id] = counts.get(target_id, 0) + weight
            return counts

        # Tally — sheriff 1.5x
        vote_counts = _tally(votes)

        eliminated_id = None
        if vote_counts:
            max_votes = max(vote_counts.values())
            top_candidates = [pid for pid, count in vote_counts.items() if count == max_votes]

            if len(top_candidates) > 1:
                # 平票 PK（京城大师赛）：平票者各发言一次 → 其余玩家重投 → 再平则平安日
                self.ui.text(f"📊 平票！{top_candidates} 进入PK发言，发言后其余玩家重新投票", style="warn")
                self.logger.log(day_num, "vote", f"放逐平票: {top_candidates}，进入PK")
                pk_speechers = [p for p in alive_players if p.player_id in top_candidates]
                for speaker in pk_speechers:
                    agent = self.player_agents[speaker.player_id]
                    content = await agent.speak_at_day(day_record.speeches)
                    speech = Speech(day=day_num, player_id=speaker.player_id, player_name=speaker.name, content=content)
                    day_record.speeches.append(speech)
                    self.logger.log(day_num, "day", f"{speaker.name} PK发言: \"{content}\"")
                    if not speaker.is_human:
                        self.ui.print_speech(speech)

                pk_votes: dict[int, int] = {}
                pk_valid = set(top_candidates)
                for voter in alive_players:
                    if voter.player_id in pk_valid:
                        continue  # 平票者不参与重投
                    agent = self.player_agents[voter.player_id]
                    vt = await agent.vote_at_day(day_record.speeches)
                    if vt not in pk_valid:
                        self.logger.log(day_num, "vote", f"{voter.player_id} 号PK投票 {vt} 号非法，转弃票")
                        vt = 0
                    pk_votes[voter.player_id] = vt
                    self.logger.log(day_num, "vote", f"{voter.player_id} 号PK投票给 {vt} 号" if vt > 0 else f"{voter.player_id} 号PK弃票")

                pk_counts = _tally(pk_votes)
                self.ui.print_vote_detail(pk_votes)
                if pk_counts:
                    pk_max = max(pk_counts.values())
                    pk_top = [pid for pid, count in pk_counts.items() if count == pk_max]
                    if len(pk_top) == 1:
                        top_candidates = pk_top
                    else:
                        top_candidates = []
                        self.ui.text("🕊️ PK再次平票，今日无人出局（平安日），进入黑夜", style="warn")
                        self.logger.log(day_num, "vote", f"PK再次平票: {pk_top}，无人出局")
                else:
                    top_candidates = []

            if len(top_candidates) == 1:
                eliminated_id = top_candidates[0]
                self.state.kill_player(eliminated_id)
                day_record.eliminated = eliminated_id
                self.logger.log_day_elimination(day_num, eliminated_id)

        self.ui.print_vote_result(vote_counts, eliminated_id, votes=votes, sheriff_id=self.state.sheriff_id)

        # Eliminated player: last words + hunter shoot + badge pass
        if eliminated_id is not None:
            # Last words for day elimination
            if eliminated_id not in self.state.last_words_given:
                await self._give_last_words(eliminated_id)
                self.state.last_words_given.append(eliminated_id)

            eliminated_player = self.state.get_player(eliminated_id)

            if eliminated_player and eliminated_player.role == RoleType.HUNTER and self.state.hunter_can_shoot:
                await self._hunter_shoot(eliminated_id)

            if self.state.sheriff_id == eliminated_id:
                await self._pass_sheriff_badge(eliminated_id)

        await self._finalize_day_record(day_record)
        await asyncio.sleep(0.5)

    # ==================== Helpers ====================

    def _build_speak_order(self, alive: list[Player], death_id: int | None, direction: str) -> list[Player]:
        """Build circular speaking order based on death and direction."""
        if not death_id or death_id not in [p.player_id for p in alive]:
            # No death or death not in alive list: random start
            idx = random.randint(0, len(alive) - 1)
            return alive[idx:] + alive[:idx]

        # Find the index of the death in the full player list
        # Speaking goes in circular order from that position
        all_ids = [p.player_id for p in self.state.players]
        death_pos = all_ids.index(death_id)

        if direction == "left":
            # 死左: from death_pos-1 going backwards (smaller numbers)
            ordered_ids = list(reversed(all_ids[:death_pos])) + list(reversed(all_ids[death_pos:]))
        else:
            # 死右: from death_pos+1 going forward (larger numbers)
            ordered_ids = all_ids[death_pos+1:] + all_ids[:death_pos]

        # Filter to alive players in that order
        alive_ids = {p.player_id for p in alive}
        ordered_alive = [self.state.get_player(pid) for pid in ordered_ids if pid in alive_ids]
        return ordered_alive

    async def _check_werewolf_explode(self, is_sheriff_phase: bool = False) -> bool:
        """Check if any werewolf wants to self-detonate. Returns True if explosion occurred."""
        for p in self.state.get_alive_werewolves():
            agent = self.player_agents[p.player_id]
            will_explode = await agent.decide_explode()
            if will_explode:
                self.state.kill_player(p.player_id)
                self.state.werewolf_exploded_count += 1
                self.state.exploded_players.append(p.player_id)  # 自爆=公开翻牌，AI 上下文需要知道
                self.ui.text(f"💥 {p.player_id} 号狼人自爆！", style="death")
                self.logger.log(self.state.day_number, "night", f"狼人 {p.player_id} 号自爆出局")

                # 自爆的狼若是警长，警徽同样要移交（不能凭空蒸发）
                if self.state.sheriff_id == p.player_id:
                    await self._pass_sheriff_badge(p.player_id)
                return True
        return False

    async def _give_last_words(self, player_id: int):
        """Give last words for a dying player."""
        agent = self.player_agents[player_id]
        self.ui.text(f"💬 {player_id} 号玩家留遗言:", style="warn")
        words = await agent.give_last_words()
        self.logger.log(self.state.day_number, "day", f"{player_id} 号遗言: \"{words}\"")
        self.ui.text(f"\"{words}\"", style="speech")

    async def _pass_sheriff_badge(self, sheriff_id: int):
        """Sheriff passes badge when dying."""
        agent = self.player_agents[sheriff_id]
        self.ui.text(f"🏅 警长 {sheriff_id} 号即将出局，移交警徽...", style="warn")
        target = await agent.pass_sheriff_badge()
        if target > 0 and self.state.is_alive(target):
            self.state.sheriff_id = target
            self.ui.text(f"警徽移交给 {target} 号", style="info")
            self.logger.log(self.state.day_number, "day", f"警徽从 {sheriff_id} 号移交给 {target} 号")
        else:
            self.state.sheriff_id = None
            self.ui.text("警徽被撕毁，本局不再有警长", style="info")
            self.logger.log(self.state.day_number, "day", "警徽被撕毁")

    async def _hunter_shoot(self, hunter_id: int):
        self.ui.text(f"🔫 {hunter_id} 号猎人可以开枪！", style="death")
        agent = self.player_agents[hunter_id]
        target = await agent.hunter_shoot()
        if target is not None and target > 0 and self.state.is_alive(target):
            self.state.kill_player(target)
            if self.state.day_record:
                self.state.day_record.hunter_shot = target
            self.logger.log_hunter_shoot(self.state.day_number, hunter_id, target)
            self.ui.print_player_eliminated(target, "（被猎人带走）")

            # Hunter's target gives last words
            if target not in self.state.last_words_given:
                await self._give_last_words(target)
                self.state.last_words_given.append(target)

            # If sheriff is shot, pass badge
            if self.state.sheriff_id == target:
                await self._pass_sheriff_badge(target)
        else:
            self.ui.text("猎人选择了不开枪", style="dim")

    async def _finalize_day_record(self, day_record: DayRecord):
        """Generate the AI cross-day memory summary for this day's discussion, then persist the record.

        Summarizing once per day (shared by all AIs) is far cheaper than re-injecting every raw
        speech on later days. Generation failures are non-fatal — we just log and move on, so a
        flaky LLM call can never break the game flow.
        """
        if day_record.speeches:
            try:
                day_record.summary = await summarize_day(self.state, day_record)
                if day_record.summary:
                    self.logger.log(day_record.day, "day",
                                    f"【AI记忆】第{day_record.day}天发言立场摘要:\n{day_record.summary}")
            except Exception as e:
                self.logger.log(day_record.day, "day", f"（第{day_record.day}天发言总结生成失败: {e}）")
        self.state.day_history.append(day_record)

    async def _finalize_election(self):
        """Generate the AI memory summary for the day-1 sheriff election speeches.

        Called right after sheriff_election() returns, so the sheriff result is already known and
        can be folded into the summary. Failures are non-fatal.
        """
        if not self.state.campaign_speeches:
            return
        try:
            self.state.election_summary = await summarize_sheriff_election(self.state)
            if self.state.election_summary:
                self.logger.log(1, "sheriff", f"【AI记忆】警长竞选发言立场摘要:\n{self.state.election_summary}")
        except Exception as e:
            self.logger.log(1, "sheriff", f"（警长竞选发言总结生成失败: {e}）")

    def end_game(self):
        self.state.phase = GamePhase.GAME_OVER
        winner_name = "好人阵营" if self.state.winner == Team.GOOD else "狼人阵营"
        self.logger.log_game_end(winner_name, self.state.players)
        self.ui.print_game_over(self.state.winner)
        self.ui.print_role_reveal_all(self.state.players)
        filepath = generate_summary(self.state, self.logger, LOG_DIR)
        self.ui.text(f"📄 对局总结已生成: {filepath}", style="info")

    @staticmethod
    def _witch_detail(action: str, poison_target: int | None) -> str:
        if action == "save": return "使用解药"
        if action == "poison": return f"使用毒药毒杀 {poison_target} 号"
        return "未使用药"

    def _get_player_by_role(self, role: RoleType) -> Player | None:
        players = self.state.get_players_by_role(role)
        return players[0] if players else None

    def _get_human_player(self) -> Player | None:
        for p in self.state.players:
            if p.is_human:
                return p
        return None
