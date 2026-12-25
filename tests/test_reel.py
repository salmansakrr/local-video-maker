"""Fast checks that need no graphics card and no models:  python -m unittest"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME))
os.environ["REEL_PROJECTS"] = tempfile.mkdtemp()

import cv2          # noqa: E402
import numpy as np          # noqa: E402

from reel import director, edit, effects, get, hear, jobs, letters, looks, make, models, project, recipes, watch          # noqa: E402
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


class Own(unittest.TestCase):
    """Things people bring in themselves."""
    def test_silence_is_cut_and_every_clip_keeps_its_words(self):
        said = [{"word": w, "from": a, "to": a + .3} for w, a in (("Hello", 1), ("there.", 1.4), ("Next", 5), ("part.", 5.4))]
        with_clip = unittest.mock.patch.object(hear, "words", return_value=said)
        with with_clip, unittest.mock.patch.object(edit, "caption_place", return_value=.73):
            clips = edit.own_clips("me", Path("x.mp4"), 8)
        self.assertEqual([" ".join(k[0] for k in c["captions"]) for c in clips], ["Hello there.", "Next part."])
        self.assertLess(sum(c["out"] - c["in"] for c in clips), 2.8)
        self.assertLessEqual(clips[0]["out"], clips[1]["in"])

    def test_a_video_of_any_size_becomes_a_shot(self):
        name = project.create("brought")
        source = Path(tempfile.mkdtemp()) / "holiday.MOV"
        source.write_bytes(take(name, "seed", 1).read_bytes())
        got = make.bring_in(name, source, "Holiday 1.MOV")
        self.assertEqual(got, {"kind": "shot", "id": "Holiday_1"})
        video = cv2.VideoCapture(str(project.tries(name, "takes", "Holiday_1")[0]))
        self.assertEqual((video.get(3), video.get(4)), project.SHAPES["tall"])
        self.assertEqual(project.problems(name, project.load(name)), [])
        with self.assertRaises(ReelError):
            make.bring_in(name, source.with_suffix(".exe"), "x.exe")

    def test_a_note_cannot_look_outside_the_reel(self):
        name = project.create("notes")
        take(name, "a", 1)
        self.assertTrue(director.still_at(name, {"at": .5, "file": "takes/a_1.mp4"}).exists())
        for bad in ("../notes/reel.json", "C:/Windows/win.ini", "reel.json", "\\\\somewhere\\share\\x.mp4", "//somewhere/share/x.mp4"):
            with self.assertRaises(ReelError):
                director.still_at(name, {"at": .5, "file": bad})


class Everything(unittest.TestCase):
    """One film with every effect in it, really made."""
    def test_all_of_it_together(self):
        name = project.create("everything")
        for shot in ("a", "b"):
            take(name, shot, 3)
        for key, color in (("sky", (200, 120, 40)), ("logo", (0, 0, 255))):
            cv2.imwrite(str(project.next_file(name, "pictures", key, ".png")), np.full((300, 200, 3), color, np.uint8))
        import subprocess

        import imageio_ffmpeg
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", "sine=frequency=200:duration=2", str(project.next_file(name, "music", "me", ".flac"))], check=True)

        def plan(d):
            d["shots"] = {"a": {"own": True, "words": "x"}, "b": {"own": True, "words": "x"}}
            d["pictures"] = {"sky": {"own": True, "words": "x"}, "logo": {"own": True, "words": "x"}}
            d["music"] = {"me": {"own": True, "words": "x"}}
            d["edit"] = {"clips": [{"shot": "a", "in": 0, "out": 2, "speed": 2, "flip": True, "fade_in": .2, "captions": [["one two", 0, 1.8]]},
                                   {"picture": "sky", "seconds": 1, "enter": "dissolve"}, {"shot": "b", "in": .5, "out": 1.5, "speed": .5, "enter": "push", "bright": 1.2, "contrast": .9, "colour": .5},
                                   {"card": {"lines": ["End"]}, "seconds": 1, "enter": "black"}],
                         "sounds": [], "music": [{"use": "me", "from": 0, "to": "end", "voice": True}], "caption": {"style": "one"}, "export": {"size": 720, "file": "small"},
                         "layers": [{"text": "TITLE\nTWO", "from": 0, "to": [2, .5], "back": "#112233"}, {"picture": "logo", "from": [2, 0], "to": "end", "w": .2, "x": .85, "y": .1},
                                    {"shot": "b", "in": .5, "from": [3, 0], "to": [3, 1], "w": 1}]}
        project.change(name, plan)
        path = edit.render(name)
        video = cv2.VideoCapture(str(path))
        self.assertEqual((video.get(3), video.get(4)), (720, 1280))
        self.assertAlmostEqual(video.get(7) / 24, 1 + 1 + 2 + 1, delta=.1)
        video.set(cv2.CAP_PROP_POS_FRAMES, 40)          # the still: the logo sits upper right, the sky everywhere else
        frame = video.read()[1].astype(int)
        self.assertGreater(frame[128, 612, 2], 200)
        self.assertGreater(frame[900, 200, 0], 150)
        self.assertIn("one two", edit.subtitles(name))
        self.assertGreater(len(edit.still_of(path, 1)), 5000)

        twin = project.duplicate(name)
        self.assertEqual(len(project.load(twin)["edit"]["clips"]), 4)
        self.assertEqual(len(project.tries(twin, "takes", "a")), 1)

    def test_arabic_is_joined_and_runs_from_the_right(self):
        self.assertEqual(letters.as_seen("two words"), "two words")
        seen = letters.as_seen("\u0645\u0631\u062d\u0628\u0627 2 AI")          # marhaba 2 AI
        self.assertTrue(seen.startswith("AI 2 "))
        self.assertEqual(seen[-1], "\ufee3")          # the first letter, in its joined form, stands on the far right
        layer, _, _ = letters.caption_layer("\u0645\u0631\u062d\u0628\u0627 \u0628\u0643", 1080, 1, 80, {"style": "box"}, 0)
        half = layer.shape[1] // 2
        yellow = (layer[..., 0] > 240) & (layer[..., 2] < 120)
        self.assertGreater(yellow[:, half:].sum(), yellow[:, :half].sum())

    def test_light_and_colour(self):
        grey, red = np.full((4, 4, 3), 100, np.uint8), np.zeros((4, 4, 3), np.uint8)
        red[..., 2] = 200
        self.assertIsNone(looks.apply({"look": "none"}))
        self.assertAlmostEqual(int(looks.apply({"look": "none", "bright": 1.5})(grey)[0, 0, 0]), 150, delta=1)
        flat = looks.apply({"look": "none", "colour": .001})(red)[0, 0]
        self.assertLess(int(flat.max()) - int(flat.min()), 3)

    def test_a_faster_voice_is_shorter(self):
        x = np.sin(np.arange(effects.SR * 2) / 20).astype(np.float32)
        for speed in (.25, .5, 2, 4):
            self.assertAlmostEqual(len(edit.tempo(x, speed)) / effects.SR, 2 / speed, delta=.15)


class Captions(unittest.TestCase):
    def test_each_word_lights_up_in_turn(self):
        clip = {"in": 1.0, "captions": [["one two three", 1.5, 3.0, [1.5, 2.0, 2.5]]]}
        steps = edit.caption_steps(clip, 540, .5, {"style": "box"})
        self.assertEqual([(round(a, 2), round(b, 2)) for _, a, b, _ in steps], [(.5, 1.0), (1.0, 1.5), (1.5, 2.0)])
        self.assertEqual(len(edit.caption_steps(clip, 540, .5, {})), 1)

    def test_words_nobody_timed_still_share_the_caption(self):
        when = hear.starts(["changed by hand now", 2.0, 4.0, [2.0, 2.5]])
        self.assertEqual((len(when), when[0]), (4, 2.0))
        self.assertTrue(all(a < b < 4 for a, b in zip(when, when[1:])))


class Getting(unittest.TestCase):
    """Downloads, against a small server of our own."""
    DATA = bytes(range(256)) * 12000

    def setUp(self):
        import http.server
        data, asked = self.DATA, []

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                begin = int(self.headers["Range"].split("=")[1].split("-")[0])
                asked.append(begin)
                self.send_response(206)
                self.end_headers()
                self.wfile.write(data[begin:])

            def log_message(self, *a):
                pass
        self.asked, self.server = asked, http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.root = Path(tempfile.mkdtemp())
        for p in (unittest.mock.patch.object(get, "root", lambda: self.root), unittest.mock.patch.object(models, "HF", f"http://127.0.0.1:{self.server.server_port}/"),
                  unittest.mock.patch.dict(models.FILES, {"small": ("vae", "x/small.bin", len(data), hashlib.sha256(data).hexdigest()), "wrong": ("vae", "x/wrong.bin", len(data) - 5, ""), "swapped": ("vae", "x/swapped.bin", len(data), "0" * 64)})):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.server.shutdown)

    def test_it_goes_on_where_it_stopped(self):
        get.part("small").parent.mkdir(parents=True)
        get.part("small").write_bytes(self.DATA[:1000])
        os.utime(get.part("small"), (1, 1))
        get.fetch("small", lambda t: None)
        self.assertEqual(self.asked, [1000])
        self.assertEqual(get.place("small").read_bytes(), self.DATA)
        self.assertTrue(get.present("small"))

    def test_two_downloads_never_write_one_file(self):
        get.part("small").parent.mkdir(parents=True)
        get.part("small").write_bytes(b"somebody else is writing this")
        with self.assertRaises(RuntimeError):
            get.fetch("small", lambda t: None)
        self.assertTrue(get.moving("small"))

    def test_a_file_somebody_swapped_is_thrown_away(self):
        with self.assertRaises(RuntimeError):
            get.fetch("swapped", lambda t: None)
        self.assertFalse(get.place("swapped").exists() or get.part("swapped").exists())

    def test_every_model_has_a_fixed_version_and_a_fingerprint(self):
        for key, (_, address, _, known) in models.FILES.items():
            if key not in ("small", "wrong", "swapped"):
                self.assertRegex(address, r"/resolve/[0-9a-f]{40}/")
                self.assertRegex(known, r"^[0-9a-f]{64}$")

    def test_a_file_of_the_wrong_size_is_never_used(self):
        with self.assertRaises(RuntimeError):
            get.fetch("wrong", lambda t: None)
        self.assertFalse(get.present("wrong"))


class Claude(unittest.TestCase):
    def test_claude_is_woken_once_and_only_when_nothing_is_left(self):
        name = project.create("wake")
        t = director.talk(name)
        t.update(wants=True, messages=[{"who": "you", "text": "go", "at": 1}])
        done = {"reel": name, "kind": "draw", "item": "a", "state": "done", "result": "a_1.png", "note": "", "ended": 5}
        with unittest.mock.patch.object(director, "_turn") as turn:
            director.finished(name, [done, {**done, "item": "b", "state": "waiting"}])
            turn.assert_not_called()
            director.finished(name, [done])
            director.finished(name, [done])
            for _ in range(50):
                if turn.called:
                    break
                time.sleep(.01)
            self.assertEqual(turn.call_count, 1)
            self.assertIn("a_1.png", turn.call_args[0][1])

    def test_claude_gets_only_the_studio(self):
        for rule in director.ALLOWED:
            self.assertRegex(rule, r"^(Edit|Write)\(\./(projects/\*\*|LESSONS\.md)\)$|^Bash\(\./reel\.sh \*\)$|^PowerShell\(\.\\venv\\Scripts\\python\.exe -X utf8 -m reel \*\)$")

    def test_a_shared_film_cannot_slip_an_option_to_claude(self):
        name = project.create("shared")
        (project.folder(name) / "talk.json").write_text(json.dumps({"session": "--dangerously-skip-permissions", "messages": []}), encoding="utf-8")
        self.assertEqual(director.talk(name)["session"], "")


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

    def test_a_removed_film_is_only_moved(self):
        name = project.create("goodbye")
        where = project.remove(name)
        self.assertNotIn(name, project.names())
        self.assertTrue((where / "reel.json").is_file())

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
