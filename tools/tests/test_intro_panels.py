#!/usr/bin/env python3
"""test_intro_panels.py: the inventory's repair after a quick wardrobe close (WardrobeTabsInventory.reds), without the game.

The shipped script text runs (reds.py) on a stand-in for the inventory: its widgets, a clock, and the game's own animation tracks
(intro_tracks.json). A widget reads as hidden while its opacity is 0 and keeps its own visible flag, as seen in game 2.5.
What it can't show: whether the real game behaves like the stand-in. Exit 0 = all pass."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reds  # noqa: E402

FILE = "mod/r6/scripts/WardrobeTabs/WardrobeTabsInventory.reds"
SCRIPT = (HERE.parent.parent / FILE).read_text()
TRACKS = json.loads((HERE / "intro_tracks.json").read_text())
INTRO, OUTRO = TRACKS["default_wrapper_Intro"], TRACKS["default_wrapper_outro"]
END = {t["path"]: [i["to"] for i in t["tracks"] if i["type"] == "Transparency"][-1]
       for t in INTRO if t["path"] and any(i["type"] == "Transparency" for i in t["tracks"])}
SLIDES = {t["path"] for t in INTRO if t["path"] and any(i["type"] == "Translation" for i in t["tracks"])}
PANELS = [p for p in END if END[p] > 0]


class Vector2:
    def __init__(self, X=0.0, Y=0.0):
        self.X, self.Y = X, Y


class Widget:
    def __init__(self, world, name):
        self.world, self.name, self.kids = world, name, []
        self.opacity, self.at, self.flag, self.writes = 1.0, (0.0, 0.0), True, []

    def GetNumChildren(self): return len(self.kids)
    def GetWidgetByIndex(self, i): return self.kids[i]
    def GetName(self): return self.name
    def GetOpacity(self): return self.opacity
    def GetTranslation(self): return Vector2(*self.at)
    def IsVisible(self): return self.flag and self.opacity > 0

    def SetOpacity(self, v):
        self.writes.append((self.world.now, "opacity", self.opacity, v))
        self.opacity = v

    def SetTranslation(self, v):
        self.writes.append((self.world.now, "at", self.at, (v.X, v.Y)))
        self.at = (v.X, v.Y)

    def SetVisible(self, v):
        self.writes.append((self.world.now, "flag", self.flag, v))
        self.flag = v

    def RemoveChildByName(self, name): self.world.removed.append(name)
    def PlayAnimation(self, definition): return self.world.play_timer(definition)


class Proxy:
    def __init__(self, end): self.end, self.call = end, None
    def Stop(self): self.call = None
    def RegisterToCallback(self, event, target, name): self.call = (target, name)


class Interpolator:
    def SetDuration(self, s): self.seconds = s
    def SetStartTransparency(self, v): assert v == 1.0
    def SetEndTransparency(self, v): assert v == 1.0


class Definition:
    def AddInterpolator(self, i): self.seconds = i.seconds


class Refs:
    """inkWidgetRef and the enums the script names."""
    @staticmethod
    def IsVisible(w): return w.IsVisible()
    @staticmethod
    def SetVisible(w, v): w.SetVisible(v)


class Names:
    def __getattr__(self, n): return n


def cast(x, kind):
    return x if x.kids else None


class Inventory:
    """gameuiInventoryGameController with the inventory's widgets and a clock."""
    early = True                                    # False: without the list's own timer, to see what the general check does alone

    def __init__(self, text=SCRIPT, patch=False, timers_first=False):
        self.timers_first = timers_first            # which comes first in a frame, the game's animations or our timers, is not known
        # blanked: how often the script made shown panels disappear
        self.now, self.timers, self.playing, self.removed, self.logs, self.blanked = 0.0, [], [], [], [], 0
        self.root = self.build()
        self.space = reds.load(text, {
            "Vector2": Vector2, "cast": cast, "inkCompoundWidget": None, "PlayerPuppet": None, "inkAnimTransparency": Interpolator, "inkAnimDef": Definition, "inkWidgetRef": Refs,
            "InventoryModes": Names(), "inkanimEventType": Names(), "IsDefined": lambda x: x is not None, "Equals": lambda a, b: a == b,
            "NotEquals": lambda a, b: a != b, "ArrayPush": lambda a, x: a.append(x), "AbsF": abs, "NameToString": str, "ToString": str,
            "StrSplit": lambda s, d: s.split(d), "StringToInt": int, "ModLog": lambda n, t: self.logs.append((round(self.now, 2), t))})
        self.m_wtListCheck, self.m_wtListWaited = None, False
        self.m_wtCloseCheck, self.m_wtCloseChecks, self.m_wtCloseLooks, self.m_wtIntroPanels = None, 0, 0, []
        self.m_wardrobeReady, self.m_mode, self.m_paperDollWidget, self.left_behind = False, "Default", Widget(self, "paperDoll"), None
        for p in PANELS:
            self.at(p).opacity = END[p]
        self.at("0").opacity = 0.0
        for p in ("1.9.1.3", "1.9.1.4"):        # Equipment-EX hides these two; the patch of bug 1201568 keeps it from doing so
            self.at(p).flag = patch
        self.settled = self.state()

    def __getattr__(self, name):                # the script's own methods
        f = self.__dict__.get("space", {}).get(name)
        if f is None:
            raise AttributeError(name)
        return lambda *a: f(self, *a)

    def build(self):
        root = Widget(self, "Root")
        for p in sorted({p for p in [*END, "4"]}, key=lambda p: list(map(int, p.split(".")))):
            w = root
            for i in map(int, p.split(".")):
                while len(w.kids) <= i:
                    w.kids.append(Widget(self, f"widget{len(w.kids)}"))
                w = w.kids[i]
        return root

    def at(self, path):
        w = self.root
        for i in map(int, path.split(".")):
            w = w.kids[i]
        return w

    def state(self): return {p: (round(self.at(p).opacity, 3), self.at(p).at, self.at(p).flag) for p in END}
    def writes(self): return {p: self.at(p).writes for p in END if self.at(p).writes}

    # what the script calls on the controller
    def GetRootCompoundWidget(self): return self.root
    def GetRootWidget(self): return self.root
    def GetChildWidgetByPath(self, path): return self.left_behind

    def PlayLibraryAnimation(self, name):       # only the script calls this; the test plays Equipment-EX's animations with play()
        self.blanked += self.at("1.1.1").opacity >= .9
        self.play(TRACKS[name])

    def play_timer(self, definition):
        self.timers.append(Proxy(self.now + definition.seconds))
        return self.timers[-1]

    # the clock
    def play(self, tracks, delay=0.0): self.playing.append((self.now + delay, tracks))

    def running(self):
        return any(t0 <= self.now < t0 + max(i["start"] + i["duration"] for t in tr for i in t["tracks"]) for t0, tr in self.playing)

    def frame(self, dt):
        before, self.now = self.now, self.now + dt
        if self.timers_first:
            self.fire()
            self.animate(before)
        else:
            self.animate(before)
            self.fire()

    def animate(self, before):
        for t0, tracks in self.playing:
            for t in tracks:
                for i in t["tracks"] if t["path"] else ():
                    a, b = t0 + i["start"], t0 + i["start"] + i["duration"]
                    if self.now < a or before >= b or i["type"] not in ("Transparency", "Translation"):
                        continue
                    k = 1 if self.now >= b - 1e-9 else (self.now - a) / i["duration"]
                    w = self.at(t["path"])
                    if i["type"] == "Transparency":
                        w.opacity = i["to"] if k == 1 else i["from"] + k * (i["to"] - i["from"])
                    else:
                        w.at = tuple(map(float, i["to"])) if k == 1 else tuple(f + k * (e - f) for f, e in zip(i["from"], i["to"]))

    def fire(self):
        for p in [p for p in self.timers if self.now >= p.end - 1e-9]:
            self.timers.remove(p)
            if p.call:
                target, name = p.call
                getattr(target, name)(p)

    def run(self, seconds, step=1 / 60):
        end = self.now + seconds
        steps = step if isinstance(step, list) else [step]
        n = 0
        while self.now < end:
            self.frame(steps[n % len(steps)])
            n += 1

    def close(self):
        """What our OnBack wrap does after Equipment-EX closed the wardrobe."""
        self.m_wtCloseChecks = 0
        if "WardrobeTabsScheduleListCheck" in self.space and self.early:
            self.m_wtListWaited = False
            self.WardrobeTabsScheduleListCheck(self.space["WardrobeTabsListDelay"]())
        if "WardrobeTabsStartCloseCheck" in self.space:
            self.WardrobeTabsStartCloseCheck()
        else:
            self.WardrobeTabsScheduleCloseCheck()       # 1.1.0


