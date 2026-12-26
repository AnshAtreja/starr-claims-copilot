"""A picture of a page, turned into a bad phone photo: crooked, small, out of focus, in poor light.

Our made-up pages are drawn, and the models read them without trouble. A test that nobody can fail
says little about what happens when a page is hard to read, and that is when the marks must work.
"""

import random
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

from claims_worker.context import ClaimFile

SIZE = 0.36  # of the width: letters become about 12 pixels high
BLUR, QUALITY = 0.8, 35
TABLE = (96, 92, 88)
DARKEST = 120  # of 255, at the edge that is farthest from the light


def photographed(claim_id: str, files: Sequence[ClaimFile]) -> list[ClaimFile]:
    """All papers of a claim as bad photos."""
    photos = []
    for file in files:
        side = Path(file.name).stem
        photos.append(ClaimFile(f"{side}.jpg", as_bad_photo(file.data, f"{claim_id}-{side}")))
    return photos


def as_bad_photo(picture: bytes, name: str) -> bytes:
    """The same picture and name always give the same photo."""
    dice = random.Random(name)
    with Image.open(BytesIO(picture)) as opened:
        page = opened.convert("RGB")
    page = page.rotate(
        dice.uniform(-2.5, 2.5), Image.Resampling.BICUBIC, expand=True, fillcolor=TABLE
    )
    size = int(page.width * SIZE), int(page.height * SIZE)
    page = page.resize(size, Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(BLUR))
    light = Image.linear_gradient("L").rotate(dice.choice((0, 90, 180, 270))).resize(size)
    light = light.point([DARKEST + level * (255 - DARKEST) // 255 for level in range(256)])
    photo = BytesIO()
    lit = ImageChops.multiply(page, Image.merge("RGB", (light, light, light)))
    lit.save(photo, "JPEG", quality=QUALITY)
    return photo.getvalue()
