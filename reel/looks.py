"""Colour filters. Each is a mix of the three colours and a curve for each, so the page can show exactly what the film will get."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

LUTS = Path(__file__).resolve().parent.parent / "luts"          # .cube files somebody brought in, for every film
LUMA = (.213, .715, .072)          # how bright red, green and blue look, as browsers count it


def _colour(s: float) -> list[list[float]]:
    return [[LUMA[j] * (1 - s) + (s if i == j else 0) for j in range(3)] for i in range(3)]


def _gamma(gamma: float, lift: float, r: float, g: float, b: float) -> list[list[float]]:
    return [[min(1.0, (lift + (1 - lift) * (n / 16) ** gamma) * gain) for n in range(17)] for gain in (r, g, b)]


STRAIGHT = [[0, 1]] * 3
# name: (title, colour mix, curves for red, green and blue from dark to light, dark corners)
LOOKS = {
    "none": ("As it is", _colour(1), STRAIGHT, 0),
    "warm": ("Warm", _colour(1), _gamma(.94, .008, 1.02, 1.0, .97), 0),
    "bright": ("Bright", _colour(1), _gamma(.84, .016, 1, 1, 1), 0),
    "cold": ("Cold", _colour(1), _gamma(.95, .008, .97, 1.0, 1.04), 0),
    "cinema": ("Cinema", _colour(1.1), [[0, .19, .53, .83, 1], [.02, .24, .5, .77, .97], [.09, .3, .5, .69, .87]], .25),
    "golden": ("Golden", _colour(1.1), [[.02, .31, .6, .86, 1], [0, .26, .52, .77, .96], [0, .19, .41, .63, .83]], 0),
    "punch": ("Punch", _colour(1.35), [[0, .19, .52, .83, 1]] * 3, 0),
    "candy": ("Candy", _colour(1.3), [[.04, .31, .59, .84, 1], [0, .25, .51, .77, .98], [.08, .34, .61, .85, 1]], 0),
    "film": ("Film", _colour(.88), [[.05, .23, .5, .78, .96], [.05, .25, .51, .77, .94], [.1, .29, .5, .72, .87]], .2),
    "faded": ("Faded", _colour(.7), [[.13, .33, .55, .76, .93], [.12, .32, .54, .75, .92], [.14, .33, .54, .73, .89]], 0),
    "night": ("Night", _colour(.7), [[0, .13, .34, .57, .8], [0, .18, .42, .67, .9], [.05, .3, .57, .82, 1]], .4),
    "noir": ("Noir", _colour(0), [[0, .15, .5, .85, 1]] * 3, .45),
    "old": ("Old photo", [[.393, .769, .189], [.349, .686, .168], [.272, .534, .131]], [[.08, .3, .53, .76, .94]] * 3, .4),
}


def recipe(name: str, power: float = 1.0) -> tuple[np.ndarray, np.ndarray, float]:
    """The mix, 17 points for each curve and the corners, weaker when power is below 1."""
    _, mix, curves, corners = near(name) if name.startswith("lut:") else LOOKS.get(name, LOOKS["none"])
    line = np.linspace(0, 1, 17)
    bent = np.array([np.interp(line, np.linspace(0, 1, len(c)), c) for c in curves])
    return np.eye(3) * (1 - power) + np.array(mix) * power, line * (1 - power) + bent * power, corners * power


def tone(curves: np.ndarray, c: dict) -> np.ndarray:
    """Warmth, tint, dark parts and light parts, laid on the curves. All from -1 to 1. The page makes the same sums."""
    warm, tint, dark, light = (float(c.get(k) or 0) for k in ("warmth", "tint", "shadows", "highlights"))
    v = curves + dark * 1.1 * curves * (1 - curves) ** 2.5 + light * 1.1 * (1 - curves) * curves ** 2.5
    return np.clip(v * np.array([1 + .14 * warm + .04 * tint, 1 - .1 * tint, 1 - .16 * warm + .04 * tint])[:, None], 0, 1)


# ---- LUT files, as colourists hand them round ----
def lut_file(name: str) -> Path | None:
    path = LUTS / f"{name[4:]}.cube"
    return path if re.fullmatch(r"lut:[A-Za-z0-9_-]{1,40}", name) and path.is_file() else None


def read_cube(text: str) -> np.ndarray:
    """The table of a .cube file as [red][green][blue] -> colour, from 0 to 1."""
    from .project import ReelError
    size, rows = 0, []
    for line in text.splitlines():
        parts = line.split("#")[0].split()
        if not parts:
            continue
        if parts[0] == "LUT_3D_SIZE":
            size = int(parts[1])
        elif parts[0] == "LUT_1D_SIZE":
            raise ReelError("That is a one-dimensional LUT. Bring a 3D one, a .cube with LUT_3D_SIZE in it.")
        elif len(parts) == 3 and re.match(r"[-+.\d]", parts[0]):
            rows.append([float(v) for v in parts])
    if not 2 <= size <= 128 or len(rows) != size ** 3:
        raise ReelError("That .cube file is not complete.")
    return np.clip(np.array(rows, np.float32).reshape(size, size, size, 3).transpose(2, 1, 0, 3), 0, 1)


@lru_cache(maxsize=4)
def cube(name: str) -> np.ndarray:
    """The same table made fine enough to look colours up in directly, blue-green-red, 0 to 255."""
    from scipy.ndimage import zoom
    path = lut_file(name)
    if path is None:
        from .project import ReelError
        raise ReelError(f"The LUT {name[4:]} is not on this computer.")
    t = read_cube(path.read_text(encoding="utf-8", errors="replace"))
    fine = np.stack([zoom(t[..., k], 128 / t.shape[0], order=1, grid_mode=False, mode="nearest") for k in range(3)], -1)
    return (fine[..., ::-1] * 255).round().astype(np.uint8)


@lru_cache(maxsize=32)
def near(name: str) -> tuple:
    """The closest a browser can come to a LUT: a curve for each colour and a mix. Only the preview uses it."""
    path = lut_file(name)
    if path is None:
        return LOOKS["none"]
    t = read_cube(path.read_text(encoding="utf-8", errors="replace"))
    n = t.shape[0]
    grey = np.maximum.accumulate(np.array([t[i, i, i] for i in range(n)]), 0) + np.linspace(0, 1e-5, n)[:, None]
    line, spots = np.linspace(0, 1, n), np.linspace(0, n - 1, 6).round().astype(int)
    r, g, b = (a.ravel() for a in np.meshgrid(spots, spots, spots, indexing="ij"))
    given, wanted, mix = np.stack([line[r], line[g], line[b]], 1), t[r, g, b], []
    for k in range(3):
        back = np.interp(wanted[:, k], grey[:, k], line)
        two = np.linalg.lstsq(given[:, :2] - given[:, 2:], back - given[:, 2], rcond=None)[0]
        mix.append([float(two[0]), float(two[1]), float(1 - two.sum())])
    return name[4:].replace("_", " "), mix, [np.interp(np.linspace(0, 1, 17), line, grey[:, k]).tolist() for k in range(3)], 0


def keep_lut(title: str, text: str) -> str:
    read_cube(text)
    name = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")[:40] or "lut"
    LUTS.mkdir(exist_ok=True)
    (LUTS / f"{name}.cube").write_text(text, encoding="utf-8")
    near.cache_clear()
    cube.cache_clear()
    return "lut:" + name


@lru_cache(maxsize=8)
def _corners(W: int, H: int, strength: float) -> np.ndarray:
    y, x = np.mgrid[0:H, 0:W]
    far = np.hypot((x + .5) / W * 2 - 1, (y + .5) / H * 2 - 1) / np.sqrt(2)
    return (1 - strength * np.clip((far - .45) / .55, 0, 1)).astype(np.float32)[..., None]


def apply(c: dict) -> Callable[[np.ndarray], np.ndarray] | None:
    """What a clip's colours go through: its filter, then brightness, contrast and strength of colour. None if nothing changes."""
    name, power = c.get("look", "none" if "still" in c else "warm"), float(c.get("look_power", 1))
    bright, contrast, colour = (float(c.get(k) or 1) for k in ("bright", "contrast", "colour"))
    lut = name.startswith("lut:") and power > 0
    if (name not in LOOKS or name == "none" or power <= 0) and not lut and bright == contrast == colour == 1 and not any(c.get(k) for k in ("warmth", "tint", "shadows", "highlights", "corners")):
        return None
    mix, curves, corners = recipe("none" if lut else name, power)
    curves, corners, fine = tone(curves, c), min(1.0, corners + float(c.get("corners") or 0)), cube(name) if lut else None
    ramp = np.arange(256) / 255
    table = np.stack([np.interp(ramp, np.linspace(0, 1, 17), curves[k]) for k in (2, 1, 0)], 1)          # pictures here are blue, green, red
    table = np.clip((np.clip(table * bright, 0, 1) - .5) * contrast + .5, 0, 1)
    table = (table * 255).round().astype(np.uint8).reshape(256, 1, 3)
    first, last = (None if np.allclose(m, np.eye(3)) else np.float32(m)[::-1, ::-1].copy() for m in (mix, np.array(_colour(colour))))

    def run(f: np.ndarray) -> np.ndarray:
        if fine is not None:
            i = (f >> 1).astype(np.uint32)
            new = fine.reshape(-1, 3)[(i[..., 2] << 14) | (i[..., 1] << 7) | i[..., 0]]
            f = new if power >= 1 else cv2.addWeighted(new, power, f, 1 - power, 0)
        f = f if first is None else cv2.transform(f, first)
        f = cv2.LUT(f, table)
        f = f if last is None else cv2.transform(f, last)
        return f if not corners else (f * _corners(f.shape[1], f.shape[0], corners)).astype(np.uint8)
    return run


def for_page() -> dict:
    """The same filters in the form a browser wants."""
    out = {}
    own = [f"lut:{p.stem}" for p in sorted(LUTS.glob("*.cube"))] if LUTS.is_dir() else []
    for name, title in [*((k, v[0]) for k, v in LOOKS.items()), *((n, n[4:].replace("_", " ")) for n in own if lut_file(n))]:
        try:
            mix, curves, corners = recipe(name)
        except Exception:          # a broken file must not take the others with it
            continue
        out[name] = {"title": title, "mix": np.round(mix, 4).tolist(), "curves": np.round(curves, 4).tolist(), "corners": corners}
    return out