def closed(text=SCRIPT, patch=False, outro_after=None, step=1 / 60, seconds=8.0, prepare=None, only=None):
    """One return from the wardrobe. outro_after: the outro starts that long after the Intro (so it ends last)."""
    inv = Inventory(text, patch)
    if prepare:
        prepare(inv)
    inv.play(INTRO)
    for p in PANELS:                            # the wardrobe was open: every panel is gone
        inv.at(p).opacity = 0.0
    if outro_after is not None:
        inv.play([t for t in OUTRO if only is None or t["path"] in only], outro_after)
    inv.close()
    inv.run(seconds, step)
    return inv


class Table(unittest.TestCase):
    """The script's table and times against the animation file."""

    def setUp(self):
        self.space = Inventory().space
        self.rows = self.space["WardrobeTabsIntroPanels"]()

    def test_table_is_the_intro(self):
        self.assertEqual([(r.path, r.opacity, r.slides) for r in self.rows], [(p, round(END[p], 3), p in SLIDES) for p in PANELS])

    def test_what_is_left_out(self):
        self.assertEqual([p for p in END if p not in PANELS], ["0"])
        others = {t["path"]: t["tracks"] for t in INTRO if t["path"] and t["path"] not in END}
        self.assertEqual(list(others), ["4"])
        same = next(t["tracks"] for t in OUTRO if t["path"] == "4")
        self.assertEqual(others["4"], same)              # ends the same in the Intro and the outro: nothing to repair
        self.assertEqual(sum(t["path"] is None for t in INTRO), 6)

    def test_every_track_ends_at_a_value_the_script_writes(self):
        for t in INTRO:
            for i in t["tracks"] if t["path"] in PANELS else ():
                self.assertIn(i["type"], ("Transparency", "Translation"))
                if i["type"] == "Translation":
                    self.assertEqual(i["to"], [0, 0])

    def test_looks_cannot_fall_into_a_still_moment(self):
        first, again = self.space["WardrobeTabsFirstLookDelay"](), self.space["WardrobeTabsNextLookDelay"]()
        for tracks in (INTRO, OUTRO):
            spans = sorted((i["start"], i["start"] + i["duration"]) for t in tracks if t["path"] in PANELS for i in t["tracks"])
            still, reach = spans[0][0], spans[0][1]
            for a, b in spans:
                still, reach = max(still, a - reach), max(reach, b)
            self.assertLess(still, again * .75)
            self.assertLess(reach, first)


