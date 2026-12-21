"""Straighten tilted pages before OCR (phone photos are often a few degrees off).

Projection-profile method: rotate a small edge map through candidate angles and keep the angle at
which text lines produce the sharpest row-by-row profile (rows alternate between ink and gaps).
Pure Pillow, deterministic, about 0.2 s a page.

Two passes: a coarse one (0.5 degree steps over +-10) that must clearly beat leaving the page as
it is, then a fine one (0.1 degree steps within 1.5 degrees of it). The fine pass matters on scans:
a 1 degree tilt moves the amount at the end of a bill line half a line away from its description.

Two artefacts would otherwise make 0 degrees win on every photo: the edge filter's line along the
image border (so the border is cropped off) and JPEG's 8-pixel block grid (so the probe is
blurred first). Measured on the claims pack: CLM003's ID card photo comes out near -4 degrees,
CLM001's bill scan near +1, CLM010's near -1.
"""

from itertools import pairwise

from PIL import Image, ImageFilter

MAX_ANGLE = 10.0  # degrees either way; anything steeper needs a re-scan, not a fix
STEP = 0.5
FINE_STEP = 0.1
FINE_SPAN = 1.5
MIN_CORRECTION = 0.2  # below this the page is left untouched
MIN_GAIN = 1.5  # the coarse angle must beat leaving the page as it is by this factor
FINE_MIN_GAIN = 1.1
PROBE_SIDE = 800


def skew_angle(image: Image.Image) -> float:
    """The counter-clockwise rotation, in degrees, that makes text rows horizontal."""
    edges = _edge_probe(image)
    steps, fine_steps = int(MAX_ANGLE / STEP), int(FINE_SPAN / FINE_STEP)
    coarse = _best(edges, [i * STEP for i in range(-steps, steps + 1)], 0.0, MIN_GAIN)
    fine = [round(coarse + i * FINE_STEP, 2) for i in range(-fine_steps, fine_steps + 1)]
    return _best(edges, fine, coarse, FINE_MIN_GAIN)


def _best(edges: Image.Image, angles: list[float], baseline: float, min_gain: float) -> float:
    """The sharpest angle, if it beats the baseline angle by `min_gain`; else the baseline."""
    scores = {angle: _sharpness(edges, angle) for angle in [*angles, baseline]}
    best = max(scores, key=lambda angle: (scores[angle], -abs(angle)))
    return best if scores[best] > min_gain * scores[baseline] else baseline


def _edge_probe(image: Image.Image) -> Image.Image:
    probe = image.convert("L")
    probe.thumbnail((PROBE_SIDE, PROBE_SIDE))
    edges = probe.filter(ImageFilter.GaussianBlur(2)).filter(ImageFilter.FIND_EDGES)
    edges = edges.point(lambda v: 255 if v > 30 else 0)
    margin_x, margin_y = edges.width // 25, edges.height // 25
    return edges.crop((margin_x, margin_y, edges.width - margin_x, edges.height - margin_y))


def _sharpness(edges: Image.Image, angle: float) -> float:
    rotated = edges.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=0)
    column = rotated.resize((1, rotated.height), Image.Resampling.BOX)
    profile = [float(v) for v in column.tobytes()]  # mean ink per row, one byte each
    return sum((b - a) ** 2 for a, b in pairwise(profile))


def deskew(image: Image.Image) -> Image.Image:
    angle = skew_angle(image)
    if abs(angle) < MIN_CORRECTION:
        return image
    return image.rotate(
        angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255)
    )
