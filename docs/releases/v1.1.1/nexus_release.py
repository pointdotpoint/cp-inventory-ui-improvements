#!/usr/bin/env python3
"""Publish Wardrobe UI Improvements 1.1.1 on Nexus Mods (v3 API), one step per call.

    python3 -I nexus_release.py upload|file|description|changelog|description-back --dry-run
    python3 -I nexus_release.py upload|file|description|changelog|description-back --go D<n>

  upload            sends the zip to Nexus; nothing shows on the page yet
  file              public: the uploaded zip becomes the main file and the page's version, 1.1.0 is archived
  description       public: replaces the page's text with release/NEXUS.bbcode
  changelog         public: adds 1.1.1 to the Changelogs tab
  description-back  the way back: puts 1.1.0's page text back

--dry-run only reads. --go needs the number of the hub's release decision and refuses, before any request to Nexus,
unless `bin/decision show D<n>` says: kind release, mod wardrobe, version 1.1.1 in its title, answered with "go".
Every step checks the zip's sha256 and what is live first, and refuses to repeat itself.
The API key comes from $NEXUS_API and is never printed or written.
"""
import base64, difflib, hashlib, html, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
VERSION, OLD, MOD, FILE = "1.1.1", "1.1.0", "14315126033830", "8253723"   # cyberpunk2077/mods/36262 and its main file
API = "https://api.nexusmods.com/v3"
ZIP = ROOT / "dist" / f"WardrobeUIImprovements-{VERSION}.zip"
SHA = "52146dc9f57b1c3001c6d5e0890fc27567859f86200d6784c01c3515bc68d8fc"   # the zip tested on 2.5, 2.31 and 2.51
STATE = ROOT / "dist" / f"nexus-{VERSION}.json"                             # the upload's id; dist/ is not in git
DECISION = "/home/pdp/nexus_mods_dev/bin/decision"
NOTE = ("1.1.1: the inventory cards no longer flicker after closing the wardrobe with certain other mods installed, and the "
        "RELATED list comes back with the other panels. Install over the old version; settings and outfits stay.")


def approved(ref, step):
    """Exits unless decision `ref` is the user's "go" for this release."""
    if not re.fullmatch(r"D[1-9][0-9]*", ref):
        sys.exit(f"refused: {ref!r} is not a decision number (D<n>)")
    try:
        r = subprocess.run([DECISION, "show", ref, "--json"], capture_output=True, text=True, timeout=30)
        d = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        d = None
    if not isinstance(d, dict):
        sys.exit(f"refused: can't read decision {ref}")
    # A decision is "done" once the release is out; only the way back may still use it then.
    states = ("answered", "done") if step == "description-back" else ("answered",)
    wrong = [what for ok, what in (
        (f"D{d.get('id')}" == ref, f"the tool answered with D{d.get('id')}"),
        (d.get("kind") == "release", f"it is a {d.get('kind')} decision, not release"),
        (d.get("slug") == "wardrobe", f"it is for {d.get('slug')}"),
        (re.search(rf"(?<![\d.]){re.escape(VERSION)}(?![\d.]*\d)", str(d.get("title"))), f"its title doesn't name {VERSION}"),
        (d.get("state") in states, f"its state is {d.get('state')}"),
        ((d.get("answer") or {}).get("choice") == "go", f"the answer is {(d.get('answer') or {}).get('choice')}"),
    ) if not ok]
    if wrong:
        sys.exit(f"refused: {ref} doesn't approve this release: " + "; ".join(wrong))


def call(method, url, body=None, raw=None, headers=None):
    h = dict(headers or {})
    if url.startswith(API):
        h.update({"apikey": os.environ.get("NEXUS_API") or sys.exit("NEXUS_API is not set"), "Accept": "application/json"})
        if body is not None:
            raw, h["Content-Type"] = json.dumps(body).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=raw, method=method, headers=h), timeout=300) as r:
            text = r.read().decode("utf-8", "replace")
            return json.loads(text)["data"] if text.strip().startswith("{") else text
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:1500]}")


def plain(t):
    return html.unescape(t.replace("\r", "").replace("\n<br />", "\n").replace("<br />", "\n")).strip()


def old_text():
    return subprocess.run(["git", "-C", str(ROOT), "show", f"v{OLD}:release/NEXUS.bbcode"], check=True,
                          capture_output=True, text=True).stdout