class Repair(unittest.TestCase):
    def full(self, inv):
        self.assertEqual(inv.state(), inv.settled)
        self.assertEqual(inv.blanked, 0)
        for p, w in inv.writes().items():
            self.assertTrue(all(new > old for _, what, old, new in w if what == "opacity"), p)

    def test_normal_close_writes_nothing(self):
        for patch in (False, True):
            inv = closed(patch=patch)
            self.full(inv)
            self.assertEqual((inv.writes(), inv.logs, inv.timers), ({}, [], []))

    def test_only_the_list_stuck(self):
        for patch in (False, True):
            inv = closed(patch=patch, outro_after=.5, only=["1.9"])
            self.full(inv)
            self.assertEqual(list(inv.writes()), ["1.9"])
            self.assertEqual(len(inv.logs), 1)

    def test_one_other_panel_stuck(self):
        for p in PANELS:
            inv = closed(patch=True, outro_after=.5, only=[p])
            self.full(inv)
            self.assertEqual(list(inv.writes()), [p])

    def test_all_stuck(self):
        for patch in (False, True):
            inv = closed(patch=patch, outro_after=.5)
            self.full(inv)
            self.assertEqual(sorted(inv.writes()), sorted(PANELS))

    def test_never_writes_while_an_animation_runs_and_always_ends_complete(self):
        for step in (1 / 144, 1 / 60, 1 / 25, [1 / 60] * 20 + [.45], [.9, 1 / 60, 1 / 60]):
            for late in range(0, 61):
                inv = Inventory(patch=True)
                inv.early = False                  # an outro after the close can't happen; here it stands for anything unforeseen
                inv.play(INTRO)
                inv.play(OUTRO, late * .05)
                inv.close()
                while inv.now < 9:
                    count, was = len(sum(inv.writes().values(), [])), inv.now
                    inv.frame(step if isinstance(step, float) else step[int(inv.now * 7) % len(step)])
                    if len(sum(inv.writes().values(), [])) > count:
                        self.assertFalse(inv.running(), f"wrote at {was:.2f} s with the outro {late * .05:.2f} s late, step {step}")
                if late * .05 <= 1.0:              # later can't happen: the outro starts before the close, it only ends late
                    self.assertEqual(inv.state(), inv.settled, f"outro {late * .05:.2f} s late, step {step}")

    def test_an_intro_that_starts_late_is_left_alone(self):
        for late in range(0, 40):
            for early in (False, True):
                inv = Inventory(patch=True)
                inv.early = early
                inv.close()
                for w in map(inv.at, PANELS):
                    w.opacity = 0.0
                inv.play(INTRO, late * .02)
                inv.run(6)
                self.assertEqual(inv.state(), inv.settled, f"Intro {late * .02:.2f} s late")
                self.assertLessEqual(set(inv.writes()), {"1.9"} if early else set())      # the list may come before its buttons then

    def test_a_panel_a_mod_hid_stays_hidden(self):
        inv = closed(outro_after=.5, prepare=lambda i: (setattr(i.at("1.9.1.1"), "flag", False), setattr(i, "settled", i.state())))
        self.full(inv)
        self.assertEqual([p for p in PANELS if not inv.at(p).IsVisible()], ["1.9.1.1", "1.9.1.3", "1.9.1.4"])

    def test_a_panel_that_never_rests_does_not_stop_the_others(self):
        inv = Inventory()
        inv.play(INTRO)
        inv.play(OUTRO, .5)
        inv.close()
        while inv.now < 9:
            inv.frame(1 / 60)
            if inv.now > 1:
                inv.at("1.7.1").opacity = .5 + (inv.now * 3 % 1) / 3
        self.assertNotIn("1.7.1", inv.writes())
        self.assertEqual({p: s for p, s in inv.state().items() if p != "1.7.1"}, {p: s for p, s in inv.settled.items() if p != "1.7.1"})

    def test_not_with_the_wardrobe_open_or_in_another_mode(self):
        for change in ({"m_wardrobeReady": True}, {"m_mode": "Item"}):
            inv = closed(outro_after=.5, prepare=lambda i: i.__dict__.update(change))
            self.assertEqual((inv.writes(), inv.timers), ({}, []))

    def test_left_behind_wardrobe_and_hidden_v(self):
        def prepare(i):
            i.left_behind = object()
            i.m_paperDollWidget.flag = False
        inv = closed(prepare=prepare, seconds=1.2)
        self.assertEqual((inv.removed, inv.m_paperDollWidget.flag), (["wardrobe"], True))

    def test_closing_twice_in_a_row(self):
        inv = Inventory(patch=True)
        for _ in range(2):
            inv.play(INTRO)
            inv.play(OUTRO, .5)
            inv.close()
            inv.run(.4)
        inv.run(8)
        self.assertEqual((inv.state(), inv.timers), (inv.settled, []))


