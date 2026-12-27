#!/usr/bin/env python3
"""intro_tracks.py FILE.inkanim.json   writes intro_tracks.json next to this script: the tracks of the inventory's default_wrapper_Intro
and default_wrapper_outro (times and values only), from WolvenKit's JSON of
base/gameplay/gui/fullscreen/inventory/inventory_screen_animations.inkanim.
intro_tracks.py --compare FILE.inkanim.json   exit 1 if that file's tracks differ from the saved ones (after a game update)."""
import json
import sys
from pathlib import Path

SAVED = Path(__file__).with_name("intro_tracks.json")


def tracks(path):
    data = lambda x: x.get("Data", x)
    value = lambda v: [round(v["X"], 4), round(v["Y"], 4)] if isinstance(v, dict) else round(v, 4)
    out = {}
    for s in json.loads(Path(path).read_text())["Data"]["RootChunk"]["sequences"]:
        s = data(s)
        if s["name"]["$value"] in ("default_wrapper_Intro", "default_wrapper_outro"):
            out[s["name"]["$value"]] = [
                {"path": ".".join(map(str, data(t)["path"])) if "path" in data(t) else None,
                 "tracks": [{"type": i["$type"].replace("inkanim", "").replace("Interpolator", ""), "start": round(i["startDelay"], 4),
                             "duration": round(i["duration"], 4), "from": value(i["startValue"]), "to": value(i["endValue"])}
                            for i in map(data, data(d)["interpolators"])]}
                for t, d in zip(s["targets"], s["definitions"])]
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--compare":
        same = tracks(sys.argv[2]) == json.loads(SAVED.read_text())
        print("same tracks" if same else "DIFFERENT tracks")
        sys.exit(not same)
    SAVED.write_text(json.dumps(tracks(sys.argv[1]), indent=1) + "\n")
