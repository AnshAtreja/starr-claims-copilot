"""Make the reports on made-up claims again and compare: python -m claims_evals.repeat.

Each is made from the answers recorded in evals/recorded/, so it costs nothing and needs no key, and
as of its own date, so the same prices count. It has to come out word for word like the one in the
repo. When it does not, a change has moved what the report measures: read the difference, and commit
the new report together with the change.
"""

import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from difflib import unified_diff
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from claims_evals.options import REPORTS

HELIUM, LITE = "chat=gemini:gemini-helium", "chat=gemini:gemini-3.5-flash-lite"
MADE_UP = {  # a report's name without its date, and the eval that makes it
    "wording": ("wording",),
    "cr-001": ("change_request",),
    "cr-001-default": ("change_request", "--config", "default"),
    "cr-001-bad-photos-default": ("change_request", "--bad-photos", "--config", "default"),
    "chat-gemini-helium": ("chat", "--config", HELIUM),
    "chat-gemini-3.5-flash-lite": ("chat", "--config", LITE),
    "chat-unseen-gemini-helium": ("chat", "--questions", "chat-unseen", "--config", HELIUM),
    "chat-unseen-gemini-3.5-flash-lite": ("chat", "--questions", "chat-unseen", "--config", LITE),
    "chat-parts-gemini-helium": ("chat", "--questions", "chat-parts", "--config", HELIUM),
    "chat-parts-gemini-3.5-flash-lite": ("chat", "--questions", "chat-parts", "--config", LITE),
    "hindi": ("hindi",),
    "hindi-bad-photos": ("hindi", "--bad-photos"),
    "hindi-other-hands": ("hindi", "--other-hands"),
}
AT_ONCE = 3


def newest(name: str, reports: Path = REPORTS) -> Path:
    return max(reports.glob(f"????-??-??-{name}.md"))


def difference(name: str, folder: Path, reports: Path = REPORTS) -> Sequence[str]:
    """What is not the same in the report made now; nothing, if all is well."""
    committed, out = newest(name, reports), folder / name
    module, *options = MADE_UP[name]
    command = [sys.executable, "-m", f"claims_evals.{module}", *options]
    command += ["--date", committed.name[:10], "--out", str(out)]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode:
        return done.stderr.splitlines()
    before, now = committed.read_text(), (out / committed.name).read_text()
    lines = unified_diff(before.splitlines(), now.splitlines(), "in the repo", "made now", n=0,
                         lineterm="")  # fmt: skip
    return list(lines)


def main() -> int:
    changed = 0
    with TemporaryDirectory() as folder, ThreadPoolExecutor(AT_ONCE) as pool:
        for name, lines in zip(
            MADE_UP, pool.map(partial(difference, folder=Path(folder)), MADE_UP), strict=True
        ):
            print(
                f"  {'CHANGED' if lines else 'the same':8s} {newest(name).name}", *lines, sep="\n"
            )
            changed += bool(lines)
    print(f"{len(MADE_UP)} reports on made-up claims, {changed or 'none'} changed")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
