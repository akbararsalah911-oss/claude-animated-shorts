"""In this town, you must never run.  The pictures for stories/never_run.json.
Street only. Road runs along X; the clock tower is at the +X end. Characters face -Y before yaw
(yaw 90 faces +X, yaw -90 faces -X). The hero runs along the lane at y = 1.5."""
import math
import rt_engine as E
from rt_engine import pop, ease, ease_out, ramp, wig, lerp, clamp

TAU = 2 * math.pi
LANE = 1.5   # the hero's lane


class Dog:
    """A blocky dog built facing -Y, like the avatars. .at() and .gait() once per frame."""
    def __init__(self, name="dog"):
        c = E.coll(name); self.c = c
        fur = E.M("dog_fur", (150, 92, 50), rough=0.8, tex="fabric", ts=0.5); dk = E.M("dog_dark", (70, 44, 30), rough=0.8, tex="fabric", ts=0.5)
        ink = E.M("ink", (26, 22, 32), rough=0.4); pink = E.M("dog_tongue", (226, 96, 110), rough=0.5); white = E.M("dog_white", (250, 250, 252), rough=0.3)
        red = E.M("dog_collar", (210, 40, 46), rough=0.5)
        self.root = E.empty(name + "_root", c)
        self.body = E.empty(name + "_body", c, self.root, (0, 0, 1.55))
        E.part(name + "_torso", fur, c, (1.3, 2.8, 1.15), parent=self.body, bevel=0.12)
        self.tail = E.empty(name + "_tailp", c, self.body, (0, 1.35, 0.35))
        E.part(name + "_tail", dk, c, (0.3, 0.3, 1.1), parent=self.tail, inner=(0, 0.15, 0.45), rot=(-30, 0, 0), bevel=0.08)
        self.head = E.empty(name + "_neck", c, self.body, (0, -1.3, 0.55))
        E.part(name + "_head", fur, c, (1.25, 1.2, 1.15), parent=self.head, inner=(0, -0.35, 0.35), bevel=0.14)
        E.part(name + "_snout", dk, c, (0.7, 0.7, 0.55), parent=self.head, inner=(0, -1.15, 0.12), bevel=0.1)
        E.part(name + "_nose", ink, c, (0.34, 0.2, 0.22), parent=self.head, inner=(0, -1.52, 0.32), bevel=0.05)
        E.part(name + "_tongue", pink, c, (0.3, 0.12, 0.5), parent=self.head, inner=(0.12, -1.42, -0.32), bevel=0.05)
        E.part(name + "_collar", red, c, (1.36, 0.3, 1.2), parent=self.head, inner=(0, 0.2, 0.15), bevel=0.05)
        for sx in (-1, 1):
            E.part(f"{name}_eyew{sx}", white, c, (0.32, 0.06, 0.34), parent=self.head, inner=(sx * 0.3, -0.96, 0.55), bevel=0.04)
            E.part(f"{name}_eye{sx}", ink, c, (0.2, 0.06, 0.24), parent=self.head, inner=(sx * 0.3, -0.99, 0.52), bevel=0.03)
            E.part(f"{name}_ear{sx}", dk, c, (0.3, 0.42, 0.75), parent=self.head, inner=(sx * 0.62, -0.2, 0.62), rot=(0, sx * 22, 0), bevel=0.06)
        self.legs = []
        for i, (sx, sy) in enumerate(((1, -1), (-1, -1), (1, 1), (-1, 1))):
            l = E.empty(f"{name}_leg{i}", c, self.body, (sx * 0.42, sy * 1.0, -0.35))
            E.part(f"{name}_lg{i}", fur, c, (0.38, 0.38, 1.05), parent=l, inner=(0, 0, -0.5), bevel=0.06)
            E.part(f"{name}_paw{i}", dk, c, (0.44, 0.52, 0.2), parent=l, inner=(0, -0.06, -1.08), bevel=0.05)
            self.legs.append(l)

    def at(self, x, y, yaw=0.0):
        self.root.location = (x, y, 0); self.root.rotation_euler = (0, 0, E.D(yaw))

    def gait(self, t, hz=3.4, amp=28):
        """The stiff, serious speed-walk: legs scissor, hips waddle, head stays proud."""
        s = math.sin(t * hz * TAU)
        for i, l in enumerate(self.legs):
            sg = 1 if i in (0, 3) else -1
            l.rotation_euler = (E.D(sg * amp * s), 0, 0)
        self.body.rotation_euler = (0, E.D(6 * s), E.D(4 * s)); self.body.location.z = 1.55 + abs(math.cos(t * hz * TAU)) * 0.08
        self.head.rotation_euler = (E.D(-8 + 4 * s), 0, 0)
        self.tail.rotation_euler = (0, 0, E.D(35 * math.sin(t * 9 * TAU)))