STEPS = {"144": [1 / 144], "60": [1 / 60], "25": [1 / 25], "jumps as in #978": [.017, .07, .013], "one long stall": [1 / 60] * 20 + [.45], "all long": [.3]}


def really(delay, step, timers_first=False, early=True, seconds=6.0, watch=lambda inv: None):
    """Open, close `delay` s later: the outro starts at the opening and the Intro at the close, both as Equipment-EX plays them."""
    inv = Inventory(patch=True, timers_first=timers_first)
    inv.early, n = early, 0
    inv.play(OUTRO)
    while inv.now < delay - 1e-9:
        inv.frame(min(step[n % len(step)], delay - inv.now))
        n += 1
    inv.play(INTRO)
    inv.close()
    inv.closed_at = inv.now
    while inv.now < inv.closed_at + seconds:
        inv.frame(step[n % len(step)])
        n += 1
        watch(inv)
    return inv


class List(unittest.TestCase):
    """The RELATED list is back while its buttons still fade in, and only the list is written."""

    def each(self):
        for name, step in STEPS.items():
            for d in range(0, 61):
                for first in (False, True):
                    yield d * .01, step, first, f"closed {d * .01:.2f} s after the opening, steps {name}, {'timers' if first else 'animations'} first"

    def test_only_the_list_loses_and_the_outro_is_over_in_time(self):
        end = lambda tracks: {t["path"]: max(i["start"] + i["duration"] for i in t["tracks"] if i["type"] == "Transparency")
                              for t in tracks if t["path"] and any(i["type"] == "Transparency" for i in t["tracks"])}
        intro, outro = end(INTRO), end(OUTRO)
        self.assertEqual([p for p in outro if outro[p] > intro[p]], ["1.9"])
        self.assertLess(max(outro.values()), Inventory().space["WardrobeTabsListDelay"]())

    def test_list_is_full_in_time_and_stays(self):
        lost = 0
        for delay, step, first, what in self.each():
            seen = []
            inv = really(delay, step, first, watch=lambda i: seen.append((i.now - i.closed_at, i.at("1.9").opacity)))
            due = .5 + (.05 if max(step) <= 1 / 60 else 2 * max(step) + 1e-6)      # two frames: the one that ends the wait, and the next
            self.assertEqual({o for t, o in seen if t >= due}, {1}, what)
            self.assertEqual(inv.state(), inv.settled, what)
            self.assertLessEqual(set(inv.writes()), {"1.9"}, what)                 # no other panel is written
            self.assertLessEqual(len(inv.at("1.9").writes), 2, what)               # once: opacity and visible
            self.assertEqual(inv.timers, [], what)
            lost += bool(inv.writes())
        self.assertGreater(lost, 300)                                              # the fault really occurs in these

    def test_without_the_early_timer_it_comes_late(self):
        back = []
        inv = really(.1, [1 / 60], early=False, watch=lambda i: back.append(i.now - i.closed_at) if i.at("1.9").opacity == 0 else None)
        self.assertGreater(max(back), 1.0)
        self.assertEqual(inv.state(), inv.settled)                                 # the general check still brings it back

    def test_close_reopen_close(self):
        for name, step in STEPS.items():
            for first in (False, True):
                for wait in range(0, 60, 4):
                    for again in (.05, .2, .45, .6):
                        inv = Inventory(patch=True, timers_first=first)
                        n, what = 0, f"reopened {wait * .02:.2f} s after the close, closed {again} s later, steps {name}, {first}"
                        for opening, until in ((True, .1), (False, wait * .02), (True, again), (False, 6.0)):
                            inv.play(OUTRO if opening else INTRO)
                            inv.m_wardrobeReady = opening
                            if not opening:
                                inv.close()
                            count, end = len(sum(inv.writes().values(), [])), inv.now + until
                            while inv.now < end - 1e-9:
                                inv.frame(min(step[n % len(step)], end - inv.now))
                                n += 1
                            if opening:
                                self.assertEqual(len(sum(inv.writes().values(), [])), count, "written while open: " + what)
                        self.assertEqual((inv.state(), inv.timers), (inv.settled, []), what)
                        closed = inv.now - 6.0
                        early = [w[0] for w in inv.at("1.9").writes if closed + 1e-6 < w[0] < closed + .5 - 1e-6]
                        self.assertEqual(early, [], "a timer of the first close wrote: " + what)

    def test_leaving_the_menu_or_the_mode_before_it_fires(self):
        m = re.search(r"cb func OnUninitialize\(\).*?\n}\n", SCRIPT, re.S)[0]
        for field in ("m_wtCloseCheck", "m_wtListCheck"):                          # the wrap is not translated: read, not run
            self.assertIn(f"this.{field}.Stop();", m)
        for change in ({"m_mode": "Item"}, {"m_wardrobeReady": True}):
            for at in (.1, .505):
                inv = Inventory(patch=True)
                inv.play(OUTRO)
                inv.play(INTRO)
                inv.close()
                inv.run(at, 1 / 200)
                inv.__dict__.update(change)
                inv.run(3)
                self.assertEqual((inv.writes(), inv.timers), ({}, []))


class Old(unittest.TestCase):
    """The same stand-in with 1.1.0's script must show the bug, or the tests above prove nothing."""

    def test_1_1_0_flickers(self):
        r = subprocess.run(["git", "-C", str(HERE), "show", "b488d8e:" + FILE], capture_output=True, text=True)
        if r.returncode:
            self.skipTest("1.1.0 is not in this copy's history")
        self.assertEqual(closed(r.stdout, patch=True).blanked, 3)                               # the reporter: 3 of 3 in game
        self.assertEqual(closed(r.stdout, patch=False).blanked, 0)
        self.assertEqual(closed(r.stdout, patch=False, outro_after=.45, only=["1.9"]).blanked, 1)    # game turn #975: 1


if __name__ == "__main__":
    unittest.main()
