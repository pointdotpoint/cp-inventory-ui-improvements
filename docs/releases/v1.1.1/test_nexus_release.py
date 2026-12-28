#!/usr/bin/env python3
"""Tests nexus_release.py's approval check. Nothing here can reach Nexus: every request goes to a stand-in that records
it, there is no API key, and the decision tool is a stand-in too.

    python3 -I test_nexus_release.py
"""
import contextlib, copy, importlib.util, io, json, os, tempfile, unittest, urllib.request
from pathlib import Path

os.environ.pop("NEXUS_API", None)
HERE = Path(__file__).resolve().parent
GOOD = {"id": 900, "slug": "wardrobe", "kind": "release", "title": "Release Wardrobe UI Improvements 1.1.1?",
        "state": "answered", "answer": {"choice": "go", "text": None, "exact": None, "via": "page"}}
WRONG = {
    "not answered": {"state": "pending", "answer": None},
    "asked again after a go": {"state": "pending"},
    "answered with no": {"answer": {"choice": "no"}},
    "no choice": {"answer": {"text": "go"}},
    "cancelled": {"state": "cancelled"},
    "already done": {"state": "done"},
    "another kind": {"kind": "question"},
    "another mod": {"slug": "pmui"},
    "another version": {"title": "Release Wardrobe UI Improvements 1.1.0?"},
    "longer version": {"title": "Release Wardrobe UI Improvements 1.1.10?"},
    "another number": {"id": 901},
}


class Answer(io.BytesIO):
    pass


class Release(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        spec = importlib.util.spec_from_file_location("nexus_release", HERE / "nexus_release.py")
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.requests = []
        real, urllib.request.urlopen = urllib.request.urlopen, self.nexus
        self.addCleanup(setattr, urllib.request, "urlopen", real)
        self.m.STATE = self.dir / "state.json"
        self.m.DECISION = str(self.dir / "decision")
        self.m.time.sleep = lambda s: None
        os.environ["NEXUS_API"] = "stand-in"
        self.addCleanup(os.environ.pop, "NEXUS_API", None)
        self.text = self.m.old_text()

    def nexus(self, request, timeout=None):
        method, path = request.get_method(), request.full_url.removeprefix(self.m.API)
        self.requests.append((method, path))
        if method == "PATCH":
            self.text = json.loads(request.data)["description"]
        data = {
            ("GET", f"/mod-files/{self.m.FILE}/versions"): {"versions": [{"version": "1.1.0", "category": "main"}]},
            ("GET", f"/mods/{self.m.MOD}/changelogs"): [{"version": "1.1.0"}],
            ("GET", f"/mods/{self.m.MOD}"): {"description": self.text},
            ("POST", "/uploads"): {"id": "u1", "presigned_url": "https://stand-in.invalid/put"},
            ("GET", "/uploads/u1"): {"state": "available"},
        }.get((method, path), {})
        return Answer(json.dumps({"data": data}).encode())

    def decision(self, answer, code=0):
        (self.dir / "answer.json").write_text(answer if isinstance(answer, str) else json.dumps(answer))
        (self.dir / "decision").write_text(f'#!/bin/sh\necho "$*" >> "{self.dir}/asked"\ncat "{self.dir}/answer.json"\nexit {code}\n')
        (self.dir / "decision").chmod(0o755)

    def run_step(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                self.m.main(list(argv))
            except SystemExit as e:
                return str(e.code)
        return None

    def refused(self, *argv):
        said = self.run_step(*argv)
        self.assertTrue(said and said.startswith("refused: "), said)
        self.assertEqual(self.requests, [])
        self.assertFalse(self.m.STATE.exists())
        return said

    def test_go_without_a_number(self):
        self.decision(GOOD)
        for step in self.m.STEPS:
            self.refused(step, "--go")

    def test_not_a_number(self):
        self.decision(GOOD)
        for ref in ("", "900", "D", "D0", "DNNN", "d900", "D900 ", "D900\n", "--dry-run", "R900"):
            for step in self.m.STEPS:
                self.refused(step, "--go", ref)
        self.assertFalse((self.dir / "asked").exists())

    def test_wrong_decisions(self):
        for name, change in WRONG.items():
            self.decision(copy.deepcopy(GOOD) | change)
            for step in self.m.STEPS:
                if (name, step) != ("already done", "description-back"):
                    with self.subTest(name, step=step):
                        self.refused(step, "--go", "D900")

    def test_decision_tool_fails(self):
        for answer, code in (("no decision D900", 2), (GOOD, 1), ("", 0), ("not json", 0), ("[]", 0), ("null", 0)):
            self.decision(answer, code)
            for step in self.m.STEPS:
                with self.subTest(answer=answer, code=code, step=step):
                    self.refused(step, "--go", "D900")
        (self.dir / "decision").unlink()
        self.refused("file", "--go", "D900")

    def test_other_arguments_do_nothing(self):
        self.decision(GOOD)
        for argv in ([], ["file"], ["file", "D900"], ["file", "--go", "D900", "x"], ["file", "--dry-run", "--go", "D900"],
                     ["file", "--dry-run", "D900"], ["all", "--go", "D900"]):
            self.assertTrue(self.run_step(*argv))
        self.assertEqual(self.requests, [])

    def test_dry_run_only_reads(self):
        for step in ("upload", "file", "description", "changelog", "description-back"):
            self.run_step(step, "--dry-run")
        self.assertTrue(self.requests)
        self.assertEqual({m for m, _ in self.requests}, {"GET"})
        self.assertFalse(self.m.STATE.exists())

    def test_approved_release_runs(self):
        self.decision(GOOD)
        for step in ("upload", "file", "description", "changelog"):
            self.assertIsNone(self.run_step(step, "--go", "D900"), step)
        self.assertEqual([r for r in self.requests if r[0] != "GET"], [
            ("POST", "/uploads"), ("PUT", "https://stand-in.invalid/put"), ("POST", "/uploads/u1/finalise"),
            ("POST", f"/mod-files/{self.m.FILE}/versions"), ("PATCH", f"/mods/{self.m.MOD}"), ("POST", f"/mods/{self.m.MOD}/changelogs")])
        self.decision(GOOD | {"state": "done"})
        self.assertIsNone(self.run_step("description-back", "--go", "D900"))
        self.assertEqual(self.text, self.m.old_text())
        self.assertEqual((self.dir / "asked").read_text().split("\n")[0], "show D900 --json")

    def test_file_without_upload_sends_nothing(self):
        self.decision(GOOD)
        self.assertEqual(self.run_step("file", "--go", "D900"), "run upload first")
        self.assertEqual(self.requests, [("GET", f"/mod-files/{self.m.FILE}/versions")])


if __name__ == "__main__":
    unittest.main()