def speedwalk(ch, t, hz=3.2, head=(0, 0, 0), arm=62):
    """Elbows-out power walk: big stiff arm pumps, short quick steps, the hip wiggle."""
    s = math.sin(t * hz * TAU)
    ch.pose(head=(head[0], head[1], head[2] - 5 * s), lean=(6, 0, 7 * s), aL=(-arm * s, 14), aR=(arm * s, 14), lL=24 * s, lR=-24 * s,
            bob=abs(math.cos(t * hz * TAU)) * 0.07)


def sprint(ch, t, hz=2.6, head=(0, 0, 0)):
    ch.run(t * hz * TAU, head=head)


def shake(t, k):
    return (wig(t, 13, k), wig(t, 17, k * 0.7, 1.3), wig(t, 11, k * 0.5, 2.1))


def build():
    class C: pass
    C.street = E.Street()
    # the NO RUNNING sign on its own pole, on the near sidewalk
    pc = E.coll("props"); st = E.Static(pc)
    pole = E.M("signpole", (120, 124, 132), rough=0.35, tex="noise", ts=3.0, amt=0.2)
    st.cyl(pole, 0.18, 9.0, (2.0, -10.4, 4.5)); st.done("props")
    C.sign = E.picture("norun_sign", "norun", pc, 3.0, 4.0, (2.0, -10.62, 7.4), thick=0.16, back=(90, 94, 102))
    # the cast: dark clothes, strong hair
    C.hero = E.Char("hero", (34, 40, 66), (24, 24, 30)).jacket((210, 60, 56)).hair("spiky", (44, 30, 24), seed=3)
    C.kid = E.Char("kid", (130, 34, 40), (34, 36, 50), scale=0.86).hair("short", (24, 22, 26), seed=5)
    C.kid.extra("pack", (40, 90, 160), (1.5, 0.8, 1.6), (0, C.kid.TD / 2 + 0.38, C.kid.TH * 0.55), bevel=0.15, tex="fabric")
    for sx in (-1, 1): C.kid.extra(f"strap{sx}", (30, 60, 110), (0.22, 0.08, C.kid.TH * 0.9), (sx * 0.55, -C.kid.TD / 2 - 0.02, C.kid.TH * 0.5), bevel=0.02)
    C.guy = E.Char("guy", (36, 70, 64), (40, 36, 34)).hair("short", (196, 150, 60), seed=8)
    C.cop = E.Char("cop", (30, 44, 92), (22, 24, 38)).hair("copcap", (24, 30, 60), (250, 210, 60))
    C.cop.extra("badge", (250, 205, 80), (0.36, 0.08, 0.42), (-0.5, -C.cop.TD / 2 - 0.03, C.cop.TH * 0.72), bevel=0.04)
    C.cop.extra("belt", (20, 20, 22), (C.cop.TW + 0.04, C.cop.TD + 0.04, 0.3), (0, 0, 0.18), bevel=0.02)
    C.rob = E.Char("rob", (26, 26, 30), (30, 30, 34)).stripes((226, 226, 230), 3).hair("short", (20, 20, 22), seed=2)
    grip = C.rob.hand_pos("R")
    C.bag = E.part("rob_bag", E.M("bag", (190, 160, 110), rough=0.9, tex="fabric"), C.rob.c, ball=0.85, parent=grip, loc=(0, 0, -0.75))
    C.bag.scale = (1, 0.9, 1.1)
    E.text3d("rob_dollar", "$", E.M("bagink", (40, 120, 60), rough=0.5), C.rob.c, size=1.0, depth=0.1, loc=(0, -0.8, 0), parent=C.bag)
    C.lady = E.Char("lady", (92, 30, 56), (30, 30, 40)).hair("long", (150, 38, 36), seed=4)
    C.ex1 = E.Char("ex1", (70, 48, 120), (34, 30, 40)).hair("bun", (60, 40, 30), seed=6)
    C.ex2 = E.Char("ex2", (70, 74, 80), (26, 26, 30)).jacket((240, 170, 50)).hair("spiky", (220, 110, 30), seed=9)
    C.dog = Dog()
    C.crowd = [C.kid, C.cop, C.lady, C.ex1, C.ex2, C.guy, C.rob]
    C.always = ("street", "props")
    return C


