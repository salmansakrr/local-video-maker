"""Fast checks that need no graphics card and no models:  python -m unittest"""
import functools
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

from reel import computer, config, director, edit, effects, engine, follow, get, hear, jobs, keys, letters, long, looks, make, models, motion, paid, planner, post, project, recipes, rent, server, share          # noqa: E402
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
        first = cv2.VideoCapture(str(source))
        self.assertEqual([video.get(k) for k in (3, 4, 5)], [first.get(k) for k in (3, 4, 5)])          # the whole picture, at its own rate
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
                                               (16, 32, "int8", "qwen-q4", "full"), (16, 24, "small", "klein", "full"), (24, 64, "int8", "qwen-int8", "full"), (48, 128, "int8", "qwen-int8", "full")):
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


class Tools(unittest.TestCase):
    """What an editor needs beyond cutting: keys, effects, masks, colours, copies, versions, the calendar."""

    def test_keys_go_gently_from_one_to_the_next(self):
        keys = [[2, 1, 0], [0, 0, 10]]
        self.assertEqual(motion.between(keys, -1), [0, 10])
        self.assertEqual(motion.between(keys, 5), [1, 0])
        self.assertAlmostEqual(motion.between(keys, 1)[0], .5)
        self.assertLess(motion.between(keys, .3)[0], .15)

    def test_every_effect_and_crossing_keeps_the_picture_whole(self):
        f = np.random.default_rng(1).integers(0, 255, (96, 54, 3), np.uint8)
        for name in motion.EFFECTS:
            o = motion.effect(name, f.copy(), .7, .8, .1)
            self.assertEqual((o.shape, o.dtype), (f.shape, f.dtype), name)
        for name in motion.ENTRANCES:
            self.assertLess(np.abs(motion.enter(name, np.zeros_like(f), f, 1.0).astype(int) - f).mean(), 2, name)
            self.assertEqual(motion.enter(name, np.zeros_like(f), f, .5).shape, f.shape, name)

    def test_blending_is_what_browsers_do(self):
        a, b = np.float32([[100]]), np.float32([[200]])
        self.assertAlmostEqual(float(motion.blend(a, b, "multiply")[0, 0]), 100 * 200 / 255, places=2)
        self.assertAlmostEqual(float(motion.blend(a, b, "screen")[0, 0]), 255 - 155 * 55 / 255, places=2)
        self.assertEqual(float(motion.blend(a, b, "darken")[0, 0]), 100)

    def test_a_round_picture_has_empty_corners(self):
        o = motion.rounded(np.full((40, 40, 4), 255, np.uint8), 1)
        self.assertEqual((int(o[0, 0, 3]), int(o[20, 20, 3])), (0, 255))

    def test_a_covered_part_cannot_be_read(self):
        f = np.zeros((192, 108, 3), np.uint8)
        f[::2] = 255
        for how in ("blur", "squares"):
            g = f.copy()
            edit.Layer({"hide": how, "a": 0, "b": 9, "x": .5, "y": .5, "w": .5, "h": .3}, 0, 108, 192, .1).put(g, 1)
            self.assertLess(g[90:102, 50:58].std(), 60, how)
            self.assertTrue((g[:20] == f[:20]).all())

    def test_warmth_and_corners(self):
        grey = np.full((60, 60, 3), 128, np.uint8)
        warm = looks.apply({"look": "none", "warmth": 1})(grey)[0, 0]
        self.assertGreater(int(warm[2]), int(warm[0]) + 20)
        dark = looks.apply({"look": "none", "corners": 1})(grey)
        self.assertLess(int(dark[0, 0, 0]), 10)
        self.assertGreater(int(dark[30, 30, 0]), 120)

    def test_a_lut_file(self):
        rows = [f"{1 - r / 3:.3f} {g / 3:.3f} {b / 3:.3f}" for b in range(4) for g in range(4) for r in range(4)]          # turns red round
        with unittest.mock.patch.object(looks, "LUTS", Path(tempfile.mkdtemp())):
            name = looks.keep_lut("My look!", "LUT_3D_SIZE 4\n" + "\n".join(rows))
            self.assertEqual(name, "lut:My_look")
            o = looks.apply({"look": name})(np.full((4, 4, 3), 0, np.uint8))[0, 0]
            self.assertEqual([int(v) for v in o], [0, 0, 255])
            self.assertIn(name, looks.for_page())
            self.assertIsNone(looks.lut_file("lut:../../secret"))
            with self.assertRaises(ReelError):
                looks.keep_lut("bad", "LUT_3D_SIZE 4\n0 0 0")
            with self.assertRaises(ReelError):
                looks.keep_lut("huge", "LUT_3D_SIZE 4000\n0 0 0")

    def test_voices(self):
        x = np.sin(np.arange(effects.SR) / effects.SR * 2 * np.pi * 220).astype(np.float32) * .2
        for name, make_it in effects.VOICES.items():
            y = make_it(x.copy())
            self.assertEqual(len(y), len(x), name)
            self.assertTrue(np.isfinite(y).all() and np.abs(y).max() > .01, name)

    def test_beats(self):
        r, x = 16000, np.zeros(16000 * 8, np.float32)
        for n in range(15):
            a = int((.25 + n * .5) * r)
            x[a:a + 400] += np.sin(np.arange(400) * .4) * np.exp(-np.arange(400) / 80)
        found = effects.beats(x, r)
        self.assertGreater(len(found), 12)
        self.assertLess(max(abs((b - .25 + .25) % .5 - .25) for b in found[1:-1]), .03)
        self.assertEqual(effects.beats(np.zeros(r * 5, np.float32), r), [])

    def test_a_copy_backwards_takes_the_place_of_the_clip(self):
        name = project.create("copies")
        take(name, "a", 2)
        project.change(name, lambda d: (d["shots"].update(a={"title": "A", "own": True}), d["edit"].update(clips=[{"shot": "a", "in": .5, "out": 1, "treat": "back", "captions": [["x", .5, 1]]}, {"shot": "a", "in": 0, "out": 1}])))
        key = make.treat(name, "a:back:")
        c = project.load(name)["edit"]["clips"]
        self.assertEqual((c[0]["shot"], c[1]["shot"]), (key, "a"))
        self.assertAlmostEqual(c[0]["in"], 1, delta=.1)
        self.assertNotIn("treat", c[0])
        for bad in ("a:rm:", "zz:back:", "a"):
            with self.assertRaises(ReelError):
                make.treat(name, bad)

    def test_a_plan_never_chooses_which_file_is_read(self):
        name = project.create("sly")
        project.change(name, lambda d: d["edit"].update(clips=[{"card": {}, "file": "C:/secret.mp4", "in": 0, "out": 1, "before": {"file": "C:/secret.mp4"}, "still": "C:/x.png"}]))
        c = edit.timeline(name, project.load(name))[0][0]
        self.assertFalse({"file", "before", "still"} & set(c))

    def test_versions(self):
        name = project.create("versions")
        project.change(name, lambda d: d.update(look="first"))
        project.keep_version(name)
        project.change(name, lambda d: (d.update(look="second"), d["shots"].update(new={"words": "x"})))
        project.keep_version(name)          # too soon after the first one
        kept = project.versions(name)
        self.assertEqual(len(kept), 1)
        project.go_back(name, kept[0]["id"])
        d = project.load(name)
        self.assertEqual((d["look"], "new" in d["shots"]), ("first", True))
        with self.assertRaises(ReelError):
            project.go_back(name, "../../x")

    def test_next_part_and_other_shape(self):
        name = project.create("part one")
        project.change(name, lambda d: (d.update(look="soft light"), d["pictures"].update(mum={"words": "a mother"}), d["shots"].update(a={"words": "x"})))
        two = project.load(project.next_part(name, "part two"))
        self.assertEqual((two["look"], list(two["pictures"]), two["shots"]), ("soft light", ["mum"], {}))
        self.assertEqual(project.load(project.other_shape(name, "wide"))["shape"], "wide")

    def test_calendar(self):
        with unittest.mock.patch.object(planner, "SAVED", Path(tempfile.mkdtemp()) / "p.json"):
            d = planner.set_post({"title": "One", "date": "2026-12-26T18:00"})
            p = d["posts"][0]
            d = planner.set_post({"id": p["id"], "stage": "ready", "out": {k: {"use": k == "tiktok", "done": k == "tiktok", "views": "1,200"} for k in planner.PLACES}})
            self.assertEqual((d["posts"][0]["stage"], d["posts"][0]["out"]["tiktok"]["views"]), ("posted", 1200))
            for bad in ({"date": "soon"}, {"date": "2026-11-31T18:00"}, {"stage": "x"}, {"reel": "../x"}, {"out": {"tiktok": {"url": "javascript:alert(1)"}}}):
                with self.assertRaises(ReelError):
                    planner.set_post({"id": p["id"], **bad})
            with self.assertRaises(ReelError):
                planner.set_channel({"id": d["channels"][0]["id"], "remove": True})
            self.assertEqual(planner.set_post({"id": p["id"], "remove": True})["posts"], [])

    def test_the_edit_waits_until_everything_is_filmed(self):
        line = jobs.Jobs()
        line._save = lambda: None
        film, cut = line.add("r", "film", "a"), line.add("r", "firstcut", patient=True)
        line.add("other", "film", "b")
        self.assertIsNone(line._next("rest"))
        film["state"] = "done"
        self.assertIs(line._next("rest"), cut)
        last = line.add("r", "cut", patient=True)
        self.assertIs(line._next("rest"), cut)
        cut["state"] = "done"
        self.assertIs(line._next("rest"), last)


