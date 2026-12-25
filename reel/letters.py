"""Everything written on the picture: captions, titles, labels. Fonts, emoji, right-to-left letters and the looks."""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config

# name -> (file, weight for a variable font, size beside Manrope). The page uses the same numbers.
FACES = {"clean": ("Manrope-ExtraBold.ttf", None, 1.0), "tall": ("Anton-Regular.ttf", None, 1.12), "comic": ("Bangers-Regular.ttf", None, 1.18),
         "hand": ("CaveatBrush-Regular.ttf", None, 1.2), "elegant": ("PlayfairDisplay.ttf", 800, 1.02), "typed": ("SpecialElite-Regular.ttf", None, .94)}
STYLES = ("plain", "light", "box", "one")          # plain; the spoken word lights up; it sits on a box; one word at a time
EDGES = ("shadow", "outline", "glow", "plate")
RIGHT_TO_LEFT = re.compile("[\u0590-\u08ff\ufb1d-\ufefc]")
OTHER_LETTERS = ("arialbd.ttf", "tahomabd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
EMOJI = re.compile("([\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff][\ufe0f\U0001f3fb-\U0001f3ff]*|[\u200d\ufe0f])")
EMOJI_FONTS = (("seguiemj.ttf", 137), ("/System/Library/Fonts/Apple Color Emoji.ttc", 160), ("NotoColorEmoji.ttf", 109), ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109))


@lru_cache(maxsize=400)
def _load(name: str, size: int, weight: int | None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(name, size)
    if weight:
        f.set_variation_by_axes([weight])
    return f


def font(size: float, text: str = "", face: str = "clean") -> ImageFont.FreeTypeFont:
    """Our own letters, or the computer's for Arabic and Hebrew, which ours do not have."""
    for name in OTHER_LETTERS if RIGHT_TO_LEFT.search(text) else ():
        try:
            return _load(name, max(8, round(size)), None)
        except OSError:
            continue
    file, weight, scale = FACES.get(face, FACES["clean"])
    return _load(str(config.FONT.parent / file), max(8, round(size * scale)), weight)


def as_seen(text: str) -> str:
    """Letters in the order they are drawn. Arabic letters are joined and run from the right; everything else stays as it is."""
    if not RIGHT_TO_LEFT.search(text):
        return text
    import arabic_reshaper
    return " ".join(arabic_reshaper.reshape(w)[::-1] if RIGHT_TO_LEFT.search(w) else w for w in reversed(text.split()))


@lru_cache(maxsize=200)
def emoji(sign: str, height: int) -> Image.Image | None:
    """One emoji in colour, as this computer draws it."""
    for name, size in EMOJI_FONTS:
        try:
            f = _load(name, size, None)
        except OSError:
            continue
        image = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(image).text((size / 2, size / 2), sign.replace("\ufe0f", ""), font=f, embedded_color=True)
        box = image.getbbox()
        if box:
            image = image.crop(box)
            return image.resize((max(1, round(image.width * height / image.height)), height), Image.LANCZOS)
    return None


def pieces(text: str) -> list[tuple[bool, str]]:
    return [(bool(EMOJI.fullmatch(p)), p) for p in EMOJI.split(text) if p and p not in ("\u200d", "\ufe0f")]


def length(text: str, f: ImageFont.FreeTypeFont) -> float:
    return sum(f.size * 1.16 if sign else f.getlength(p) for sign, p in pieces(text))


def write(image: Image.Image, x: float, y: float, text: str, f: ImageFont.FreeTypeFont, fill, edge: int = 0, edge_fill=None, signs: bool = True) -> None:
    """Text from x on, its middle at y. Emoji are pasted in, everything else is drawn."""
    pen = ImageDraw.Draw(image)
    for sign, p in pieces(text):
        if sign:
            shown = emoji(p, round(f.size)) if signs else None
            if shown:
                image.alpha_composite(shown, (max(0, round(x + f.size * .08)), max(0, round(y - f.size * .5))))
            x += f.size * 1.16
        else:
            pen.text((x, y), p, font=f, fill=fill, anchor="lm", stroke_width=edge, stroke_fill=edge_fill)
            x += f.getlength(p)


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def readable(color: str) -> str:
    """Dark or white letters, whichever can be read on this colour."""
    r, g, b = rgb(color)
    return "#121216" if .3 * r + .59 * g + .11 * b > 140 else "#ffffff"


def crop_empty(image: Image.Image) -> tuple[np.ndarray, int, int]:
    box = image.getbbox() or (0, 0, 1, 1)
    return np.asarray(image.crop(box)), box[0], box[1]


def caption_layer(text: str, W: int, unit: float, size: float, look: dict, hot: int = -1) -> tuple[np.ndarray, int, int]:
    """One caption. Long lines break in two rather than shrink out of reading size. `hot` is the word being said."""
    style, edge, color, accent = look.get("style", "plain"), look.get("edge", "shadow"), look.get("color", "#ffffff"), look.get("accent", "#ffd84d")
    text = text.upper() if look.get("upper") else text
    f, rows, now, back = font(size * unit, text, look.get("font", "clean")), [], "", bool(RIGHT_TO_LEFT.search(text))
    for word in text.split():
        if now and length(as_seen(now + " " + word), f) > W * .88:
            rows.append(now)
            now = word
        else:
            now = (now + " " + word).strip()
    rows.append(now)
    step, pad, k = round(size * unit * (1.36 if edge == "plate" else 1.18)), round(40 * unit), size / 80
    image = Image.new("RGBA", (W, step * len(rows) + pad * 2), (0, 0, 0, 0))
    places = [((W - length(as_seen(row), f)) / 2, pad + step * (n + .5), row) for n, row in enumerate(rows)]
    if edge == "plate":
        pen = ImageDraw.Draw(image)
        for x, y, _ in places:
            pen.rounded_rectangle((x - 20 * unit, y - step * .5, W - x + 20 * unit, y + step * .5), 12 * unit, fill=(12, 12, 16, 225))
    elif edge in ("shadow", "glow"):
        dark = (0, 0, 0, 235) if edge == "shadow" else (*rgb(accent), 235)
        for x, y, row in places:
            write(image, x, y + (4 * unit if edge == "shadow" else 0), as_seen(row), f, dark, round((9 if edge == "shadow" else 5) * unit), dark, signs=False)
        image = image.filter(ImageFilter.GaussianBlur((9 if edge == "shadow" else 15) * unit))
        image.alpha_composite(image)
    around, count = (round(8 * unit * k), (0, 0, 0, 255)) if edge == "outline" else (0, None), 0
    for x, y, row in places:
        x = W - x if back else x
        for word in row.split():
            on, seen = count == hot and style in ("light", "box"), as_seen(word)
            wide = length(seen, f)
            x -= wide if back else 0
            if on and style == "box":
                ImageDraw.Draw(image).rounded_rectangle((x - 8 * unit, y - step * .46, x + wide + 8 * unit, y + step * .46), 13 * unit, fill=accent)
            write(image, x, y, seen, f, (readable(accent) if style == "box" else accent) if on else color, *((0, None) if on and style == "box" else around))
            x += -f.getlength(" ") if back else wide + f.getlength(" ")
            count += 1
    layer, x, y = crop_empty(image)
    return layer, x, y - image.height // 2


def label_layer(text: str, unit: float) -> np.ndarray:
    f, text = font(56 * unit, text), as_seen(text)
    w, h = int(length(text, f) + 80 * unit), int(108 * unit)
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, w - 1, h - 1), 24 * unit, fill=(255, 255, 255, 246))
    write(image, 40 * unit, h / 2, text, f, (18, 18, 22, 255))
    return np.asarray(image)