def reset(C):
    C.street.day(); C.street.clock_time(8.95)


def show(C, *chars):
    E.use(*C.always, *[c.name if hasattr(c, "name") else c for c in chars])


# ------------------------------------------------------------------ shots
def hook_cam(u):
    """Low under the sign, pushing in. Also used at the very end so the loop joins up."""
    E.cam((lerp(4.4, 3.8, u), lerp(-15.2, -14.0, u), lerp(2.4, 2.8, u)), (1.8, -8.6, lerp(5.0, 5.4, u)), 62, roll=lerp(-4, -2, u))


def hook_people(C, t):
    C.kid.at(-1.5 + 5.0 * t, -7.6, 0, yaw=90 - 35); speedwalk(C.kid, t, head=(0, -30, 0)); C.kid.face("stern", t)
    C.ex2.at(7.5 - 5.0 * t, -3.2, 0, yaw=-90 + 30); speedwalk(C.ex2, t + 0.2, head=(0, 25, 0)); C.ex2.face("scared", t)


def hook(C, t, T):
    E.mood("day"); show(C, C.kid, C.ex2)
    hook_people(C, t)
    hook_cam(ease_out(t / T))


def late(C, t, T):
    E.mood("day"); show(C, C.kid); C.street.clock_time(8.97 + 0.03 * ramp(t, 0, T))
    k = pop(t, 0.12)
    C.kid.at(60, -3.0, 0, yaw=-90 + 15)
    C.kid.pose(head=(lerp(25, -8, k), 0, 0), lean=(0, 0, 0), aR=(lerp(20, 95, k), 0, -30), aL=(0, 8))
    C.kid.face("blink" if t < 0.12 else "shock")
    E.cam((53.2, -1.2, 2.4), (60, -3.0, 6.0), 52, roll=3)


def powwalk(C, t, T):
    E.mood("day"); show(C, C.kid)
    x = 44 + 6.4 * t
    C.kid.at(x, -4.0, 0, yaw=90); speedwalk(C.kid, t, hz=3.6, head=(-5, -20, 0), arm=70); C.kid.face("stern")
    E.cam((x + 2.8, -11.6, 3.0), (x + 0.6, -4.0, 2.9), 44)


def dog(C, t, T):
    E.mood("day"); show(C, C.guy, "dog")
    x = -20 - 6.0 * t
    C.guy.at(x, -3.8, 0, yaw=-90); speedwalk(C.guy, t, head=(0, lerp(10, 50, pop(t, 0.15)), 0)); C.guy.face("happy" if t < 0.15 else "scared")
    C.dog.at(x + 5.0, -0.6, yaw=-90); C.dog.gait(t)
    E.cam((x - 9.5, -1.2, 3.6), (x + 1.8, -2.4, 2.9), 50)


def dogwalk(C, t, T):
    E.mood("day"); show(C, "dog")
    x = -15 - 6.0 * t
    C.dog.at(x, -3.0, yaw=-90); C.dog.gait(t, hz=3.8, amp=32)
    E.cam((x - 3.8, -10.6, 1.5), (x - 1.7, -3.0, 2.0), 46)


def cops(C, t, T):
    E.mood("day"); show(C, C.cop)
    x = -48 - 6.0 * t
    C.cop.at(x, -1.0, 0, yaw=-90); speedwalk(C.cop, t, hz=3.4, head=(-6, 0, 0), arm=70); C.cop.face("stern")
    E.cam((x - 5.6, 0.2, 1.7), (x, -1.0, 4.8), 44, roll=-4)


def robber(C, t, T):
    E.mood("day"); show(C, C.rob, C.cop)
    x = -66 - 6.0 * t
    C.rob.at(x, 0.0, 0, yaw=-90); speedwalk(C.rob, t + 0.15, hz=3.4, head=(0, 25, 0)); C.rob.face("smug")
    C.rob.arm["R"].rotation_euler = (E.D(-20), E.D(6), 0)   # the bag arm stays put
    C.cop.at(x + 5.2, 0.0, 0, yaw=-90); speedwalk(C.cop, t, hz=3.4, arm=70); C.cop.face("stern")
    C.cop.arm["L"].rotation_euler = (E.D(-120), E.D(-10), 0)   # pointing: "stop!"
    E.cam((x - 7.0, -6.2, 3.8), (x + 2.4, 0.0, 3.4), 52)


