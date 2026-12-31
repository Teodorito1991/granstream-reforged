"""In-launcher Companion Guide & Missables Tracker for The Granstream Saga (SLUS-00597)."""

SECTIONS = [
    ('Core Milestones & Continents', [
        ('c_spirit', 'Shilf / Spirit Continent — Obtain the Scepter and awaken the first Spirit Orb'),
        ('c_water', 'Aquas / Water Continent — Clear the sunken ruins and restore the Water Orb'),
        ('c_volcano', 'Volcos / Fire Continent — Defeat the Imperial ambush and secure the Fire Orb'),
        ('c_wind', 'Zephyr / Wind Continent — Navigate the sky fortress and claim the Wind Orb'),
        ('c_granstream', 'Granstream Core — Final ascent & point-of-no-return save check'),
    ]),
    ('Missable Gear & Combat Tips', [
        ('m_shields', 'Upgrade shields early — blocking drains shield durability; keep a spare before bosses'),
        ('m_dagger', 'Daggers & Short Swords — fast recovery frames make dodging Imperial knights safer'),
        ('m_axe', 'Heavy Axes / Greatswords — punish boss recovery windows after a clean guard'),
        ('m_magic', 'Equip elemental orbs to match boss weaknesses (Fire ↔ Ice / Water, Wind ↔ Earth)'),
        ('m_crystals', 'Green Crystals — always save before continent transitions (some towns lock out later)'),
    ]),
    ('Reforged QoL & Hotkeys', [
        ('q_controls', 'Modern Action layout: WASD move, J Attack, K Guard, Space R1, R Rewind (Beetle)'),
        ('q_textures', 'HD Texture Studio: dump textures once in Beetle PSX HW, then tune 0-100% slider'),
        ('q_slots', 'Per-Slot Card Manager: copy individual save blocks between Mednafen & Beetle'),
    ]),
]

ALL_IDS = {item_id for _, items in SECTIONS for item_id, _ in items}


def progress_count(done_list):
    done = set(done_list) & ALL_IDS
    return len(done), len(ALL_IDS)
