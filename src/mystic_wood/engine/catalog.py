"""Source-reviewed Knight, denizen, and spell facts for the Mystic Wood MVP."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CardKind(StrEnum):
    KNIGHT = "knight"
    CHALLENGE = "challenge"
    APPROACH = "approach"
    SPELL = "spell"


@dataclass(frozen=True)
class CardDefinition:
    id: str
    name: str
    kind: CardKind
    prowess: int = 0
    strength: int = 0
    quest: str | None = None
    approach_bonus: str | None = None
    approach_rule: str | None = None
    outcomes: tuple[str, ...] = ()
    reward: str | None = None


def _approach(
    name: str,
    outcomes: tuple[str, ...] = (),
    *,
    prowess: int = 0,
    strength: int = 0,
    approach_bonus: str | None = None,
    approach_rule: str | None = None,
    reward: str | None = None,
) -> CardDefinition:
    return CardDefinition(
        id=name.lower().replace(" ", "-"),
        name=name,
        kind=CardKind.APPROACH,
        prowess=prowess,
        strength=strength,
        approach_bonus=approach_bonus,
        approach_rule=approach_rule,
        outcomes=outcomes,
        reward=reward,
    )


def _challenge(name: str, *, prowess: int = 0, strength: int = 0, reward: str | None = None) -> CardDefinition:
    return CardDefinition(
        name.lower().replace(" ", "-"),
        name,
        CardKind.CHALLENGE,
        prowess=prowess,
        strength=strength,
        reward=reward,
    )


KNIGHTS = (
    CardDefinition("roland", "Roland", CardKind.KNIGHT, prowess=2, strength=2, quest="princess"),
    CardDefinition("guyon", "Guyon", CardKind.KNIGHT, prowess=2, strength=1, quest="cave"),
    CardDefinition("george", "George", CardKind.KNIGHT, prowess=1, strength=3, quest="dragon"),
    CardDefinition("perceval", "Perceval", CardKind.KNIGHT, prowess=3, strength=1, quest="grail"),
    CardDefinition("britomart", "Britomart", CardKind.KNIGHT, prowess=3, strength=1, quest="prince"),
)

DENIZENS_AND_SPELLS = (
    _approach("Horse", strength=2, approach_rule="horse", reward="horse"),
    _approach("Child", approach_rule="rescue-obligation", reward="child"),
    _approach(
        "Merlin",
        ("transport_self", "transport_self", "remains", "remains", "shield", "shield"),
        approach_rule="d6",
    ),
    _approach("Bishop", approach_rule="prayer"),
    _approach(
        "Magician",
        ("storm_and_transport", "storm_and_transport", "remains", "remains", "befriends", "befriends"),
        approach_rule="d6",
    ),
    _challenge("Illusion", prowess=3, reward="direct_to_area"),
    _challenge("Enchantress", prowess=6, reward="transport_self"),
    _challenge("Wizard", prowess=4, reward="lance"),
    _approach(
        "Princess",
        approach_bonus="prowess",
        approach_rule="prowess-total-2-8-transport-9-plus-befriends",
        reward="princess",
    ),
    _approach("Elf", ("transport_self",) * 3 + ("wand",) * 3, approach_rule="d6"),
    _approach("Rogue", ("betrays",) * 3 + ("key",) * 3, approach_rule="d6"),
    _approach(
        "Arch-Mage",
        ("transports_knight",) * 2 + ("transport_self",) * 2 + ("befriends",) * 2,
        approach_rule="d6",
    ),
    _challenge("Dragon", strength=5, reward="dragon"),
    _approach("Sage", ("befriends",) * 6, prowess=2, approach_rule="always-befriends"),
    _approach(
        "Prince",
        prowess=3,
        strength=3,
        approach_bonus="prowess",
        approach_rule="prowess-total-2-7-attacks-8-plus-befriends",
        reward="prince",
    ),
    _approach(
        "Witch",
        ("transport_self", "transport_self", "remains", "remains", "potion", "potion"),
        approach_rule="d6",
    ),
    _challenge("Giant", strength=3, reward="giant-slayer"),
    _challenge("Orc", strength=4, reward="orc-slayer"),
    _approach(
        "Hermit",
        ("transport_self", "remains", "remains", "remains", "blessing", "blessing"),
        approach_rule="d6",
    ),
    _challenge("Wild Boar", strength=1, reward="boar-slayer"),
    _challenge("Troll", strength=2, reward="troll-slayer"),
    _approach("Damsel", approach_rule="rescue-obligation", reward="damsel"),
    _approach("Dwarf", approach_rule="reveals-armour"),
    _challenge("Saracen", prowess=2, strength=2, reward="saracen-slayer"),
    _approach("Druid", ("remains",) * 4 + ("golden_bough",) * 2, approach_rule="d6"),
    _challenge("Wild Ox", strength=1, reward="ox-slayer"),
    CardDefinition("mystic-wind", "Mystic Wind", CardKind.SPELL),
    _approach(
        "Holy Grail",
        prowess=1,
        strength=1,
        approach_bonus="prowess",
        approach_rule="prowess-total-2-8-transport-9-plus-take",
        reward="holy-grail",
    ),
    CardDefinition("mystic-fog", "Mystic Fog", CardKind.SPELL),
    CardDefinition("mystic-horn", "Mystic Horn", CardKind.SPELL),
    _approach("Queen", ("remains",) * 6, approach_rule="d6"),
    _challenge("King", prowess=4, strength=4, reward="become-king"),
)

CARD_CATALOG = {card.id: card for card in (*KNIGHTS, *DENIZENS_AND_SPELLS)}

if len(CARD_CATALOG) != 37 or len(DENIZENS_AND_SPELLS) != 32:
    raise RuntimeError("The reviewed Mystic Wood small-card catalog is incomplete.")
