"""Which stance and attacks belong to which weapon.

The game server picks these, so the cache does not say. The idle stance per weapon comes from the data of RuneLite's
Fashionscape plugin (github.com/equirs/fashionscape-data) and the moves per stance from its Weapon Animation Replacer
plugin (github.com/geheur/weapon-animation-replacer): both were noted down in the game. The newest weapons use
RuneLite's own names for the animations.
"""
import re

IDLE, WALK, RUN = 808, 819, 824
# The first stance whose ids or pattern match a weapon's name is its stance: (item ids, name pattern, idle, walk, run).
STANCES = [
    ((33330, 33332), None, 13826, 13821, 13825),  # Iban's staff (o)
    ((33718,), None, 14248, 14245, 14246),  # Hallowed flail
    ((34681,), None, 15110, 15111, 15112),  # Ascension crossbows
    ((30388, 33041), None, 11935, 11936, 11937),  # Thunder khopesh
    ((), "chainmace", 244, 247, 248),
    ((667, 24537, 24539), "dragon longsword|blade of saeldor|ghrazi rapier|osmumten's fang|cudgel|vesta's.* longsword",
     809, WALK, RUN),
    ((1419,), None, 847, WALK, RUN),
    ((3893, 25710, 25711), None, 1353, WALK, RUN),
    ((27580, 27586), "rat pole|flag|(?<!protest )(?<!demonic pacts )banner", 1421, 1422, 1427),
    ((), "^sled$", 1461, 1468, 8853),
    ((), "abyssal bludgeon", 1652, 3293, 2847),
    ((7668,), "granite maul", 1662, 1663, 1664),
    ((11824, 28988, 29849, 33722), None, 1713, 1703, 1707),  # Zamorakian spear and the like
    ((13195,), None, 1824, 1827, 1825),
    ((4566, 20590, 35084, 35086, 35088, 35090), None, 1832, 1830, RUN),
    ((4565,), None, 1837, 1836, 1836),
    ((4704,), None, 2040, 2041, 2042),
    ((28792,), "verac's flail", 2061, 2060, RUN),
    ((), "dharok's greataxe", 2065, 2064, 11466),
    ((7449, 20756), "tzhaar-ket-om", 2065, 2064, RUN),
    ((), "karil's crossbow", 2074, 2076, 2077),
    ((6082, 12727), None, 2316, 2317, 2322),
    ((7439, 10858, 23282), "2h sword", 2561, 2562, 2563),
    ((20779,), None, 2911, 7327, 2322),  # Hunting knife
    ((20781, 21059, 22316, 22719), None, 2911, WALK, RUN),
    ((20056, 24000), None, 3040, 3039, RUN),
    ((7170,), "chinchompa", 3175, 3177, 3178),
    ((), "abyssal dagger", 3296, WALK, RUN),
    ((), "pugel", 3594, 3600, RUN),
    ((), "boxing gloves", 3677, 3680, RUN),
    ((8871, 19941, 20836, 23108, 23446, 25314, 27422, 27424, 27783), "(adamant|dragon|rune) trophy|^crate of",
     4193, 4194, 7274),
    ((), "nightmare staff", 4504, 1205, 1210),
    ((26486,), None, 9161, 9164, 9204),
    ((), "crossbow", 4591, 4226, 4228),
    ((25500,), None, 4646, 4682, 6277),
    ((10023, 10024, 22816, 22817), None, 5160, 5164, 5168),
    ((10149, 30390), "salamander", 5246, 5245, RUN),
    ((10150,), None, 5254, 5250, 5253),
    ((10487,), None, 5363, 5364, RUN),
    ((), "barrelchest anchor", 5869, 5867, 5868),
    ((21354,), None, 6297, 7629, 7633),
    ((11259,), None, 6604, 6607, 6603),
    ((3695, 30970), None, 6657, 6658, 6660),
    ((5614,), None, 6936, 6936, 6936),
    ((11838, 12808, 12809, 20164, 30367, 33038, 34035), "godsword", 7053, 7052, 7043),
    ((33251,), "ballista", 7220, 7223, 7221),
    ((20249,), None, 7271, 7272, 7273),
    ((25604,), "bulwark", 7508, 7510, 7509),
    ((27010,), "elder maul", 7518, 7520, 7519),
    ((21209,), None, 7538, 7539, 7540),
    ((22398, 24699), None, 8009, 8011, 8016),
    ((), "scythe of vitur", 8057, WALK, RUN),
    ((22840,), None, 8208, WALK, RUN),
    ((24327, 31227), None, 8521, 8492, 8492),
    ((25822,), "vexillum|protest banner", 9018, 9017, 9019),
    ((33299,), None, 9263, 9264, 9269),
    ((26649,), None, 9341, 9342, 9346),
    ((27021, 27871), None, 9460, 9461, 9459),
    ((), "tumeken's shadow", 9494, 1703, 1707),
    ((27414,), None, 9814, 9813, 9815),
    ((27645,), None, 9847, 9849, 9850),
    ((33245,), "venator bow", 9857, 9859, 9860),
    ((27820,), None, 10032, 10033, 10034),
    ((), "felling axe", 10075, 10076, 10077),
    ((), "soulreaper axe", 10169, 10170, RUN),
    ((29912, 29913), None, 11573, 11575, 11577),
    ((), "staff of collection", 11942, 11943, 11944),
    ((32934,), None, 13696, 13697, 13699),
    ((33631,), None, 14251, 14252, 14254),
    ((34027,), None, 14465, 14466, 14468),
    ((34715, 34717), None, 15118, 15119, 15121),
    ((), "tome of zorya|zorya tome", 15135, 15136, 15138),
    ((6526, 7637, 7638, 10010, 12373, 22978, 22516, 26517, 29000),
     "halberd|crozier|hasta|trident|blowpipe|partisan|mjolnir|rod of ivandis|comp bow|eye of ayak|belle's folly"
     "|shadowflame quadrant|(?<!hunter's )(?<!blue moon )spear|(?<!corrupted )(?<!crystal )sceptre|(?<!noose )wand"
     "|(?<!guthix )(?<!saradomin )(?<!zamorak )(?<!nutcracker )staff", 813, 1205, 1210),
]
# Attacks that come with a stance, for the stances that are used by one kind of weapon.
STANCE_MOVES = {
    244: {"Crush": 245, "Block": 4177}, 847: {"Slash": 440, "Crush": 438, "Block": 435},
    1421: {"Attack": 1428, "Block": 1429}, 1652: {"Crush": 3298, "Block": 1666}, 1662: {"Crush": 1665, "Block": 1666},
    1713: {"Stab": 1711, "Slash": 1712, "Crush": 1710, "Block": 1709}, 1832: {"Attack": 1833, "Block": 1834},
    2061: {"Crush": 2062, "Block": 2063}, 2074: {"Shoot": 2075, "Block": 424}, 2316: {"Attack": 2323, "Block": 2324},
    2561: {"Slash": 407, "Crush": 406, "Block": 410}, 2911: {"Attack": 7328, "Block": 378},
    3175: {"Throw": 7618, "Block": 3176}, 3296: {"Stab": 3297, "Slash": 3294, "Block": 3295},
    3594: {"Attack": 3595, "Block": 3596}, 3677: {"Punch": 3678, "Block": 3679}, 4193: {"Attack": 7275, "Block": 7276},
    4504: {"Crush": 4505, "Block": 420}, 4591: {"Shoot": 7552, "Block": 424}, 4646: {"Attack": 6278, "Block": 6279},
    5254: {"Stab": 428, "Slash": 440, "Crush": 429, "Block": 430}, 5363: {"Attack": 5439, "Block": 5441},
    5869: {"Crush": 5865, "Block": 5866}, 6297: {"Attack": 401, "Block": 424},
    6604: {"Stab": 428, "Slash": 440, "Crush": 429, "Block": 430},
    7053: {"Slash": 7045, "Smash": 7054, "Chop": 7055, "Block": 7056}, 7220: {"Shoot": 7555, "Block": 7219},
    7271: {"Attack": 406}, 7508: {"Crush": 7511, "Block": 7517}, 7518: {"Crush": 7516, "Block": 7517},
    7538: {"Attack": 7541, "Block": 1834}, 8009: {"Crush": 8010, "Block": 8017}, 8057: {"Reap": 8056, "Block": 435},
    8208: {"Attack": 8209, "Block": 424}, 9018: {"Stab": 7046, "Slash": 7045, "Crush": 7054, "Block": 7056},
    9161: {"Shoot": 9205, "Block": 424}, 9263: {"Attack": 9270, "Block": 9271}, 9341: {"Attack": 9347, "Block": 9348},
    9460: {"Attack": 7516, "Block": 7517}, 9494: {"Cast": 9493, "Block": 1709}, 9814: {"Attack": 9816, "Block": 9817},
    9847: {"Attack": 9848, "Block": 9853}, 9857: {"Shoot": 9858, "Block": 424}, 10032: {"Attack": 10035},
    10075: {"Attack": 10079, "Block": 10080}, 10169: {"Slash": 10172, "Crush": 10171, "Block": 424},
    13696: {"Attack": 13700}, 13826: {"Crush": 13827, "Cast": 13830},
    14248: {"Attack": 14244, "Attack 2": 14249, "Block": 14247}, 14251: {"Attack": 14253, "Block": 14257},
    14465: {"Slash": 14470, "Smash": 14469, "Block": 14472},
    15110: {"Shoot left": 15113, "Shoot right": 15115, "Block": 424},
    15118: {"Thrust": 15122, "Multi hit": 15123, "Block": 15133}, 15135: {"Cast": 15139, "Block": 15141},
}
UNARMED = {"Punch": 422, "Kick": 423, "Block": 424}
SWORD = {"Stab": 386, "Slash": 390, "Block": 388}
MACE = {"Crush": 401, "Spike": 400, "Block": 403}
CAST = {"Cast a strike": 1162, "Cast a wave": 1167}
STAFF = {"Crush": 419, "Block": 420, **CAST}
BOW = {"Shoot": 426, "Block": 424}
# Attacks by weapon name, for weapons that share a stance. The first pattern that matches counts.
NAME_MOVES = [
    ("dual macuahuitl", {"Crush": 10989, "Block": 424}), ("torag's hammers", {"Crush": 2068, "Block": 424}),
    ("fang of the hound|karambit", {"Attack": 13753, "Block": 378}), ("tecpatl", {"Attack": 13763, "Block": 378}),
    ("dagger|keris(?! partisan)", {"Stab": 376, "Slash": 377, "Block": 378}),
    ("ghrazi rapier", {**SWORD, "Stab": 8145}), ("osmumten's fang", {**SWORD, "Stab": 9471, "Block": 4177}),
    ("inquisitor's mace", {"Crush": 4503, "Block": 403}), ("carrot sword", {"Attack": 8640}),
    ("leaf-bladed battleaxe", {"Slash": 7004, "Crush": 3852, "Block": 397}),
    ("dragon hunter lance", {"Stab": 8288, "Slash": 8289, "Crush": 8290, "Block": 420}),
    ("guthan's warspear", {"Stab": 2080, "Slash": 2081, "Crush": 2082, "Block": 430}),
    ("hasta", {"Stab": 381, "Slash": 440, "Crush": 393, "Block": 420}),
    ("blazing blowpipe", {"Shoot": 10656, "Block": 430}), ("blowpipe", {"Shoot": 5061, "Block": 430}),
    ("dragon knife$", {"Throw": 8194, "Block": 424}), ("dragon knife", {"Throw": 8195, "Block": 424}),
    ("knife|thrownaxe", {"Throw": 7617, "Block": 424}), ("toktz-xil-ul", {"Throw": 7558, "Block": 424}),
    ("tonalztics of ralos", {"Throw": 10923, "Throw uncharged": 10922, "Block": 424}), ("snowball", {"Throw": 5063}),
    ("atlatl", {"Throw": 11057, "Block": 420}), ("warped sceptre", {"Cast": 10501, **STAFF}),
    ("eye of ayak", {"Cast": 12397, "Block": 420}), ("trident|sanguinesti", {"Cast": 1167, "Block": 420}),
    ("zaryte crossbow", {"Shoot": 9168, "Block": 424}), ("wand", {"Crush": 414, "Block": 415, **CAST}),
    ("clan vexillum", STANCE_MOVES[9018]),
]
# Attacks by the game's own item category, for everything else.
CATEGORY_MOVES = {
    21: SWORD, 25: SWORD, 26: MACE, 39: MACE, 67: MACE, 1: STAFF, 64: BOW, 106: BOW, 61: STANCE_MOVES[2561],
    35: {"Slash": 395, "Crush": 401, "Block": 397}, 24: {"Throw": 7554, "Block": 424},
    36: {"Stab": 381, "Slash": 380, "Crush": 382, "Block": 383}, 1588: {"Stab": 381, "Crush": 382, "Block": 383},
    66: {"Stab": 428, "Slash": 440, "Block": 430}, 273: {"Stab": 428, "Slash": 440, "Block": 430},
    65: {"Slash": 393, "Stab": 1067, "Block": 424}, 150: {"Lash": 1658, "Block": 1659},
}
WHIP_WALK, WHIP_RUN = 1660, 1661
SPECIALS = [
    ("dragon dagger", 1062), ("dragon longsword", 1058), ("dragon scimitar", 1872), ("dragon mace", 1060),
    ("dragon battleaxe", 1056), ("dragon warhammer", 1378), ("dragon claws", 7514), ("burning claws", 11140),
    ("dragon sword", 7515), ("dragon 2h sword", 3157), ("(dragon|crystal) halberd", 1203),
    ("(dragon|zamorakian) (spear|hasta)", 1064), ("dragon (axe|felling axe)", 2876), ("dragon thrownaxe", 7521),
    ("dragon knife$", 8291), ("dragon knife", 8292), ("abyssal dagger", 3300), ("abyssal bludgeon", 3299),
    ("abyssal whip|abyssal tentacle", 1658), ("granite maul", 1667), ("magic shortbow", 1074), ("ancient mace", 6147),
    ("barrelchest anchor", 5870), ("(arc|dark)light", 2890), ("emberlight", 11138), ("scorching bow", 11133),
    ("ballista", 7556), ("bulwark", 7512), ("elder maul", 11124), ("saradomin godsword", 7640),
    ("bandos godsword", 7642), ("armadyl godsword", 7644), ("zamorak godsword", 7638), ("ancient godsword", 9171),
    ("dogsword", 11893), ("saradomin sword", 1132), ("saradomin's blessed sword", 1133), ("voidwaker", 11275),
    ("osmumten's fang", 11222), ("soulreaper axe", 10173), ("zaryte crossbow", 9168), ("dual macuahuitl", 10990),
    ("webweaver bow", 9964), ("ursine chainmace", 9963), ("accursed sceptre", 9961), ("atlatl", 11060),
    ("tonalztics", 10914), ("eye of ayak", 12394), ("staff of balance", 3652), ("keris partisan", 9544),
    ("khopesh", 11812), ("crimson kisten", 14255), ("sunspear", 14259), ("fang of the hound", 13754),
    ("infernal tecpatl", 13762), ("lithic sceptre", 13761), ("zorya", 15140),
]
# Animations with a version of their own for body type B.
BODY_B = {
    11573: 11572, 11575: 11574, 11577: 11578, 15118: 15126, 15119: 15127, 15120: 15128, 15121: 15129, 15122: 15130,
    15123: 15131, 15133: 15134, 15135: 15142, 15136: 15143, 15139: 15146, 15140: 15147,
}


def first(table, name, default=None):
    return next((value for pattern, value in table if re.search(pattern, name)), default)


def moves_of(item_id, name, category):
    """Returns [(label, sequence id)] for a weapon, or for bare hands if name is empty."""
    name = name.lower()
    idle, walk, run = next((s[2:] for s in STANCES if item_id in s[0] or s[1] and re.search(s[1], name)),
                           (IDLE, WALK, RUN))
    if category == 150:
        walk, run = WHIP_WALK, WHIP_RUN
    moves = STANCE_MOVES.get(idle) or first(NAME_MOVES, name) or CATEGORY_MOVES.get(category, UNARMED)
    special = first(SPECIALS, name)
    return [("Idle", idle), ("Walk", walk), ("Run", run), *moves.items(), *([("Special", special)] if special else [])]
