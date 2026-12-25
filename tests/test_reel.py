"""Fast checks that need no graphics card and no models:  python -m unittest"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME))
os.environ["REEL_PROJECTS"] = tempfile.mkdtemp()

import cv2          # noqa: E402
import numpy as np          # noqa: E402

from reel import edit, effects, hear, jobs, make, models, project, recipes, watch          # noqa: E402
from reel.project import ReelError          # noqa: E402


jobs.SAVED = Path(os.environ["REEL_PROJECTS"]) / "queue.json"          # never touch the line of a studio that is running
jobs.TIMES = Path(os.environ["REEL_PROJECTS"]) / "times.json"


def take(name: str, shot: str, seconds: float = 2, tone: bool = True) -> Path:
    """A small real video with a beep in it."""
    import subprocess

    import imageio_ffmpeg
    out = project.next_file(name, "takes", shot, ".mp4")
    sound = f"sine=frequency=300:duration={seconds}" if tone else f"anullsrc=duration={seconds}"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size=272x480:rate=24:duration={seconds}",
                    "-f", "lavfi", "-i", sound, "-shortest", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


class Plan(unittest.TestCase):
    def test_the_example_in_the_guide_has_no_problems(self):
        text = (HOME / "AGENTS.md").read_text(encoding="utf-8")
        data = json.loads(text.split("```json", 1)[1].split("```", 1)[0])
        self.assertEqual(project.problems(project.create("guide example"), data), [])

    def test_mistakes_are_found_before_filming(self):
        name = project.create("mistakes")
        data = project.load(name)
        data["shots"] = {"1": {"picture": "nobody", "words": "She waits.", "say": "Hello.", "seconds": 9}}
        found = " ".join(project.problems(name, data))
        for part in ("does not exist", "2 to 6", "not in 'words'"):
            self.assertIn(part, found)

    def test_names_cannot_leave_the_folder(self):
        for bad in ("../x", "a/b", "", "C:\\x"):
            with self.assertRaises(ReelError):
                project.folder(bad)
            with self.assertRaises(ReelError):
                project.tries("mistakes", "takes", bad)

    def test_a_new_try_never_replaces_an_old_one(self):
        name = project.create("tries")
        for n in (1, 2, 10):
            (project.folder(name) / "takes" / f"a_{n}.mp4").write_bytes(b"x")
        self.assertEqual(project.next_file(name, "takes", "a", ".mp4").name, "a_11.mp4")
        self.assertEqual(project.chosen(name, "takes", "a").name, "a_10.mp4")
        self.assertEqual(project.chosen(name, "takes", "a", 2).name, "a_2.mp4")

    def test_pictures_are_drawn_after_the_ones_they_need(self):
        name = project.create("order")
        project.change(name, lambda d: d.update(pictures={"b": {"words": "x", "from": ["a"]}, "a": {"words": "x"}}))
        self.assertEqual(make.missing(name, "pictures"), ["a", "b"])
        project.change(name, lambda d: d["pictures"]["a"].update({"from": ["b"]}))
        with self.assertRaises(ReelError):
            make.missing(name, "pictures")


class Recipes(unittest.TestCase):
    def test_every_wire_goes_to_a_box_that_exists(self):
        film = {"model": "m.gguf", "reader": "r", "decoder": "d", "voice": "v", "doubler": "u"}
        small = {"model": "k.safetensors", "reader": "r", "decoder": "d"}
        graphs = [recipes.picture("x", ["a.png", "b.png"], 1, "tall", "t", {**small, "fast": "f"}), recipes.picture("x", ["a.png", "b.png"], 1, "tall", "t", small), recipes.picture("x", [], 1, "wide", "t", small),
                  recipes.film("x", "y", 4, "tall", 1, film, "t", "a.png", "b.png"), recipes.film("x", "y", 4, "wide", 1, film, "t", frame="hd"), recipes.music("x", 30, 90, "C major", 1, "t", {"model": "a"})]
        for g in graphs:
            for box in g.values():
                for value in box["inputs"].values():
                    if isinstance(value, list):
                        self.assertIn(value[0], g)


class Advice(unittest.TestCase):
    def ask(self, kind="nvidia", gb=16, ram=32, free=500):
        return models.advise({"system": "Windows", "card": {"kind": kind, "name": "x", "gb": gb}, "ram_gb": ram, "free_gb": free, "models_dir": "D:/m"})

    def test_what_each_computer_is_told(self):
        for gb, ram, film, pictures, frame in ((4, 32, None, None, None), (6, 32, "small", "klein", "hd"), (8, 32, "int8", "klein", "hd"), (8, 16, None, "klein", None), (12, 32, "int8", "klein", "hd"),
                                               (16, 32, "q8", "qwen-q4", "full"), (16, 24, "small", "klein", "full"), (24, 64, "int8", "qwen-int8", "full"), (48, 128, "int8", "qwen-int8", "full")):
            with self.subTest(card=gb, ram=ram):
                a = self.ask(gb=gb, ram=ram)
                self.assertEqual((a["film"]["choice"], a["pictures"]["choice"], a["film"].get("frame")), (film, pictures, frame))
                self.assertIn("Your computer", models.plain({"card": {"kind": "nvidia", "name": "x", "gb": gb}, "ram_gb": ram, "free_gb": 500, "models_dir": ""}, a))

    def test_no_promises_to_macs_and_amd(self):
        for kind in ("apple", "amd", "none"):
            a = self.ask(kind=kind, gb=64, ram=64)
            self.assertIsNone(a["film"])
            self.assertTrue(a["notes"])

    def test_a_full_drive_is_said(self):
        self.assertTrue(any("free space" in n for n in self.ask(free=30)["notes"]))

    def test_every_file_in_a_set_exists_and_the_guide_names_every_version(self):
        guide = (HOME / "MODELS.md").read_text(encoding="utf-8")
        for part, versions in models.SETS.items():
            for version, s in versions.items():
                self.assertTrue(all(f in models.FILES for f in s["files"]))
                if part != "music":
                    self.assertIn(f"`{version}`", guide)


class Edit(unittest.TestCase):
    def test_a_whole_edit_is_made(self):
        name = project.create("cut")
        take(name, "a"), take(name, "b", tone=False)
        def plan(d):
            d["shots"] = {k: {"words": "x", "seconds": 2} for k in "ab"}
            d["edit"] = {"clips": [{"shot": "a", "in": .5, "out": 1.5, "captions": [["Hello there", .6, 1.4]], "label": "NOW", "zoom": [1, 1.1]},
                                   {"shot": "b", "in": 0, "out": 1, "mute": True}, {"card": {"lines": ["The end"], "button": "ok"}, "seconds": 1}],
                         "sounds": [{"play": s, "at": [2, 0]} for s in effects.SOUNDS], "music": []}
        project.change(name, plan)
        out = edit.render(name, draft=True)
        video = cv2.VideoCapture(str(out))
        self.assertAlmostEqual(video.get(cv2.CAP_PROP_FRAME_COUNT), 72, delta=1)
        self.assertAlmostEqual(video.get(cv2.CAP_PROP_FRAME_HEIGHT) / video.get(cv2.CAP_PROP_FRAME_WIDTH), 16 / 9, delta=.02)

    def test_moments_follow_the_clips(self):
        clips = [{"at": 0, "frames": 24}, {"at": 1, "frames": 48}]
        self.assertAlmostEqual(edit.moment([2, -.15], clips, 3), .85)
        self.assertEqual(edit.moment("end", clips, 3), 3)
        with self.assertRaises(ReelError):
            edit.moment([9, 0], clips, 3)

    def test_a_still_is_kept_as_a_picture(self):
        name = project.create("still")
        take(name, "a")
        project.change(name, lambda d: d.update(shots={"a": {"words": "x"}}))
        last, first = make.still(name, "a", None, "go"), make.still(name, "a", 0, "go")
        self.assertEqual([last.name, first.name], ["go_1.png", "go_2.png"])
        self.assertGreater(np.abs(cv2.imread(str(last)).astype(int) - cv2.imread(str(first))).mean(), 1)


class Blank(unittest.TestCase):
    def test_a_black_picture_never_counts_as_done(self):
        name = project.create("blank")
        path = project.next_file(name, "pictures", "a", ".png")
        cv2.imwrite(str(path), np.zeros((90, 50, 3), np.uint8))
        with self.assertRaises(ReelError):
            make.not_blank(path)
        self.assertFalse(path.exists())


class Hearing(unittest.TestCase):
    def test_spelling_does_not_matter_when_comparing(self):
        self.assertGreater(hear.match("WHO IS MAKING MY CALLS?!", "who is making my calls"), .95)
        self.assertLess(hear.match("Cookies!", ""), .5)


class Jobs(unittest.TestCase):
    def test_the_same_work_is_not_put_in_line_twice(self):
        line = jobs.Jobs()
        line.pause(True)
        name = project.create("line")
        first, again = line.add(name, "film", "a"), line.add(name, "film", "a")
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(jobs.now(line)["waiting"], 1)
        line.stop(first["id"], "")
        self.assertIsNone(jobs.now(line))
        self.assertEqual(first["state"], "stopped")

    def test_a_pause_survives_a_restart(self):
        line = jobs.Jobs()
        line.pause(True)
        after = jobs.Jobs()
        after.begin()
        self.assertTrue(after.paused)
        after.pause(False)


if __name__ == "__main__":
    unittest.main()
