"""Stance descriptions and permanent stance ordering.

Kept free of terminal imports so the combat rules, the UI catalogue and
headless tests can all share one source of truth. ``combat`` re-exports
these names, so existing imports keep working unchanged.
"""

STANCES = {
    "Chudan": {
        "label": "CHUDAN — Balanced",
        "summary": "A reliable, beginner-friendly guard. Forgiving and steady.",
        "passive": "The first clean parry while wounded restores 1 HP.",
    },
    "Jodan": {
        "label": "JODAN — Aggressive",
        "summary": "A high guard that commits everything to the cut.",
        "passive": "Iaido deals +3 damage. Failed parries deal +2 damage to you.",
    },
    "Gedan": {
        "label": "GEDAN — Defensive",
        "summary": "A low, patient guard built to survive one bad exchange.",
        "passive": "Your first failed parry deals 3 less damage. No attack bonus.",
    },
    "Hasso": {
        "label": "HASSO — Counterattack",
        "summary": "A technical stance that turns defence into a killing line.",
        "passive": "Parry counters deal +2. Iaido from an opening deals +2 extra.",
    },
    "Gogan": {
        "label": "GŌGAN — Iron Mountain",
        "summary": "A rooted guard that takes the weight of a committed cut and gives it back.",
        "passive": (
            "Heavy Charge damage is reduced by 2. Parry counters deal 2 less. "
            "Iaido from an opening deals +2."
        ),
        "secret": True,
    },
    "Kagero": {
        "label": "KAGERŌ — Shadow Flicker",
        "summary": "A broken rhythm that slips the line of attack and hides the draw-cut.",
        "passive": (
            "Two safe Feint openings, until he reads the pattern. Enemy feint "
            "follow-ups lose their bonus. Iaido from an opening deals 2 less."
        ),
        "secret": True,
    },
    "Mizukage": {
        "label": "MIZUKAGE — Flowing Shadow",
        "summary": "A fluid defensive stance focused on evasion, counterattacks and exploiting enemy openings.",
        "passive": (
            "Parry counters deal +2. First clean parry while wounded restores 1 HP. "
            "Dash Slash deals 1 less."
        ),
        "secret": True,
    },
    "Kagebushi": {
        "label": "KAGEBUSHI — Phantom Deceiver",
        "summary": "A tactical stance focused on Feints, misdirection and punishing enemies that commit to attacks.",
        "passive": (
            "Two safe Feint openings. Attacks from a Feint opening deal +2. "
            "Failed parries deal +2 damage to you."
        ),
        "secret": True,
    },
}

STANCE_ORDER = ["Chudan", "Jodan", "Gedan", "Hasso"]
SECRET_STANCE_ORDER = ["Gogan", "Kagero", "Mizukage", "Kagebushi"]