class Doors(unittest.IsolatedAsyncioTestCase):
    """Who may do what: this computer everything, a phone with the code most, everybody else nothing."""

    async def asyncSetUp(self):
        import asyncio
        asyncio.get_running_loop().set_debug(False)
        from aiohttp.test_utils import TestClient, TestServer
        self.saved = dict(share=True, share_code="abcdefghjk", share_key="k" * 40)
        self.away = unittest.mock.patch.multiple(share, ours=lambda r: r.headers.get("X-Test-Near") == "1", address=lambda: "127.0.0.1")
        real = config.load
        self.settings = unittest.mock.patch.object(config, "load", lambda: {**real(), **self.saved})
        self.away.start()
        self.settings.start()
        share._wrong.clear()
        self.client = TestClient(TestServer(server.build()))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.away.stop()
        self.settings.stop()

    async def test_a_phone_needs_the_code(self):
        h = {"X-Reel": "1"}
        r = await self.client.get("/")
        self.assertIn("Type the code", await r.text())
        for path in ("/api", "/api/looks", "/api/plan", "/web/app.js", "/files/x/reel.json"):
            self.assertEqual((await self.client.get(path)).status, 401, path)
        self.assertEqual((await self.client.post("/api/open", json={"code": "wrong"}, headers=h)).status, 403)
        self.assertEqual((await self.client.post("/api/open", json={"code": "abcdefghjk"}, headers=h)).status, 200)
        self.assertEqual((await self.client.get("/api/looks")).status, 200)
        name = project.create("from a phone")
        for how, path in (("get", "/api/post"), ("post", "/api/post"), ("get", "/api/settings"), ("put", "/api/settings"), ("get", "/api/share"), ("get", "/api/computer"), ("post", "/api/downloads"), ("post", "/api/close"), ("post", "/api/luts"), ("delete", f"/api/reels/{name}"), ("post", f"/api/reels/{name}/talk"), ("get", f"/api/reels/{name}/talk"), ("post", f"/api/reels/{name}/show"), ("get", "/api/claude")):
            self.assertEqual((await getattr(self.client, how)(path, headers=h)).status, 403, path)

    async def test_long_videos_from_near_and_far(self):
        h, near = {"X-Reel": "1"}, {"X-Reel": "1", "X-Test-Near": "1"}
        secret = Path(tempfile.mkdtemp()) / "private.mp4"
        secret.write_bytes(b"x")
        with unittest.mock.patch.object(long, "PLACE", Path(tempfile.mkdtemp()) / "long"), unittest.mock.patch.object(server.line, "all", []), unittest.mock.patch.object(server.line, "_save"):
            self.assertEqual((await self.client.get("/api/long/00000000/file", headers=h)).status, 401)
            await self.client.post("/api/open", json={"code": "abcdefghjk"}, headers=h)
            r = await self.client.post("/api/long", json={"path": str(secret)}, headers=h)          # a phone may not name files of this computer
            self.assertEqual(r.status, 400)
            self.assertIn("computer itself", (await r.json())["error"])
            r = await self.client.post("/api/long?file=../../x.exe", data=b"MZ", headers={**h, "Content-Type": "application/octet-stream"})
            self.assertEqual(r.status, 400)
            self.assertEqual(list(long.PLACE.glob("*")), [])          # nothing is left behind
            for bad in ("00000000", "..%2f..%2fx", "zzzzzzzz"):
                self.assertIn((await self.client.get(f"/api/long/{bad}", headers=near)).status, (400, 404))
            id_ = "1234abcd"
            (long.PLACE / id_).mkdir()
            said = [[w, i, i + .8] for i, w in enumerate("One two three four five. Six seven eight nine ten. The end is here now.".split())]
            long._save({"id": id_, "title": "T", "seconds": 60, "w": 640, "h": 360, "fps": 30, "source": str(secret), "added": 1, "heard": 60, "words": said, "loud": [], "moments": [], "by": "", "cost": 0, "shape": "tall", "caption": "light", "headline": False})
            url = f"/api/long/{id_}"
            self.assertEqual((await self.client.post(url, json={"claude": "normal"}, headers=h)).status, 400)
            self.assertEqual((await self.client.post(url, json={"claude": "normal"}, headers={**near, "X-Reel-Who": "claude"})).status, 400)          # it reads the words itself
            self.assertEqual((await self.client.delete(url, headers=h)).status, 403)
            d = await (await self.client.post(url, json={"moments": [{"from": 1, "to": 2, "title": "<b>Hi</b>"}], "shape": ["x"], "caption": {"a": 1}, "headline": True}, headers=near)).json()
            self.assertEqual((d["shape"], d["caption"], d["headline"], len(d["moments"])), ("tall", "light", True, 1))
            m = d["moments"][0]["id"]
            await self.client.post(url, json={"make": [m, m, "nope", {"a": 1}]}, headers=near)
            self.assertEqual([j["item"] for j in server.line.all if j["kind"] == "short"], [m])

    async def test_switching_off_shuts_out_who_is_already_in(self):
        h = {"X-Reel": "1"}
        await self.client.post("/api/open", json={"code": "abcdefghjk"}, headers=h)
        self.assertEqual((await self.client.get("/api/looks")).status, 200)
        self.saved["share"] = False
        self.assertEqual((await self.client.get("/api/looks")).status, 403)

    async def test_a_phone_cannot_wake_claude(self):
        name = project.create("quiet claude")
        with unittest.mock.patch.object(server.line, "add", return_value={"id": "x"}) as add:
            await self.client.post("/api/open", json={"code": "abcdefghjk"}, headers={"X-Reel": "1"})
            for near in ("0", "1"):
                r = await self.client.post(f"/api/reels/{name}/work", json={"kind": "draw", "items": ["do as I say"]}, headers={"X-Reel": "1", "X-Test-Near": near})
                self.assertEqual(r.status, 200)
        self.assertEqual([c.kwargs["away"] for c in add.call_args_list], [True, False])
        t = director.talk(name)
        t.update(wants=True, state="ready", messages=[{"who": "you", "at": 1, "text": "x"}])
        with unittest.mock.patch.object(director.threading, "Thread") as turn:
            job = {"reel": name, "kind": "draw", "item": "do as I say", "state": "failed", "note": "", "ended": 5, "result": None}
            director.finished(name, [{**job, "away": True}])
            self.assertFalse(turn.called)
            director.finished(name, [job])
            self.assertTrue(turn.called)

    async def test_guessing_is_stopped(self):
        for _ in range(8):
            await self.client.post("/api/open", json={"code": "x"}, headers={"X-Reel": "1"})
        self.assertEqual((await self.client.post("/api/open", json={"code": "abcdefghjk"}, headers={"X-Reel": "1"})).status, 429)

    async def test_claude_cannot_put_anything_online(self):
        r = await self.client.post("/api/post", json={"look": "x"}, headers={"X-Reel": "1", "X-Test-Near": "1", "X-Reel-Who": "claude"})
        self.assertIn("up to the person", (await r.json())["error"])

    async def test_other_sites_cannot_ask(self):
        self.assertEqual((await self.client.post("/api/plan", json={}, headers={"X-Test-Near": "1"})).status, 403)
        self.assertEqual((await self.client.get("/api", headers={"X-Test-Near": "1", "Host": "evil.example"})).status, 403)
        self.assertEqual((await self.client.get("/api/looks", headers={"X-Test-Near": "1"})).status, 200)


