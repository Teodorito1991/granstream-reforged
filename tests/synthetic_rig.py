"""A made-up three-part limb for the public tests. Nothing here comes from the game."""
import struct

NAMES = ('torso', 'upper_arm_l', 'forearm_l')
LENGTH = 300                                   # shoulder to elbow, and elbow to tip, in game units
STANCE = ((0, 0, 0), (200, 0, 0), (200 + LENGTH, 0, 0))
COLOUR = (200, 160, 100)


def quad(part):
    """Four points no other part has."""
    z = 11 + part
    return [(-40, -40, z), (40, -40, z + 20), (-40, 40, z + 40), (40, 40, z + 60)]


def fnv(points):
    value = 2166136261 ^ len(points)
    for byte in b''.join(struct.pack('<3h', *p) for p in points):
        value = (value ^ byte) * 16777619 & 0xffffffff
    return value


def vert_id(point):
    x, y, z = (v & 0xffff for v in point)
    return ((z << 32 | y << 16 | x | 1 << 63) * 0x9E3779B97F4A7C15 & 2**64 - 1) >> 32


def profile(names=NAMES, tolerance=15):
    tips = ([-150, 0, 0], [LENGTH, 0, 0], [LENGTH, 0, 0])
    parts = [dict(name=n, bind=[[float(i == j) for j in range(3)] + [float(STANCE[k][i])] for i in range(3)], width=45,
                  tip=tips[k], polys=[[fnv(quad(k)), *COLOUR]], verts=[vert_id(p) for p in quad(k)]) for k, n in enumerate(names)]
    return dict(format='reforged-rig-profile-1', units_per_metre=1000, parts=parts, joints=[
        dict(a=names[0], b=names[1], pa=[200, 0, 0], pb=[0, 0, 0], tolerance=tolerance),
        dict(a=names[1], b=names[2], pa=[LENGTH, 0, 0], pb=[0, 0, 0], tolerance=tolerance)])


# ---- a second figure, as the game has for fights: its own shapes, a shorter forearm and a hand of its own
FIGHT = ('torso', 'upper_arm_l', 'forearm_l', 'hand_l')
FORE, WRIST = 240, 180                          # the forearm, and where the hand joins it
FIGHT_STANCE = (*STANCE, (200 + LENGTH + WRIST, 0, 0))


def fight_quad(part):
    return quad(part + 20)


def fighting(**changes):
    """The profile with the second figure."""
    data = profile(**changes)
    parts = [dict(name=n, follows=n, bind=[[float(i == j) for j in range(3)] + [float(FIGHT_STANCE[k][i])] for i in range(3)],
                  polys=[[fnv(fight_quad(k)), *COLOUR]], verts=[vert_id(p) for p in fight_quad(k)]) for k, n in enumerate(FIGHT)]
    parts[2]['stretch'] = FORE / LENGTH
    # measured on the exploration forearm, before it is made shorter
    parts[3].update(follows='forearm_l', on='forearm_l', split=dict(at=[WRIST * LENGTH / FORE, 0], soft=20))
    joint = lambda a, b, x: dict(a=FIGHT[a], b=FIGHT[b], pa=[x, 0, 0], pb=[0, 0, 0], tolerance=15)
    data['battle'] = dict(parts=parts, joints=[joint(0, 1, 200), joint(1, 2, LENGTH), joint(2, 3, WRIST)])
    return data