def nobody(C, t, T):
    E.mood("day"); show(C, C.lady, C.ex1, C.ex2)
    k = pop(t, 0.35)
    for ch, x, y, fc, d in ((C.lady, -1.4, 3.4, "scared", 0.0), (C.ex1, 1.7, 7.0, "stern", 0.08), (C.ex2, -1.5, 10.6, "shock", 0.16)):
        kk = pop(t, 0.3 + d)
        ch.at(x, y, 0.0 if y < 6 else 0.25, yaw=x * -4)
        ch.pose(head=(0, 0, lerp(0, 14 * (1 if x <= 0 else -1), kk)), aL=(lerp(0, 35, kk), lerp(4, 40, kk)), aR=(lerp(0, 35, kk), lerp(4, 40, kk)), bob=0.12 * kk)
        ch.face("blink" if t < 0.3 + d else fc)
    E.cam((lerp(1.2, 0.4, t / T), lerp(-4.6, -3.8, t / T), 7.6), (0.0, 7.6, 3.4), 44)


def tried(C, t, T):
    E.mood("day"); show(C, C.hero)
    k = ease(ramp(t, 0.1, 0.7))
    C.hero.at(40, LANE, 0, yaw=-90)
    C.hero.pose(head=(lerp(0, -18, k), 0, 0), lean=(lerp(0, 34, k), 0, 0), aL=(lerp(0, -45, k), 8), aR=(lerp(0, 50, k), 8), lL=lerp(0, 45, k), lR=lerp(0, -32, k), bob=lerp(0, -0.55, k))
    C.hero.face("smug", t)
    E.cam((lerp(34.4, 35.2, t / T), LANE + 1.4, lerp(3.6, 3.0, t / T)), (40, LANE, 4.0), 42)


def one_step(C, t, T):
    E.mood("day"); show(C, C.hero)
    x = 40 - 7.0 * ease_out(t / 0.4) * 0.4 - 7.0 * max(0, t - 0.4)
    C.hero.at(x, LANE, 0, yaw=-90); sprint(C.hero, t + 0.1, head=(-10, 0, 0)); C.hero.face("happy")
    E.cam((33.6, LANE + 6.8, 1.0), (x, LANE, 2.6), 60, roll=6)


def two_step(C, t, T):
    E.mood("day"); show(C, C.hero)
    x = 36.5 - 8.0 * t
    C.hero.at(x, LANE, 0, yaw=-90); sprint(C.hero, t + 0.5, head=(-15, 0, 0)); C.hero.face("happy")
    E.cam((x - 9.5, LANE - 0.8, 7.4), (x, LANE, 3.4), 40, roll=-3)


def clock(C, t, T):
    stop = 0.32
    E.mood("day" if t < stop else "dusk"); show(C)
    ticks = min(t, stop) // 0.11
    C.street.clock_time(8 + (57 + ticks) / 60.0)
    j = shake(t - stop, 0.25 * clamp(1 - (t - stop) / 0.4)) if t > stop else (0, 0, 0)
    z = lerp(0, 1.4, ease(ramp(t, stop, T)))
    E.cam((71.0 + 2 * z + j[0], -3.4, 25.0 + j[1]), (86.0, 0.0, 28.0), 46 - 8 * ease(ramp(t, stop, T)), roll=j[2] * 4)


def heads(C, t, T):
    E.mood("dusk", k=1.3); show(C, C.kid, C.cop, C.lady, C.ex1, C.hero)
    for ch, x, y, yaw, sgn, d in ((C.kid, 25.5, 0.6, 0, 1, 0.12), (C.cop, 21.5, -1.6, 180, -1, 0.24), (C.lady, 17.5, 2.0, 0, 1, 0.36), (C.ex1, 13.5, -0.6, 180, -1, 0.48)):
        k = pop(t, d, 0.12)
        ch.at(x, y, 0, yaw=yaw); ch.pose(head=(0, sgn * 88 * k, 0), aL=(0, 4), aR=(0, 4))
        ch.face("happy" if k < 0.5 else "stern", t)
    C.hero.at(31.5, LANE, 0, yaw=-90); C.hero.pose(aL=(10, 10), aR=(10, 10)); C.hero.face("scared")
    E.cam((33.2, LANE + 1.4, 8.6), (19.5, 0.3, 4.4), 40)