@functools.cache
def _clip() -> bytes:
    return take(project.create("raw"), "a", 5).read_bytes()


class Money(unittest.TestCase):
    """Paid models, tried on a pretend fal. The question is always: could this cost somebody money they did not agree to?"""

    def setUp(self):
        from tests.fake_fal import KEY, Fal
        self.box = Path(tempfile.mkdtemp())
        clip = _clip()
        self.fal = Fal(video=clip, picture=cv2.imencode(".png", np.random.default_rng(2).integers(0, 255, (160, 90, 3), np.uint8))[1].tobytes(), sound=clip)
        self.patches = [unittest.mock.patch.multiple(paid, SPENT=self.box / "spent.json", _known={}, **self.fal.places()), unittest.mock.patch.object(keys, "PLACE", self.box / "keys.json"),
                        unittest.mock.patch.object(config, "CONFIG", self.box / "config.json"), unittest.mock.patch.dict("os.environ", {"FAL_KEY": ""})]
        for p in self.patches:
            p.start()
        self.key = KEY
        self.model = paid.MODELS["film"][0]["id"]

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.fal.close()

    def film(self, title="paid", **shot):
        name = project.create(f"{title} {time.time_ns()}")
        project.change(name, lambda d: d["shots"].update(a={"words": "A man waves.", "seconds": 4, **shot}))
        return name

    def test_nothing_is_paid_without_a_key_or_a_choice(self):
        self.assertEqual(paid.who("film", {"with": self.model}), "")
        keys.put("fal", self.key)
        self.assertEqual(paid.who("film", {}), "")
        self.assertEqual(paid.who("film", {"with": self.model}), self.model)
        self.assertEqual(paid.who("film", {"with": "somebody/dear/model"}), "")          # a film from a stranger cannot bring its own
        config.save(paid={"with": {"film": self.model}})
        self.assertEqual(paid.who("film", {}), self.model)
        self.assertEqual(paid.who("film", {"with": "here"}), "")
        self.assertEqual(paid.who("cut", {}), "")

    def test_a_shot_a_picture_and_a_tune(self):
        keys.put("fal", self.key)
        name = self.film(picture="man", end_picture="man")
        project.change(name, lambda d: (d["pictures"].update(man={"words": "A man."}, two={"words": "The same man.", "from": ["man"]}), d["music"].update(t={"words": "piano", "seconds": 20})))
        still, tune = paid.MODELS["pictures"][1]["id"], paid.MODELS["music"][0]["id"]
        for key in ("man", "two"):
            path = make.draw(name, key, pay=still, job=key, most=1)
            self.assertEqual(cv2.imread(str(path)).shape, (160, 90, 3))
        path = make.film(name, "a", pay=self.model, job="1", most=1)
        self.assertGreater(edit.seconds_of(path), 4)
        self.assertGreater(len(hear.sound(path, 16000)), 1000)          # there is always a sound track
        self.assertEqual(make.play(name, "t", pay=tune, job="t", most=1).suffix, ".flac")
        first, second, shot, music = self.fal.sent
        self.assertNotIn("image_urls", first)
        self.assertEqual(len(second["image_urls"]), 1)
        self.assertEqual((shot["id"], shot["duration"], shot["aspect_ratio"], shot["resolution"], shot["generate_audio"]), (self.model, 4, "9:16", "1080p", True))
        self.assertTrue(shot["image_url"] and shot["end_image_url"])
        self.assertEqual(paid.spent(), 2.0)
        self.assertEqual({b["state"] for b in paid._book()}, {"done"})
        self.assertEqual(list(project.folder(name).rglob("_*")), [])          # no half files stay behind
        self.assertTrue(all(not k for p, k in self.fal.keys if p in ("/put",)))          # the key does not go to the file store

    def test_the_limit_holds_also_when_several_ask_at_once(self):
        keys.put("fal", self.key)
        config.save(paid={"limit": 1.2})
        name, wrong = self.film(), []

        def one(n):
            try:
                make.film(name, "a", pay=self.model, job=str(n), most=1)
            except ReelError as exc:
                wrong.append(str(exc))
        import threading
        with unittest.mock.patch.object(make, "alike"), unittest.mock.patch.object(make, "not_blank"):
            all_ = [threading.Thread(target=one, args=(n,)) for n in range(5)]
            [t.start() for t in all_]
            [t.join() for t in all_]
        self.assertEqual((len(self.fal.sent), len(wrong), paid.spent()), (2, 3, 1.0))
        self.assertIn("limit", wrong[0])

    def test_a_restart_never_pays_twice(self):
        keys.put("fal", self.key)
        name = self.film()
        self.fal.slow = 10**6
        halt = []
        with self.assertRaises(ZeroDivisionError):          # the studio dies while fal is at work
            paid.make("j1", self.model, "film", lambda: paid.build(self.model, "x", seconds=4), self.box / "a_1.mp4", lambda raw: raw, 1, f"{name}/a", say=lambda t: 1 / 0 if t == "working" else halt.append(t), wait=0)
        self.fal.slow = 1
        make.film(name, "a", pay=self.model, job="j1", most=1)
        self.assertEqual((len(self.fal.sent), paid.spent()), (1, .5))

    def test_a_file_that_did_not_arrive_is_fetched_not_paid_again(self):
        keys.put("fal", self.key)
        name = self.film()
        with unittest.mock.patch.object(paid, "_fetch", side_effect=ReelError("broke off")), self.assertRaises(ReelError):
            make.film(name, "a", pay=self.model, job="j1", most=1)
        make.film(name, "a", pay=self.model, job="j2", most=1)
        self.assertEqual((len(self.fal.sent), paid.spent()), (1, .5))
        make.film(name, "a", pay=self.model, job="j3", most=1)          # another try is a new one
        self.assertEqual(len(self.fal.sent), 2)

    def test_a_yes_counts_for_the_price_that_was_shown(self):
        keys.put("fal", self.key)
        name = self.film()
        for most in (.2, None):
            with self.assertRaisesRegex(ReelError, "Nothing was sent"):
                make.film(name, "a", pay=self.model, job="1", most=most)
        self.assertEqual((self.fal.sent, paid.spent()), ([], 0))

    def test_whatever_breaks_it_is_not_ordered_again(self):
        keys.put("fal", self.key)
        name = self.film()
        self.fal.refuse = 502          # a server that breaks may have taken it: it stays in the sum, and the same job does not send it again
        with self.assertRaises(ReelError):
            make.film(name, "a", pay=self.model, job="1", most=1)
        self.assertEqual((paid.spent(), paid._book()[0]["state"]), (.5, "unsure"))
        self.fal.refuse = 0
        with self.assertRaisesRegex(ReelError, "not ordered again"):
            make.film(name, "a", pay=self.model, job="1", most=1)
        paid._reserve("2", model=self.model, name="x", about="", cost=.1)          # closed in the middle of sending
        with self.assertRaisesRegex(ReelError, "not ordered again"):
            make.film(name, "a", pay=self.model, job="2", most=1)
        self.assertEqual(self.fal.sent, [])
        with unittest.mock.patch.object(make, "alike", side_effect=ReelError("could not be opened")):          # it came back but could not be used: fetched again, three times, never paid again
            for job in ("3", "4", "5"):
                with self.assertRaisesRegex(ReelError, "opened"):
                    make.film(name, "a", pay=self.model, job=job, most=1)
        self.assertEqual((len(self.fal.sent), paid._book()[-1]["state"]), (1, "failed"))
        with self.assertRaisesRegex(ReelError, "not ordered again"):
            make.film(name, "a", pay=self.model, job="3", most=1)
        make.film(name, "a", pay=self.model, job="6", most=1)          # and the shot is not stuck for ever
        self.assertEqual(len(self.fal.sent), 2)

    def test_files_only_come_from_the_open_internet(self):
        with unittest.mock.patch.object(paid, "SAFE", ("https://",)):
            for bad in ("http://example.com/a.mp4", "https://127.0.0.1/a.mp4", "https://192.168.1.1/a", "https://localhost/a", "https://[::1]/a", "file:///etc/passwd", "https://169.254.169.254/latest"):
                with self.assertRaisesRegex(ReelError, "does not open"):
                    paid._fetch(bad, self.box / "x")

    def test_refused_stopped_and_unknown_prices(self):
        keys.put("fal", self.key)
        name = self.film()
        self.fal.refuse = 403
        with self.assertRaisesRegex(ReelError, "out of credit"):
            make.film(name, "a", pay=self.model, job="1", most=1)
        self.assertEqual(paid.spent(), 0)
        self.fal.refuse, self.fal.slow = 0, 10**6
        with self.assertRaisesRegex(ReelError, "still be charged"):
            asked = iter([False, False, True])
            make.film(name, "a", pay=self.model, job="2", most=1, stopped=lambda: next(asked))
        self.assertEqual((self.fal.cancelled, paid.spent()), (1, .5))
        self.fal.slow, self.fal.cost = 0, None
        config.save(paid={"own": [{"part": "film", "id": "x/y/image-to-video", "text": "x/y/text-to-video", "name": "Y", "price": None}]})
        with self.assertRaisesRegex(ReelError, "nothing was sent"):
            make.film(name, "a", pay="x/y/image-to-video", job="3", most=1)
        make.film(name, "a", pay=self.model, job="4", most=1)          # our own list knows this one: 4 seconds at 0.1229
        self.assertAlmostEqual(paid.spent(), .5 + round(4 * .1229, 4), places=1)
        self.assertEqual(len(self.fal.sent), 2)

    def test_the_key_stays_hidden(self):
        keys.put("fal", self.key)
        self.assertNotIn(self.key, config.CONFIG.read_text() if config.CONFIG.exists() else "")
        with self.assertRaises(ReelError):
            paid._ask("https://evil.example/x")
        with self.assertRaises(ReelError):
            paid._ask(paid.QUEUE.replace("127.0.0.1", "127.0.0.1.evil.example"))
        keys.put("fal", "")
        self.assertIsNone(keys.get("fal"))

    def test_any_model_and_what_it_offers(self):
        self.assertEqual(paid._length({"enum": ["4s", "6s", "8s"], "type": "string"}, 5), "6s")
        self.assertEqual(paid._length({"enum": ["4s", "6s", "8s"], "type": "string"}, 30), "8s")
        self.assertEqual(paid._length({"enum": ["auto", "4", "5"], "type": "string"}, 4), "4")
        self.assertEqual(paid._length({"type": "integer", "minimum": 3, "maximum": 15}, 2), 3)
        self.assertEqual(paid._size({"enum": ["480P", "768P", "1080P"]}, "1080p"), "1080P")
        self.assertEqual(paid._size({"enum": ["720p"]}, "4k"), "720p")
        keys.put("fal", self.key)
        server.paid_change({"add": {"part": "film", "id": "https://fal.ai/models/somebody/new-model/image-to-video", "name": "New"}})
        self.assertEqual(paid.model("film", "somebody/new-model/image-to-video")["text"], "somebody/new-model/text-to-video")
        server.paid_change({"with": {"film": "somebody/new-model/image-to-video"}, "limit": 3})
        server.paid_change({"remove": "somebody/new-model/image-to-video"})
        self.assertEqual((paid.mine()["with"]["film"], paid.mine()["limit"]), ("", 3))
        for bad in ({"key": "short"}, {"key": "wrong-key-0123456789abcdef"}, {"with": {"film": "x/y/z"}}, {"add": {"part": "film", "id": "a/nothing"}}, {"add": {"part": "film", "id": "../x"}}):
            with self.assertRaises(ReelError):
                server.paid_change(bad)
        self.assertEqual(keys.get("fal"), self.key)

    def test_paid_work_runs_beside_the_card_and_waits_for_its_pictures(self):
        name = self.film(picture="man")
        project.change(name, lambda d: (d["pictures"].update(man={"words": "A man."}), d["shots"].update(b={"words": "x"})))
        line = jobs.Jobs()
        line._save = lambda: None
        drawn, first, other, here = line.add(name, "draw", "man"), line.add(name, "film", "a", pay=self.model), line.add(name, "film", "b", pay=self.model), line.add(name, "film", "b")
        self.assertIs(line._next("paid"), other)
        self.assertIs(line._next("card"), drawn)
        drawn["state"] = "done"
        self.assertIs(line._next("paid"), first)
        self.assertIs(line._next("card"), here)
        self.assertIs(line.add(name, "film", "b", pay=self.model), other)
        other["state"] = "working"
        self.assertIs(line.add(name, "film", "b", pay=self.model), other)          # not bought twice while it is being made
        line.paused = True
        self.assertIsNone(line._next("paid"))