def new_text():
    return (ROOT / "release" / "NEXUS.bbcode").read_text()


def upload(s, dry):
    if s.get("upload"):
        sys.exit(f"already uploaded: {s['upload']}")
    data = ZIP.read_bytes()
    md5 = hashlib.md5(data)
    if dry:
        return print(f"would upload {ZIP.name}, {len(data)} bytes")
    d = call("POST", f"{API}/uploads", {"size_bytes": len(data), "filename": ZIP.name, "md5": md5.hexdigest()})
    call("PUT", d["presigned_url"], raw=data, headers={
        "Content-Disposition": f'attachment; filename="{ZIP.name}"',
        "Content-MD5": base64.b64encode(md5.digest()).decode(), "Content-Type": "application/octet-stream"})
    call("POST", f"{API}/uploads/{d['id']}/finalise")
    for _ in range(60):
        if call("GET", f"{API}/uploads/{d['id']}").get("state") == "available":
            s["upload"] = d["id"]
            return print(f"uploaded and available: {d['id']}")
        time.sleep(5)
    sys.exit(f"upload {d['id']} is not available after 5 minutes")


def file(s, dry):
    live = call("GET", f"{API}/mod-files/{FILE}/versions")["versions"]
    if any(v["version"] == VERSION for v in live):
        sys.exit(f"{VERSION} is already on the page")
    main = [v["version"] for v in live if v["category"] == "main"]
    if main != [OLD]:
        sys.exit(f"the main file on the page is {main}, not {OLD}: look first")
    body = {"upload_id": s.get("upload"), "name": f"WardrobeUIImprovements {VERSION}", "version": VERSION,
            "description": NOTE, "file_category": "main", "primary_mod_manager_download": True,
            "allow_mod_manager_download": True, "update_mod_version": True, "archive_existing_file": True}
    if dry:
        return print(json.dumps(body, indent=1))
    if not s.get("upload"):
        sys.exit("run upload first")
    print(json.dumps(call("POST", f"{API}/mod-files/{FILE}/versions", body), indent=1))


def replace_text(expected, name, new, dry):
    live = plain(call("GET", f"{API}/mods/{MOD}")["description"])
    if live == plain(new):
        sys.exit("the page already has this text")
    if live != plain(expected):
        sys.exit(f"the live page text is not {name}'s any more: merge by hand first")
    if dry:
        print(f"the live page has {name}'s text; would replace it ({len(new)} characters). The change:")
        return print("\n".join(l for l in difflib.unified_diff(plain(expected).split("\n"), plain(new).split("\n"), lineterm="", n=0)
                               if l[:1] in "+-" and l[:3] not in ("+++", "---")))
    call("PATCH", f"{API}/mods/{MOD}", {"description": new})
    same = plain(call("GET", f"{API}/mods/{MOD}")["description"]) == plain(new)
    print("description replaced, read back equal" if same else "description sent, but it reads back DIFFERENT: look at the page")


def description(s, dry):
    replace_text(old_text(), OLD, new_text(), dry)


def description_back(s, dry):
    replace_text(new_text(), VERSION, old_text(), dry)


def changelog(s, dry):
    if any(c["version"] == VERSION for c in call("GET", f"{API}/mods/{MOD}/changelogs")):
        sys.exit(f"the changelog already has {VERSION}")
    text = (HERE / "changelog.txt").read_text().strip()
    if dry:
        return print(text)
    call("POST", f"{API}/mods/{MOD}/changelogs", {"version": VERSION, "changelog": text})
    print("changelog posted")


STEPS = {"upload": upload, "file": file, "description": description, "changelog": changelog,
         "description-back": description_back}


def main(argv):
    dry = argv[1:] == ["--dry-run"]
    if argv[:1] == [] or argv[0] not in STEPS or not (dry or argv[1:2] == ["--go"] and len(argv) <= 3):
        sys.exit(__doc__)
    if not dry:
        if len(argv) != 3:
            sys.exit("refused: --go needs the number of the approved release decision, D<n>")
        approved(argv[2], argv[0])
    if hashlib.sha256(ZIP.read_bytes()).hexdigest() != SHA:
        sys.exit("the zip is not the tested one")
    if len(NOTE) > 255:
        sys.exit("the file description is over 255 characters")
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    STEPS[argv[0]](state, dry)
    if not dry:
        STATE.write_text(json.dumps(state))


if __name__ == "__main__":
    main(sys.argv[1:])