def text_layer(o: dict, W: int, unit: float, shown: int | None = None) -> np.ndarray:
    """A title: as many lines as were typed, on a colour or with an edge. `shown` letters of it, for a title that types itself."""
    text = str(o["text"]).upper() if o.get("upper") else str(o["text"])
    size, rows, face = float(o.get("size", 90)) * unit, [as_seen(r) for r in text.split("\n")], o.get("font", "clean")
    f = font(size, text, face)
    widest = max(length(r, f) for r in rows) or 1
    if widest > W * .94:          # never wider than the picture
        size *= W * .94 / widest
        f = font(size, text, face)
    edge = "none" if o.get("back") else o.get("edge", "shadow")
    step, pad = round(size * 1.18), round((26 if o.get("back") else 44) * unit)
    w, h = int(max(length(r, f) for r in rows)) + pad * 2, step * len(rows) + pad * 2
    image, color = Image.new("RGBA", (w, h), (0, 0, 0, 0)), o.get("color", "#ffffff")
    if o.get("back"):
        ImageDraw.Draw(image).rounded_rectangle((0, round(pad * .45), w - 1, h - 1 - round(pad * .45)), 20 * unit, fill=o["back"])
    places, left = [], shown if shown is not None and not RIGHT_TO_LEFT.search(text) else 10 ** 6
    for n, row in enumerate(rows):
        places.append(((w - length(row, f)) / 2, pad + step * (n + .5), row[:max(0, left)]))
        left -= len(row)
    if edge in ("shadow", "glow"):
        dark = (0, 0, 0, 220) if edge == "shadow" else (*rgb(o.get("accent", "#ff2fa0")), 235)
        for x, y, row in places:
            write(image, x, y + (4 * unit if edge == "shadow" else 0), row, f, dark, round((8 if edge == "shadow" else 5) * unit), dark, signs=False)
        image = image.filter(ImageFilter.GaussianBlur((9 if edge == "shadow" else 14) * unit))
        image.alpha_composite(image)
    around = (max(2, round(size * .085)), (0, 0, 0, 255)) if edge == "outline" else (0, None)
    for x, y, row in places:
        write(image, x, y, row, f, color, *around)
    return np.asarray(image)
