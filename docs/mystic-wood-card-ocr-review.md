# Mystic Wood card OCR review

**Source:** supplied Avalon Hill scan, `reference/Avalon Hill - Mystic Wood - Fantasy Boardgame.pdf`  
**Review scope:** five Knight cards (PDF p. 12) and the 32 face-up denizen/spell cards (pp. 13–14). This is a mechanics index, not a verbatim transcription of copyrighted card prose. The large map cards on pp. 15–30 still need a separate topology/data review.

## Method and reading conventions

The PDF has no text layer. I extracted the embedded page scans at their original resolution, cropped the small cards, ran English Tesseract OCR with two page-segmentation modes and both orientations, then visually checked card faces and the reversed trophy/item sections. I cross-checked applicable interpretations against rules pages 5–11.

The card symbols are easy to invert when reading the scan: the **circle at upper left is Prowess**; the **spearhead at upper right is Strength** (rules p. 5). A value printed on the opposite end of a card is its flipped trophy/item value, not a second front-face stat. Challenge cards use only the applicable stat(s), as stated in the rules (p. 7).

## Knight cards (p. 12)

Stats are shown as `Prowess / Strength`.

| Knight | Stats | Quest / printed special rule |
|---|---:|---|
| Roland | 2 / 2 | Leave the Wood with the Princess. |
| Guyon | 2 / 1 | Spend three full turns in the Cave; receives a +1 approach-roll bonus against denizens. |
| George | 1 / 3 | Slay the Dragon. The rules additionally require George to do so without another Knight's help. |
| Perceval | 3 / 1 | Leave the Wood with the Holy Grail. |
| Britomart | 3 / 1 | Leave the Wood with the Prince. Her King restrictions are also stated in the rules. |

**Handwritten note on Guyon's scan:** the user read the pencil annotation as “Requirement: bough.” This is a later handwritten note, not printed card text or authoritative rules; it is not included in Guyon's verified quest mechanics.

## Denizen and spell cards (pp. 13–14)

Front-face stats are listed as `Prowess / Strength`; `—` means no front-face stat symbol was visible. Mechanics below are concise OCR-derived summaries. Approach ranges are d6 faces unless the card adds Prowess to the approach roll.

