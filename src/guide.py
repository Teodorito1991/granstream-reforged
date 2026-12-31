"""In-launcher Companion Guide & Missables Tracker for The Granstream Saga (SLUS-00597)."""

SECTIONS = [
    ('First crystal and guardian', [
        ('first_crystal', 'At the green crystal, press Cross to heal and choose Yes to save. Wait for Saved.'),
        ('first_card', 'Choose Data Load at the title. Check the floor and level before choosing a slot.'),
        ('first_hall', 'From the crystal, head south, then east through the opening. Go north past the floor circle.'),
        ('first_guard', 'At the guardian, close the distance before tapping Cross to strike. Circle guards.'),
        ('first_menu', 'Use Triangle in battle to open the item and status menu. The healing spell cost 40 MP in our test.'),
    ]),
    ('Before moving on', [
        ('m_crystals', 'Keep an earlier crystal save in a second slot before changing areas.'),
        ('practice', 'Try an old fight from Saves → Backup history → Practice. Nothing carries back to the main card.'),
        ('assist', 'Story gives extra reaction time. Hold F7 on Beetle or the slow key on Mednafen.'),
    ]),
    ('Journey checklist', [
        ('c_spirit', 'Spirit continent   /   Record your last safe crystal.'),
        ('c_water', 'Water continent   /   Keep a separate arrival save.'),
        ('c_volcano', 'Fire continent   /   Record your equipment before moving on.'),
        ('c_wind', 'Wind continent   /   Export a card before the next major transition.'),
        ('c_granstream', 'Final approach   /   Confirm an earlier save still loads.'),
        ('m_shields', 'Try blocking with a shield and compare incoming damage.'),
        ('m_dagger', 'Try a short weapon and compare recovery after a strike.'),
        ('m_axe', 'Try a heavy weapon and compare the time needed to guard.'),
        ('m_magic', 'Check spell cost against your battle MP before casting.'),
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
