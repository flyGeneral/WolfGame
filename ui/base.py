"""UI abstraction shared by the CLI and web frontends.

The engine and HumanPlayer only talk to this interface, so the same game
logic runs unchanged on the terminal (ui.cli.CliUI) or in a browser
(web.ui.WebUI).

Output contract:
  - 15 structured ``print_*`` methods mirroring the old ui.cli functions
  - ``text(msg, style)`` for ad-hoc lines; style is one of
    info / warn / death / phase / speech / system / dim / red / yellow

Input contract (human player only, one pending prompt at a time):
  - ``input_int(prompt, valid, allow_zero)`` -> int
  - ``input_text(prompt)`` -> str
  - ``input_choice(prompt, choices)`` -> value of the chosen option
"""

from __future__ import annotations


class UI:
    """Abstract user interface: game output + human player input."""

    # ==================== ad-hoc output ====================

    def text(self, msg: str, style: str = ""):
        """Print one styled line ('' = plain)."""
        raise NotImplementedError

    def print_system(self, msg: str):
        self.text(msg, style="system")

    # ==================== structured game events ====================

    def print_welcome(self):
        raise NotImplementedError

    def print_roles(self, players: list, human_id: int):
        raise NotImplementedError

    def print_role_reveal(self, player):
        raise NotImplementedError

    def print_werewolf_info(self, werewolves: list):
        raise NotImplementedError

    def print_night_start(self, day: int):
        raise NotImplementedError

    def print_day_start(self, day: int):
        raise NotImplementedError

    def print_night_result(self, record):
        raise NotImplementedError

    def print_speech(self, speech):
        raise NotImplementedError

    def print_vote_result(self, vote_counts: dict, eliminated: int | None,
                          votes: dict[int, int] | None = None, sheriff_id: int | None = None):
        """vote_counts: {target: tally}; votes: {voter_id: target_id} (0 = abstain);
        sheriff_id marks the vote worth 1.5."""
        raise NotImplementedError

    def print_vote_detail(self, votes: dict[int, int], sheriff_id: int | None = None):
        """Show the full ballot (who voted whom, including abstentions).
        Used for sheriff election votes, where there is no elimination."""
        raise NotImplementedError

    def print_player_eliminated(self, player_id: int, reason: str = ""):
        raise NotImplementedError

    def print_game_over(self, winner):
        raise NotImplementedError

    def print_role_reveal_all(self, players: list):
        raise NotImplementedError

    def print_sheriff_election_start(self):
        raise NotImplementedError

    def print_sheriff_candidates(self, candidates: list):
        raise NotImplementedError

    def print_sheriff_result(self, winner_id: int | None, winner_name: str = ""):
        raise NotImplementedError

    # ==================== flow control ====================

    async def wait_start(self):
        """Wait until the human is ready to begin (CLI: press Enter)."""
        raise NotImplementedError

    # ==================== input primitives ====================
    # Implementations must loop until the answer is valid. `valid`/`allow_zero`
    # let the web frontend render button grids; 0 means "skip" (弃票/不开枪/撕警徽).

    async def input_int(self, prompt: str, valid: list[int] | None = None,
                        allow_zero: bool = False, context: str = "") -> int:
        raise NotImplementedError

    async def input_text(self, prompt: str, context: str = "") -> str:
        raise NotImplementedError

    async def input_choice(self, prompt: str, choices: list[tuple[str, str]],
                           context: str = "") -> str:
        raise NotImplementedError
