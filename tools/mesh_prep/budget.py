"""Triangle budget definitions and evaluation for Reforged characters and accessories."""

# Whole-character target: 15,000-25,000 triangles, 40,000 hard max.
# Hero accessory sub-budget: 1,500-4,000 triangles (~10-16% of whole character), 6,000 hard max.
BUDGET_PROFILES = {
    'character': dict(target_min=15_000, target_max=25_000, hard_max=40_000),
    'accessory': dict(target_min=1_500, target_max=4_000, hard_max=6_000),
}


def evaluate_budget(triangles, role='character', target_min=None, target_max=None, hard_max=None):
    """Classify triangle count against role budget and whole-character 25k/40k caps."""
    if role not in BUDGET_PROFILES:
        raise ValueError(f'Unknown budget role: {role}')
    base = BUDGET_PROFILES[role]
    t_min = base['target_min'] if target_min is None else int(target_min)
    t_max = base['target_max'] if target_max is None else int(target_max)
    h_max = base['hard_max'] if hard_max is None else int(hard_max)
    if not (0 <= t_min <= t_max <= h_max):
        raise ValueError('Budget thresholds must satisfy 0 <= target_min <= target_max <= hard_max.')

    tris = int(triangles)
    if tris < t_min:
        status = 'under_target'
    elif tris <= t_max:
        status = 'in_target'
    elif tris <= h_max:
        status = 'over_target'
    else:
        status = 'over_max'

    char = BUDGET_PROFILES['character']
    return dict(
        role=role,
        triangles=tris,
        target_min=t_min,
        target_max=t_max,
        hard_max=h_max,
        status=status,
        within_hard_max=tris <= h_max,
        pct_of_character_target=round((tris / char['target_max']) * 100.0, 2),
        pct_of_character_max=round((tris / char['hard_max']) * 100.0, 2),
    )