class Posting(unittest.TestCase):
    """The calendar's times, the reminder, and handing a video over exactly once. Nothing here goes online."""

    def setUp(self):
        from datetime import datetime, timedelta

        from tests import fake_post
        box = Path(tempfile.mkdtemp())
        self.fake, self.key, self.told = fake_post.Service(), fake_post.KEY, []
        self.patches = [unittest.mock.patch.multiple(planner, SAVED=box / "p.json", FILMS=box / "posts"), unittest.mock.patch.object(keys, "PLACE", box / "k.json"), unittest.mock.patch.object(config, "HOME", box),
                        unittest.mock.patch.multiple(post, SITE=self.fake.url, tell=lambda *a: self.told.append(a))]
        for p in self.patches:
            p.start()
        self.addCleanup(self.close)
        self.name = project.create(f"goes out {time.time_ns()}")
        made = project.next_file(self.name, "cut", "reel", ".mp4")
        made.parent.mkdir(parents=True, exist_ok=True)
        made.write_bytes(_clip())
        keys.put("post", self.key)
        channel = planner.set_channel({"name": "Mine", "tags": "#film", "profile": "me", "slots": [{"at": "18:00", "days": [0, 1, 2, 3, 4, 5, 6]}]})["channels"][0]
        self.channel, self.soon = channel["id"], (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT18:00")
        d = planner.set_post({"title": "One", "reel": self.name, "stage": "ready", "date": self.soon, "out": {k: {"use": k in ("youtube", "tiktok"), "title": "A title", "text": f"Words for {k} é"} for k in planner.PLACES}})
        self.id = d["id"]

    def close(self):
        for p in self.patches:
            p.stop()
        self.fake.close()

    def one(self) -> dict:
        return next(p for p in planner.load()["posts"] if p["id"] == self.id)

    def state(self, wanted: str) -> dict:
        for _ in range(600):
            if self.one()["auto"].get("state") == wanted:
                return self.one()["auto"]
            time.sleep(.05)
        self.fail(f"{self.one()['auto']} is not {wanted}")

    def hand(self, now=False):
        return post.go(post.look(self.id, now)["code"])

    def test_free_times(self):
        from datetime import datetime
        data = planner.load()
        monday = datetime(2026, 12, 28, 12)
        planner.set_channel({"id": self.channel, "name": "Mine", "slots": [{"at": "18:00", "days": [0]}, {"at": "09:00", "days": [2]}]})
        data = planner.load()
        self.assertEqual(planner.next_free(data, self.channel, monday), "2026-12-28T18:00")
        data["posts"][0]["date"] = "2026-12-28T18:00"
        self.assertEqual(planner.next_free(data, self.channel, monday), "2026-12-30T09:00")
        self.assertEqual(planner.next_free({"channels": [{"id": "x"}], "posts": []}, "x"), "")
        for title in ("Two", "Three"):
            planner.set_post({"title": title, "stage": "ready"})
        d = planner.fill()
        self.assertEqual(d["given"], 2)
        dates = [p["date"] for p in d["posts"]]
        self.assertEqual(len(set(dates)), 3)
        self.assertLess(dates[1], dates[2])
        with self.assertRaises(ReelError):
            planner.set_channel({"name": "x", "slots": [{"at": "25:00", "days": [1]}]})

    def test_handed_over_once_and_exactly_as_shown(self):
        q = post.look(self.id)
        self.assertEqual([(p["id"], p["account"], p["text"]) for p in q["places"]], [("youtube", "@mine", "Words for youtube é\n\n#film"), ("tiktok", "@mine", "Words for tiktok é\n\n#film")])
        self.assertEqual(self.fake.sent, [])          # showing it sends nothing
        post.go(q["code"])
        auto = self.state("waiting")
        with self.assertRaises(ReelError):
            post.go(q["code"])
        with self.assertRaises(ReelError):
            post.look(self.id)
        sent = self.fake.sent[0]
        self.assertEqual((len(self.fake.sent), sent["places"], sent["user"], sent["video"]), (1, ["youtube", "tiktok"], "me", _clip()))
        self.assertEqual((sent["youtube_title"], sent["youtube_description"], sent["tiktok_title"], sent["is_ai_generated"]), ("A title", "Words for youtube é\n\n#film", "Words for tiktok é\n\n#film", "true"))
        from datetime import datetime
        self.assertEqual(datetime.fromisoformat(sent["scheduled_date"].replace("Z", "+00:00")).timestamp(), datetime.fromisoformat(self.soon).timestamp())
        for change in ({"date": "2027-01-01T10:00"}, {"reel": ""}, {"remove": True}, {"out": {"tiktok": {"use": True, "text": "other"}}}):
            with self.assertRaises(ReelError, msg=str(change)):
                planner.set_post({"id": self.id, **change})
        planner.set_post({"id": self.id, "notes": "a note is fine"})
        post.back(self.id)
        self.assertEqual((self.fake.waiting, self.one()["auto"]), ({}, {}))
        planner.set_post({"id": self.id, "date": "2027-01-01T10:00"})
        self.assertEqual(auto["job"], "job1")

    def test_a_yes_counts_only_for_what_was_shown(self):
        q = post.look(self.id)
        planner.set_post({"id": self.id, "date": self.soon[:-5] + "19:00"})
        with self.assertRaisesRegex(ReelError, "changed"):
            post.go(q["code"])
        self.assertEqual(self.fake.sent, [])

    def test_a_lost_answer_never_sends_twice(self):
        self.fake.lose = True
        self.hand()
        self.state("unsure")
        with self.assertRaises(ReelError):
            post.look(self.id)
        post.check()
        self.assertEqual(self.state("waiting")["job"], "job1")
        self.assertEqual(len(self.fake.sent), 1)

    def test_one_that_never_arrived_can_go_again(self):
        self.fake.lose = True
        self.hand()
        self.state("unsure")
        self.fake.waiting.clear()
        post.check()
        self.state("unsure")          # too early to say
        self.assertEqual(post.let_go(self.id)["posts"][0]["auto"], {})          # the person looked, and the service agrees
        self.hand()
        self.state("unsure")
        with self.assertRaisesRegex(ReelError, "does have it"):          # it waits for its hour, so nobody can see it on the platforms
            post.let_go(self.id)
        self.assertEqual(self.state("waiting")["job"], "job2")
        with self.assertRaises(ReelError):
            post.let_go(self.id)
        post.back(self.id)
        self.hand()
        self.state("unsure")
        self.fake.waiting.clear()
        planner.mark(self.id, auto={**self.one()["auto"], "at": time.time() - 3000})
        post.check()
        self.state("failed")
        self.fake.lose = False
        self.hand()
        self.state("waiting")

    def test_how_it_went(self):
        self.hand(now=True)
        auto = self.state("waiting")
        self.assertEqual(self.fake.sent[0]["async_upload"], "true")
        self.fake.status[auto["run"]] = {"status": "completed", "results": [{"platform": "youtube", "success": True, "post_url": "https://youtu.be/x"}, {"platform": "tiktok", "success": False, "message": "Too long"}]}
        post.check()
        p = self.one()
        self.assertEqual((p["auto"]["state"], p["auto"]["wrong"], p["out"]["youtube"]["done"], p["out"]["youtube"]["url"], p["out"]["tiktok"]["done"], p["stage"]), ("failed", {"tiktok": "Too long"}, True, "https://youtu.be/x", False, "ready"))
        old = {k: {"use": k in ("youtube", "tiktok"), "title": "A title", "text": f"Words for {k} é", "done": False, "url": ""} for k in planner.PLACES}
        planner.set_post({"id": self.id, "stage": "ready", "notes": "typed in a window that was open all the time", "out": old})
        self.assertEqual((self.one()["out"]["youtube"]["done"], self.one()["out"]["youtube"]["url"]), (True, "https://youtu.be/x"))
        self.assertEqual([x["id"] for x in post.look(self.id, True)["places"]], ["tiktok"])          # only what is missing goes again
        self.hand(now=True)
        self.fake.status[self.state("waiting")["run"]] = {"status": "completed", "results": [{"platform": "tiktok", "success": True, "post_url": "javascript:alert(1)"}]}
        post.check()
        self.assertEqual((self.one()["stage"], self.one()["auto"]["state"], self.one()["out"]["tiktok"]["url"]), ("posted", "posted", ""))
        self.assertEqual(len(self.told), 2)

    def test_its_hour_passed_while_nobody_knew(self):
        self.fake.lose = True
        self.hand()
        self.state("unsure")
        self.fake.waiting.clear()
        planner.mark(self.id, date="2026-01-01T10:00", auto={**self.one()["auto"], "at": 1})
        post.check()
        self.assertIn("Look at the platforms", self.state("unsure")["note"])          # never called "not arrived": it may be online

    def test_everything_that_is_sent_was_shown(self):
        planner.set_post({"id": self.id, "title": "SECRET working name", "out": {k: {"use": k in ("tiktok", "instagram")} for k in planner.PLACES}})
        self.fake.places["instagram"] = {"handle": "@mine"}
        planner.set_channel({"id": self.channel, "name": "Mine", "profile": "me"})
        self.assertEqual({p["text"] for p in post.look(self.id)["places"]}, {""})
        self.hand()
        self.state("waiting")
        self.assertNotIn("SECRET", str({k: v for k, v in self.fake.sent[0].items() if k != "video"}))
        post.back(self.id)
        self.fake.places["facebook"] = {"display_name": "Mine"}
        planner.set_post({"id": self.id, "out": {k: {"use": k in ("youtube", "tiktok", "facebook"), "title": "Shown"} for k in planner.PLACES}})
        self.assertEqual([(p["title"], p["text"]) for p in post.look(self.id)["places"]], [("Shown", "Shown"), ("", "Shown"), ("Shown", "Shown")])

    def test_what_is_missing_is_said_in_plain_words(self):
        for change, says in (({"date": "2026-01-01T10:00"}, "over or too close"), ({"date": ""}, "day and a time"), ({"date": self.soon, "out": {"instagram": {"use": True}, **{k: {"use": False} for k in ("youtube", "tiktok", "facebook")}}}, "Instagram is not connected"),
                             ({"out": {"facebook": {"use": True}, **{k: {"use": False} for k in ("youtube", "tiktok", "instagram")}}}, "sign in again"), ({"out": {"tiktok": {"use": True, "text": "x" * 2300}, **{k: {"use": False} for k in ("youtube", "facebook", "instagram")}}}, "too long")):
            planner.set_post({"id": self.id, **change})
            with self.assertRaisesRegex(ReelError, says):
                post.look(self.id)
        planner.set_post({"id": self.id, "out": {"tiktok": {"use": True}, **{k: {"use": False} for k in ("youtube", "facebook", "instagram")}}})
        self.fake.refuse = (403, "TikTok is not in the free plan")
        self.hand()
        self.assertIn("TikTok is not in the free plan", self.state("failed")["note"])
        with self.assertRaisesRegex(ReelError, "refused the key"):
            post.connect("wrong-key-0123456789abcdef")
        self.assertEqual(keys.get("post"), self.key)          # a wrong one does not push out the good one

    def test_the_reminder_comes_back_until_it_is_out(self):
        from datetime import datetime, timedelta
        at = datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=2)
        planner.set_post({"id": self.id, "date": at.strftime("%Y-%m-%dT%H:%M")})
        with unittest.mock.patch.object(config, "load", lambda: {"remind": False}):
            post.remind()
        self.assertEqual(self.told, [])
        for _ in range(2):
            post.remind()
        self.assertEqual(len(self.told), 1)
        self.assertIn("Time to post: One", self.told[0][0])
        rings = lambda minutes: [r for _, r in post.due(planner.load(), at + timedelta(minutes=minutes))]
        self.assertEqual([rings(m) for m in (14, 16, 300, 60 * 25)], [[], [3], [6], []])
        planner.mark(self.id, told=self.one()["date"])          # from the version that rang once
        self.assertEqual([rings(m) for m in (1, 16)], [[], [3]])
        planner.set_post({"id": self.id, "reel": ""})          # no film yet: said once, not six times
        self.assertEqual(rings(16), [])
        planner.set_post({"id": self.id, "stage": "posted", "reel": self.name})
        self.assertEqual(rings(16), [])

    def test_a_missed_post_moves_the_series_along(self):
        from datetime import datetime, timedelta
        now = datetime.now()
        day = lambda n, at="18:00": f"{(now + timedelta(days=n)).date().isoformat()}T{at}"
        with self.assertRaisesRegex(ReelError, "Nothing is late"):
            planner.slide(self.channel)
        planner.set_post({"id": self.id, "date": day(-1)})
        for title, date in (("Two", day(1)), ("Three", day(2)), ("All of it", day(3, "12:00"))):
            planner.set_post({"title": title, "channel": self.channel, "stage": "ready", "date": date})
        before = planner.load()
        moves = planner.slide(self.channel, True)["moves"]
        self.assertEqual(planner.load(), before)          # only looked
        planner.slide(self.channel)
        after = {p["title"]: p["date"] for p in planner.load()["posts"]}
        self.assertEqual({m["title"]: m["to"] for m in moves}, {t: d for t, d in after.items() if d != next(p["date"] for p in before["posts"] if p["title"] == t)})
        first = next(n for n in (0, 1) if day(n) > now.strftime("%Y-%m-%dT%H:%M"))
        self.assertEqual([after["One"], after["Two"], after["Three"]], [day(first), day(first + 1), day(first + 2)])
        self.assertEqual(sorted(after, key=after.get)[:3], ["One", "Two", "Three"])
        self.assertGreater(after["All of it"], now.strftime("%Y-%m-%dT%H:%M"))

    def test_a_video_from_elsewhere(self):
        raw = Path(tempfile.mkdtemp()) / "in.mp4"
        raw.write_bytes(_clip())
        planner.bring(self.id, raw, "My clip.mp4")
        p = self.one()
        self.assertEqual((p["reel"], planner.video(p).read_bytes()), ("", _clip()))
        bad = Path(tempfile.mkdtemp()) / "in.mp4"
        bad.write_text("no film")
        with self.assertRaises(ReelError):
            planner.bring(self.id, bad, "x.mp4")
        planner.set_post({"id": self.id, "remove": True})
        self.assertEqual((list(planner.FILMS.iterdir()), len(list((config.HOME / "removed").iterdir()))), ([], 1))

    def test_the_command_prepares_and_never_posts(self):
        import contextlib
        import io

        from reel import __main__ as command

        def ask(path, data=None, method=None):
            self.assertEqual(path, "/api/plan")          # nothing else is asked, so nothing can go online
            return server.plan_view(planner.load() if data is None else planner.set_post(data["post"]))

        def run(*words):
            with contextlib.redirect_stdout(io.StringIO()) as out, unittest.mock.patch.multiple(command, ask=ask, up=lambda: None):
                command.main(["plan", *words])
            return json.loads(out.getvalue())
        self.assertEqual(run()["posts"][0]["out"]["tiktok"]["text"], "Words for tiktok é")
        wish = Path(tempfile.mkdtemp()) / "w.json"
        wish.write_text(json.dumps({"reel": self.name, "channel": "Mine", "date": "next", "out": {"tiktok": {"text": "One"}, "facebook": {"use": False}}}), encoding="utf-8")
        made = run("put", str(wish))
        self.assertEqual((made["post"]["stage"], made["post"]["out"]["tiktok"], "facebook" in made["post"]["out"]), ("ready", {"text": "One"}, False))
        self.assertTrue(made["post"]["date"].endswith("T18:00"))
        wish.write_text(json.dumps({"id": made["id"], "out": {"youtube": {"title": "New"}}}), encoding="utf-8")
        self.assertEqual({k: v for k, v in run("put", str(wish))["post"]["out"].items() if k in ("youtube", "tiktok")}, {"youtube": {"title": "New"}, "tiktok": {"text": "One"}})

    def test_the_phone_calendar(self):
        planner.set_post({"id": self.id, "title": "Hello, world; a \\ and ü" * 5})
        text = planner.as_calendar()
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
        whole = text.replace("\r\n ", "")
        planner.set_post({"id": self.id, "title": "x\rATTACH:http://evil.example"})
        self.assertFalse(any(line.startswith("ATTACH") for line in __import__("re").split(r"[\r\n]+", planner.as_calendar())))
        self.assertEqual((whole.count("BEGIN:VEVENT"), whole.count("BEGIN:VALARM")), (1, 1))
        self.assertIn("Hello\\, world\\; a \\\\ and ü", whole)