def stampede(C, t, T):
    E.mood("dusk", k=1.3); show(C, C.hero, *C.crowd)
    spots = ((15, -4.0), (12, -1.0), (16, 2.5), (9, 4.5), (8, -3.0), (11, 1.8), (5, 0.0))
    for i, (ch, (x0, y)) in enumerate(zip(C.crowd, spots)):
        ch.at(x0 + 9.0 * t, y, 0, yaw=90); sprint(ch, t + i * 0.13, hz=2.8); ch.face("stern" if i % 2 else "shock")
    C.rob.arm["R"].rotation_euler = (E.D(-20), E.D(6), 0)
    k = pop(t, 0.2)
    C.hero.at(31.5, LANE, 0, yaw=-90); C.hero.pose(lean=(-8 * k, 0, 0), aL=(40 * k, 50 * k), aR=(40 * k, 50 * k)); C.hero.face("shock")
    E.cam((37.0, 5.6, lerp(7.6, 6.8, t / T)), (22.0, -0.4, 3.0), 46)


def atme(C, t, T):
    E.mood("dusk", k=1.3); show(C, C.hero, C.kid, C.cop)
    C.hero.at(31.5, LANE, 0, yaw=-90); C.hero.pose(lean=(-10, 0, 0), head=(-6, 0, 0), aL=(40, 50), aR=(40, 50)); C.hero.face("shock")
    j = shake(t, 0.06)
    E.cam((26.6 + j[0], LANE + 0.8 + j[1], 5.0), (31.5, LANE, 4.5), 38, roll=j[2] * 30)


def rule(C, t, T):
    E.mood("dusk", k=1.3); show(C, C.hero, *C.crowd)
    x = 33 + 9.5 * t
    C.hero.at(x, LANE, 0, yaw=90); sprint(C.hero, t, hz=3.0, head=(0, 0, 0)); C.hero.face("scared")
    for i, ch in enumerate(C.crowd):
        ch.at(x - 7.5 - (i % 3) * 3.0, LANE + (-3.2, 0.2, 3.4)[i % 3] + (i // 3) * 0.6, 0, yaw=90); sprint(ch, t + i * 0.17, hz=2.8); ch.face("stern" if i % 2 else "shock")
    C.rob.arm["R"].rotation_euler = (E.D(-20), E.D(6), 0)
    E.cam((x + 9.5, LANE + 3.0, 3.0), (x - 2.5, LANE, 3.6), 50, roll=-5)


def first(C, t, T):
    cut = 1.15
    if t < cut:
        E.mood("dusk", k=1.3); show(C, C.hero, *C.crowd)
        X = 50.0; k = ease_out(t / cut)
        C.hero.at(X, LANE, 0, yaw=0); C.hero.pose(head=(-22, 0, 0), aL=(10, 30), aR=(10, 30), bob=-0.1); C.hero.face("scared")
        for i, ch in enumerate(C.crowd):
            a = -math.pi / 2 + 0.45 + i * (TAU - 0.9) / len(C.crowd)
            r = lerp(5.6, 3.9, k)
            ch.at(X + math.cos(a) * r, LANE + math.sin(a) * r, 0, yaw=math.degrees(a) - 90 + 180)
            ch.pose(lean=(18 * k, 0, 0), head=(20, 0, 0), aL=(70, 6), aR=(70, 6)); ch.face("stern")
        E.cam((X + 0.5, LANE - 7.0, lerp(8.0, 9.5, k)), (X, LANE + 0.5, 3.4), 52)
    else:
        # back to the sign: the frame lines up with the first frame of the hook, so the short loops
        E.mood("day"); show(C, C.kid, C.ex2)
        hook_people(C, (t - cut) - (T - cut))   # the same walkers, a moment before the hook starts
        hook_cam(-0.25 * (1 - (t - cut) / max(1e-3, T - cut)))


SHOTS = {"hook": hook, "late": late, "powwalk": powwalk, "dog": dog, "dogwalk": dogwalk, "cops": cops, "robber": robber,
         "nobody": nobody, "tried": tried, "oneStep": one_step, "twoStep": two_step, "clock": clock, "heads": heads,
         "stampede": stampede, "atme": atme, "rule": rule, "first": first}