| Card | Stats | OCR-derived mechanics |
|---|---:|---|
| Horse | — / 2 | Runs by the direction table on its approach roll; if it cannot move, it befriends the Knight. A ridden Horse adds 2 Strength. |
| Child | — / — | The drawing Knight must deliver it to the Earthly Gate; delivery grants +1 Prowess. Its flipped face marks the Child-saver bonus. |
| Merlin | — / — | 1–2 transports itself; 3–4 remains; 5–6 yields a Shield. The Shield is a +1 Strength thing. |
| Bishop | — / — | A Knight may spend three full turns in prayer with him to receive a Ring; the Ring is +1 Strength. |
| Magician | — / — | 1–2 creates a storm and transports itself; 3–4 remains; 5–6 befriends. As a companion, can create a three-turn storm in a chosen area and transport itself; its power is used at the start of a turn. |
| Illusion | 3 / — | Challenge card. If defeated, the Knight may direct it to an area not occupied by a Knight. |
| Enchantress | 6 / — | Challenge card. A defeated Enchantress transports herself; a captured Knight escapes her on a 6. |
| Wizard | 4 / — | Challenge card. Defeating him yields a Lance, worth +1 Strength. |
| Princess | 1 / — | Add the Knight's Prowess to the approach roll: 2–8 transports her to the Gate in the other Wood; 9+ befriends. As a companion she adds 1 Prowess, but will not assist against the King. |
| Elf | — / — | 1–3 transports itself; 4–6 yields the Wand. The Wand permits its bearer to rotate the current area 180° at the start of a turn. |
| Rogue | — / — | 1–3 betrays the Knight to the Tower; 4–6 yields the Key, which releases a prisoner. |
| Arch-Mage | — / — | 1–2 transports the Knight; 3–4 transports itself; 5–6 befriends. As a companion, transports the Knight to a chosen area and remains; its power is used at the start of a turn. |
| Dragon | — / 5 | Challenge card. Unless George defeats it, it flies to the Gate in the other Wood; George's quest must be completed without assistance. |
| Sage | 2 / — | Always befriends, adds his Prowess to the Knight once, then disappears. |
| Prince | 3 / 3 | Add the Knight's Prowess to the approach roll. 2–7 attacks; if defeated he befriends; 8+ befriends. As a companion he assists once, then remains, and will not assist against the King. |
| Witch | — / — | 1–2 transports herself; **3–4 remains**; 5–6 yields a Potion worth +1 Strength. The scan/OCR looked like `3,7`; the user confirmed the intended second band is `3,4`. |
| Giant | — / 3 | Challenge card. Defeating it gives the vanquisher a +1 Prowess Giant-slayer trophy. |
| Orc | — / 4 | Challenge card. Defeating it gives the vanquisher a +1 Prowess Orc-slayer trophy. |
| Hermit | — / — | 1 transports himself; 2–4 remains; 5–6 yields a Blessing marked +1 Prowess. The rules' list of reusable “things” does not include Blessing, so treat it as a Prowess gain rather than an ordinary item. |
| Wild Boar | — / 1 | Challenge card. Defeating it gives the vanquisher a +1 Prowess Boar-slayer trophy. |
| Troll | — / 2 | Challenge card. Defeating it gives the vanquisher a +1 Prowess Troll-slayer trophy. |
| Damsel | — / — | The drawing Knight must deliver her to the Queen; delivery grants +1 Prowess. Her flipped face records the Damsel-rescuer bonus. |
| Dwarf | — / — | Encountering him reveals the Armour's corresponding area; the Dwarf then disappears and the Armour appears there as a loose thing. Armour is +2 Strength. |
| Saracen | 2 / 2 | Challenge card. Defeating it gives the vanquisher a +1 Prowess Saracen-vanquisher trophy. |
| Druid | — / — | 1–4 remains; 5–6 yields the Golden Bough, which permits entry to the Cave. |
| Wild Ox | — / 1 | Challenge card. Defeating it gives the vanquisher a +1 Prowess Ox-slayer trophy. |
| Mystic Wind | — / — | Transports things held by players, then is discarded. |
| Holy Grail | 1 / 1 | Add the Knight's Prowess to the approach roll: 2–8 transports it; 9+ allows it to be taken. As a carried thing, it adds 1 Strength and 1 Prowess. It is not a companion. |
| Mystic Fog | — / — | Rotates arrow-marked map cards 180° in its Wood half, then is discarded. Rules p. 10 limit this to areas already face up in that half. |
| Mystic Horn | — / — | Transports Knights and their companions, then is discarded. |
| Queen | — / — | Has no approach effect; visiting her counts as another encounter for the “remains” restriction. |
| King | 4 / 4 | Challenge card. A vanquisher becomes King and must occupy the Castle for one full turn to win; he ignores Britomart. |

### OCR-derived lifecycle notes

- The small deck has three spell faces and the remaining faces begin as denizens. Several cards have a second, inverted function: a trophy or a thing. The rules explicitly describe defeated Troll becoming a +1 Prowess trophy; the same flipped-card convention is visible on the slayer cards.
- Prowess trophies visible on the card backs are +1 for Boar, Troll, Giant, Orc, Saracen, and Ox slayers, plus the Child/Damsel rescue marks. They are not denizens after conversion.
- The reusable things list in rules p. 7 includes Armour (+2 Strength), Lance/Ring/Shield/Potion (+1 Strength each), Golden Bough (Cave access), Key (Tower release), and Wand (area rotation). The Holy Grail independently adds +1 to both stats. Blessing is marked +1 Prowess but is not in that list.
- “Transports self” moves the denizen, not the Knight; it may carry loose things under the general rule, except for the Holy Grail. Spell effects and transport destinations remain governed by rules pp. 8 and 10.

## OCR decisions and remaining scope

1. **Witch, p. 13:** image OCR returned an impossible d6 face (`7`) for the middle band. User confirmation resolves it as `3–4`; the card catalog above records that decision.
2. **Guyon, p. 12:** the scan contains an owner-added pencil note, read by the user as “Requirement: bough.” It is excluded from authoritative rules.
3. **Map cards, pp. 15–30:** not transcribed here. Their printed location labels, edge/path masks, orientation arrows, and tile counts require a separate visual catalog; OCR alone cannot reliably infer the paths.

No card art or scan is copied into application assets. Card-face wording is not reproduced verbatim in this review.