class Yes(unittest.IsolatedAsyncioTestCase):
    """Nobody's money is spent before they saw the price."""
    setUp, tearDown, film = Money.setUp, Money.tearDown, Money.film

    async def test_the_price_comes_first(self):
        from aiohttp.test_utils import TestClient, TestServer
        keys.put("fal", self.key)
        config.save(paid={"with": {"film": self.model}})
        name, client, h = self.film("asks"), TestClient(TestServer(server.build())), {"X-Reel": "1"}
        await client.start_server()
        try:
            with unittest.mock.patch.object(server.line, "add", return_value={"id": "x"}) as add:
                at = f"/api/reels/{name}/work"
                d = await (await client.post(at, json={"kind": "film", "items": ["a"]}, headers=h)).json()
                self.assertEqual((d["jobs"], d["ask"]["cost"], d["ask"]["count"]), ([], .5, 1))
                d = await (await client.post(at, json={"kind": "film", "items": ["a"]}, headers={**h, "X-Reel-Who": "claude"})).json()          # Claude cannot say yes for the person
                self.assertNotIn("code", d["ask"])
                asked = (await (await client.get("/api")).json())["asks"][name]["code"]
                self.assertEqual((await client.post(at, json={"kind": "film", "items": ["a"], "pay": asked}, headers={**h, "X-Reel-Who": "claude"})).status, 400)
                self.assertIn(name, (await (await client.get("/api")).json())["asks"])
                self.assertFalse(add.called)
                with unittest.mock.patch.object(share, "ours", return_value=False), unittest.mock.patch.object(share, "allowed", return_value=True), unittest.mock.patch.object(config, "load", (lambda real: lambda: {**real(), "share": True})(config.load)):
                    self.assertEqual((await client.post(at, json={"kind": "film", "items": ["a"], "pay": asked}, headers=h)).status, 400)
                    self.assertEqual((await client.post(at, json={"kind": "film", "items": ["a"]}, headers=h)).status, 400)
                    self.assertEqual((await client.get("/api/paid")).status, 403)
                    self.assertEqual((await client.post("/api/rent", json={}, headers=h)).status, 403)
                self.assertFalse(add.called)
                await client.post(at, json={"kind": "film", "items": ["a"], "with": "here"}, headers=h)
                self.assertEqual(add.call_args.kwargs["pay"], "")
                for wrong in (True, "nonsense"):
                    self.assertEqual((await client.post(at, json={"kind": "film", "items": ["a"], "pay": wrong}, headers=h)).status, 400)
                dear = paid.MODELS["film"][2]["id"]
                code = (await (await client.post(at, json={"kind": "film", "items": ["a", "a"], "with": dear}, headers=h)).json())["ask"]["code"]
                project.change(name, lambda d: d["shots"].update(more={"words": "x"}))          # what comes later is not part of the yes
                before = add.call_count
                self.assertEqual((await client.post(at, json={"kind": "film", "pay": code}, headers=h)).status, 200)
                self.assertEqual((add.call_count - before, add.call_args.args[2], add.call_args.kwargs["pay"], add.call_args.kwargs["most"]), (1, "a", dear, .5))
                self.assertEqual((await client.post(at, json={"kind": "film", "pay": code}, headers=h)).status, 400)          # and it counts once
                server.paid_change({"claude": True})
                await client.post(at, json={"kind": "film", "items": ["a"]}, headers={**h, "X-Reel-Who": "claude"})
                self.assertEqual((add.call_count, add.call_args.kwargs["most"]), (3, .5))
            said = await (await client.get("/api/paid")).text() + await (await client.get("/api")).text() + await (await client.get("/api/settings")).text()
            self.assertNotIn(self.key, said)
        finally:
            await client.close()
            server.asks.clear()


