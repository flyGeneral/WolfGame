from enum import Enum


class Team(Enum):
    GOOD = "good"
    EVIL = "evil"


class RoleType(Enum):
    WEREWOLF = "werewolf"
    VILLAGER = "villager"
    SEER = "seer"
    WITCH = "witch"
    HUNTER = "hunter"
    GUARD = "guard"


ROLE_TEAM = {
    RoleType.WEREWOLF: Team.EVIL,
    RoleType.VILLAGER: Team.GOOD,
    RoleType.SEER: Team.GOOD,
    RoleType.WITCH: Team.GOOD,
    RoleType.HUNTER: Team.GOOD,
    RoleType.GUARD: Team.GOOD,
}

ROLE_DISPLAY = {
    RoleType.WEREWOLF: "狼人",
    RoleType.VILLAGER: "村民",
    RoleType.SEER: "预言家",
    RoleType.WITCH: "女巫",
    RoleType.HUNTER: "猎人",
    RoleType.GUARD: "守卫",
}

TEAM_DISPLAY = {
    Team.GOOD: "好人阵营",
    Team.EVIL: "狼人阵营",
}