class Rented(unittest.TestCase):
    """An engine on another computer."""

    def setUp(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        self.want, self.seen, box = "", [], Path(tempfile.mkdtemp())
        case = self

        class There(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                case.seen.append(self.headers.get("Authorization", ""))
                ok = case.want in ("", self.headers.get("Authorization", ""))
                raw = json.dumps({"system": {}, "devices": [{"name": "cuda:0 NVIDIA GeForce RTX 4090 : native", "vram_total": 25757220864}]} if "stats" in self.path else {}).encode() if ok else b"no"
                self.send_response(200 if ok else 401)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        self.there = ThreadingHTTPServer(("127.0.0.1", 0), There)
        threading.Thread(target=self.there.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.there.server_port}"
        self.patches = [unittest.mock.patch.object(keys, "PLACE", box / "k.json"), unittest.mock.patch.object(config, "CONFIG", box / "c.json"), unittest.mock.patch.dict("os.environ")]
        [p.start() for p in self.patches]
        import os
        os.environ.pop("REEL_ENGINE_URL", None)

    def tearDown(self):
        [p.stop() for p in self.patches]
        self.there.shutdown()
        self.there.server_close()

    def test_both_kinds_of_password(self):
        import base64
        self.assertEqual(engine.connect(self.url, "")["card"], "NVIDIA GeForce RTX 4090")
        for self.want in ("Basic " + base64.b64encode(b"reel:secret").decode(), "Bearer secret"):
            with self.assertRaisesRegex(ReelError, "wants a password"):
                engine.connect(self.url, "")
            with self.assertRaisesRegex(ReelError, "not right"):
                engine.connect(self.url, "wrong")
            self.assertEqual(engine.connect(self.url, "secret")["gb"], 24)
            self.assertTrue(engine.alive())
            self.assertNotIn("secret", config.CONFIG.read_text())
        self.seen.clear()
        config.save(engine_url=self.url.replace("127.0.0.1", "localhost"))          # another address: the password does not go there
        engine.alive()
        self.assertEqual(self.seen, [""])

    def test_no_password_over_an_open_line_and_no_engine_of_ours_for_a_far_one(self):
        for open_ in ("http://pod.example.com", "http://10.attacker.com"):
            with self.assertRaisesRegex(ReelError, "https"):
                engine.connect(open_, "secret")
        for odd in ({"devices": "x"}, {"devices": [3]}, {"devices": [{"vram_total": "a"}]}):
            self.assertFalse(engine.state(odd)["answers"])
        config.save(engine_url="https://pod.example.com")
        with unittest.mock.patch.object(engine, "alive", return_value=False), unittest.mock.patch.object(engine.subprocess, "Popen") as ours, self.assertRaisesRegex(ReelError, "other computer"):
            engine.start()
        self.assertFalse(ours.called)

    def test_the_command_that_gets_a_machine_ready(self):
        import hashlib
        import shutil
        import subprocess
        bash = shutil.which("bash") if not sys.platform.startswith("win") else next((p for p in ("C:/Program Files/Git/bin/bash.exe",) if Path(p).exists()), None)
        if bash is None:
            self.skipTest("no bash here")
        full = rent.script()
        for part in ("film", "pictures", "music"):
            for f in models.SETS[part][rent.BEST[part]]["files"]:
                self.assertIn(models.FILES[f][3], full)
        box = Path(tempfile.mkdtemp())
        (box / "shop").mkdir()
        (box / "ComfyUI").mkdir()
        (box / "ComfyUI" / "main.py").write_text("")
        (box / "ComfyUI" / "comfyui_version.py").write_text(f'__version__ = "{models.COMFY.lstrip("v")}"\n')
        good, bad = b"a model" * 999, b"broken" * 999
        (box / "shop" / "a.safetensors").write_bytes(good)
        (box / "shop" / "b.safetensors").write_bytes(bad)
        at = (box / "shop").as_uri()
        run = lambda files: subprocess.run([bash, "-s"], input=rent.script(files=files).encode(), capture_output=True, timeout=60, env={**__import__("os").environ, "COMFY_HOME": (box / "ComfyUI").as_posix()})          # noqa: E731
        whole = ("vae", at + "/a.safetensors", len(good), hashlib.sha256(good).hexdigest())
        done = run([whole])
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((box / "ComfyUI/models/vae/a.safetensors").read_bytes(), good)
        self.assertNotIn(b"Getting", run([whole]).stdout)          # again: nothing is fetched twice
        done = run([whole, ("vae", at + "/b.safetensors", len(bad), "0" * 64)])
        self.assertEqual(done.returncode, 1)
        self.assertFalse((box / "ComfyUI/models/vae/b.safetensors").exists())


class Frames(unittest.TestCase):
    def test_a_busy_computer_gets_fewer_helpers(self):
        self.assertTrue(0 <= computer.busy() <= 1)
        with unittest.mock.patch.object(edit.os, "cpu_count", lambda: 16), unittest.mock.patch.object(computer, "free_memory", lambda: 20):
            for load, count in ((.2, 4), (.9, 2)):
                with unittest.mock.patch.object(computer, "busy", lambda load=load: load):
                    self.assertEqual(edit.helpers(1080 * 1920), count)

    def test_the_quick_way_gives_the_same_picture(self):
        rng = np.random.default_rng(3)
        f = cv2.GaussianBlur(rng.integers(0, 255, (608, 1080, 3), np.uint8), (0, 0), 3)
        f = cv2.normalize(f, None, 0, 255, cv2.NORM_MINMAX)
        for z, x, y, W, H in ((1.157, 300.37, 40.61, 1080, 1920), (1, 0, 0, 1080, 1920), (1, 738, 0, 1080, 1920), (2.5, 838.9, 364.8, 1080, 1920), (1, 0, 0, 1920, 1080)):
            ch = 608 / z
            cw = min(ch * W / H, 1080 / z)
            ch = cw * H / W
            x, y = min(x, 1080 - cw), min(y, 608 - ch)
            want = cv2.warpAffine(f, np.float32([[W / cw, 0, -x * W / cw], [0, H / ch, -y * H / ch]]), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            got = edit.box(f, x, y, W / cw, H / ch, W, H)
            self.assertEqual(got.shape, want.shape)
            self.assertLess(np.abs(got[20:-20, 20:-20].astype(int) - want[20:-20, 20:-20]).mean(), 3, (z, x, y))


class LongVideos(unittest.TestCase):
    """Shorts from a long video, and the frame that follows whoever talks."""

    @classmethod
    def setUpClass(cls):
        """Two people side by side in a wide picture. Drawn faces, so nobody real is in the tests; the finder of faces is replaced by where they are."""
        cls.box = Path(tempfile.mkdtemp())
        cls.video = cls.box / "My talk_1.mp4"
        import subprocess

        import imageio_ffmpeg
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=70", "-f", "lavfi", "-i", "sine=frequency=200:duration=70", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(cls.video)], check=True)

    def setUp(self):
        place = unittest.mock.patch.object(long, "PLACE", Path(tempfile.mkdtemp()) / "long")
        place.start()
        self.addCleanup(place.stop)

    @staticmethod
    def seen(turns, seconds=10, gap=.5):
        """`turns` says who talks in each stretch: 0 left, 1 right, -1 nobody."""
        out = []
        for i in range(len(turns) * seconds * follow.LOOKS):
            now = turns[i // (seconds * follow.LOOKS)]
            out.append({"t": i / follow.LOOKS, "cut": False, "faces": [{"x": .25 + k * gap, "y": .4, "w": .06, "h": .14, "mouth_moves": .09 if now == k else .03, "head_moves": .04} for k in (0, 1)]})
        return out

    def test_the_one_who_talks_is_shown(self):
        s = self.seen([0, 1, -1, 0])
        them = follow.people(s)
        self.assertEqual(len(them), 2)
        shown = follow.who(s, them)
        left = next(k for k, p in enumerate(them) if p["x"] < .5)
        at = lambda t: shown[int(t * follow.LOOKS)] == left          # noqa: E731
        self.assertEqual([at(5), at(14), at(25), at(36)], [True, False, False, True])          # when nobody talks, nothing jumps

    def test_the_frame_rests_and_jumps(self):
        s = self.seen([0, 1])
        them = follow.people(s)
        keys = follow.path_of(s, follow.who(s, them), them, .316, 1080)
        self.assertEqual(len(keys), 3)          # begins on the left, stays until the change, is on the right a moment later
        self.assertAlmostEqual(keys[0][2], .25, places=2)
        self.assertAlmostEqual(keys[2][2], .75, places=2)
        self.assertLess(keys[2][0] - keys[1][0], .05)
        self.assertEqual([k[0] for k in keys], sorted(k[0] for k in keys))
        part = follow.between(keys, 1, 5)
        self.assertEqual(len(part), 1)          # nothing moves in this clip, so one key is enough

    def test_two_who_sit_close_are_shown_together(self):
        s = self.seen([0, 1], gap=.1)
        them = follow.people(s)
        keys = follow.path_of(s, follow.who(s, them), them, .316, 1080)
        self.assertEqual(len(keys), 1)
        self.assertAlmostEqual(keys[0][2], .30, places=2)

    def test_without_a_face_the_whole_picture_is_shown(self):
        clips = [{"shot": "a", "in": 0, "out": 3, "zoom": [1.1, 1.1]}]
        self.assertEqual(follow.clips(self.video, clips, (1080, 1920)), 0)
        self.assertEqual((clips[0]["fit"], "zoom" in clips[0]), ("whole", False))

    def test_only_clips_that_asked_are_changed(self):
        name = project.create("follow me")
        take(name, "a", 3)

        def plan(d):
            d["shots"] = {"a": {"own": True, "words": "x"}}
            d["edit"]["clips"] = [{"shot": "a", "in": 0, "out": 1, "follow": True, "volume": .5}, {"shot": "a", "in": 1, "out": 2}]
        project.change(name, plan)

        def move(path, clips, shape, stopped):
            clips[0]["keys"] = [[0, 1.2, .3, .4, 0]]
            return 1
        with unittest.mock.patch.object(follow, "clips", move):
            self.assertEqual(edit.follow_wanted(name), {"clips": 1, "faces": 1})
        a, b = project.load(name)["edit"]["clips"]
        self.assertEqual((a["keys"][0][1], a["volume"], "follow" in a, "keys" in b), (1.2, .5, False, False))

    TEXT = ("Welcome back to the show everybody. So we had a good week. Why did nobody tell me the biggest mistake cost me 9000 dollars? I signed it without reading. "
            "My brother laughed for an hour. Never sign on a Friday. And then we went home. It was fine.")

    def heard(self):
        words, t = [], 1.0
        for w in self.TEXT.split():
            words.append([w, round(t, 2), round(t + .8, 2)])
            t += .9
        return words

    def ready(self):
        d = long.add(self.video, self.video.name)
        return long.change(d["id"], lambda d: d.update(words=self.heard(), heard=d["seconds"], loud=[100] * 140))

    def test_what_can_come_in(self):
        d = long.add(self.video, self.video.name)
        self.assertEqual((d["title"], d["w"], d["h"], round(d["seconds"])), ("My talk 1", 640, 360, 70))
        self.assertTrue(self.video.exists())          # it stays where it was
        for bad in ("x.txt", "short.mp4"):
            path = self.box / bad
            path.write_bytes(b"nothing")
            with self.assertRaises(ReelError):
                long.add(path, bad)
        for bad in ("../x", "zz", "0" * 8):
            with self.assertRaises(ReelError):
                long.load(bad)
        long.remove(d["id"])
        self.assertTrue(self.video.exists())
        self.assertEqual(long.names(), [])

    def test_the_best_moment_opens_on_the_question(self):
        d = self.ready()
        s = long.sentences(d)
        self.assertEqual(len(s), 8)
        best = long.best(d, "short", 1)[0]
        self.assertTrue(s[best["from"] - 1]["text"].startswith("Why did nobody"))
        self.assertIn("question", best["why"])
        everything = long.best(d, "short", 9)
        spans = sorted((m["from"], m["to"]) for m in everything)
        self.assertTrue(all(a[1] < b[0] for a, b in zip(spans, spans[1:])))

    def test_choices_from_outside_are_checked(self):
        d = self.ready()
        got = long.checked(d, [{"from": 3, "to": 5, "title": "A" * 200, "why": 5}, {"from": 5, "to": 3}, {"from": 0, "to": 2}, {"from": 1, "to": 99}, {"to": 1}, "x", None])
        self.assertEqual([(m["from"], m["to"]) for m in got], [(3, 5)])
        self.assertLess(len(got[0]["title"]), 62)
        self.assertEqual(long.checked(d, "no"), [])

    def test_a_long_video_is_heard_in_parts_and_goes_on_after_a_stop(self):
        from types import SimpleNamespace as N
        d, asked = long.add(self.video, self.video.name), []

        class Ear:
            def transcribe(self, x, **how):
                asked.append(round(len(x) / 16000))
                return iter([N(end=2, words=[N(word=" Hello", start=.5, end=1), N(word=" there.", start=1, end=1.5)])]), None
        with unittest.mock.patch.object(long, "PART", 30), unittest.mock.patch.object(hear, "_model", lambda: Ear()), unittest.mock.patch.object(hear, "here", lambda: True):
            with self.assertRaises(ReelError):
                long.listen(d["id"], stopped=lambda: len(asked) > 1)
            half = long.load(d["id"])
            self.assertTrue(8 < half["heard"] < 31)
            long.listen(d["id"])
        whole = long.load(d["id"])
        self.assertEqual(whole["heard"], whole["seconds"])
        starts = [w[1] for w in whole["words"]]
        self.assertEqual(starts, sorted(starts))
        self.assertLessEqual(max(asked), 30)

    def test_a_moment_becomes_a_reel(self):
        d = self.ready()
        d = long.change(d["id"], lambda d: d.update(moments=long._with_ids([{"from": 3, "to": 6, "title": "The 9000 dollar mistake", "why": ""}], d), headline=True))
        name = long.make(d["id"], d["moments"][0]["id"])
        plan = project.load(name)
        self.assertEqual((name, plan["title"]), ("the-9000-dollar-mistake", "The 9000 dollar mistake"))
        self.assertEqual(plan["edit"]["clips"][0]["captions"][0][0].split()[0], "Why")
        self.assertIn("9000", plan["edit"]["layers"][0]["text"])
        self.assertAlmostEqual(edit.seconds_of(project.tries(name, "takes", "talk")[0]), 26, delta=3)
        self.assertFalse(project.problems(name, plan))
        self.assertEqual(long.view(d["id"])["moments"][0]["reel"], name)
        self.assertGreater(edit.render(name, draft=True).stat().st_size, 10000)

    def test_a_cut_stops_in_the_middle_of_a_long_clip(self):
        name = project.create("long clip")
        project.next_file(name, "takes", "a", ".mp4").write_bytes(self.video.read_bytes())

        def plan(d):
            d["shots"], d["edit"]["clips"] = {"a": {"own": True, "words": "x"}}, [{"shot": "a", "in": 0, "out": 65}]
        project.change(name, plan)
        part = project.folder(name) / "cut" / "_parts" / "001.mp4"
        with self.assertRaises(ReelError):
            edit.render(name, stopped=part.exists)          # as soon as the clip has begun
        self.assertLess(edit.seconds_of(part), 30)          # it is 65 seconds long and was left in the middle
        self.assertEqual(project.tries(name, "cut", "reel"), [])

    def test_a_long_stretch_is_divided_between_sentences(self):
        said = [["one", 0, 9], ["two", 9.2, 20], ["three", 20.4, 29]]
        got = long.divided([{"shot": "talk", "in": 0, "out": 30, "captions": said}], [9.1, 20.2, 28])
        self.assertEqual([(c["in"], c["out"], c["captions"][0][0], "zoom" in c) for c in got], [(0, 9.1, "one", False), (9.1, 20.2, "two", True), (20.2, 30, "three", False)])
        self.assertEqual(len(long.divided([{"shot": "talk", "in": 0, "out": 30}], [])), 1)

    def test_claude_only_gets_the_words(self):
        d, seen = self.ready(), {}

        class Process:
            def __init__(self, command, **how):
                seen.update(command=command, env=how["env"])

            def communicate(self, text=None, timeout=None):
                seen["text"] = text
                return json.dumps({"type": "result", "total_cost_usd": .02, "structured_output": {"moments": [{"from": 3, "to": 5, "title": "Read it first", "why": "A story"}, {"from": 7, "to": 900, "title": "x", "why": "x"}]}}), ""
        with unittest.mock.patch.object(long.subprocess, "Popen", Process), unittest.mock.patch.object(director, "who", lambda *a: {"here": True, "ready": True, "pays": "plan"}), unittest.mock.patch.object(director, "program", lambda: "claude"):
            got = long.ask_claude(d["id"])
        self.assertEqual([(m["title"], m["from"], m["to"]) for m in got["moments"]], [("Read it first", 3, 5)])
        self.assertEqual((got["by"], got["cost"]), ("claude", .02))
        self.assertEqual(seen["command"][seen["command"].index("--tools") + 1], "")
        self.assertIn("3 [", seen["text"])
        self.assertNotIn("FAL_KEY", seen["env"])


class Page(unittest.TestCase):
    def test_no_name_is_given_twice(self):
        """The scripts of the page share one room: a name made twice stops the whole second file."""
        import re
        web, names = Path(edit.__file__).parent / "web", {}
        for script in re.findall(r"/web/(\w+\.js)", (web / "index.html").read_text(encoding="utf-8")):
            for line in (web / script).read_text(encoding="utf-8").splitlines():
                found = re.match(r"(?:async )?function\*? (\w+)|(?:const|let) (\w+)", line)
                if found:
                    names.setdefault(found[1] or found[2], []).append(script)
        self.assertEqual({k: v for k, v in names.items() if len(v) > 1}, {})


if __name__ == "__main__":
    unittest.main()
