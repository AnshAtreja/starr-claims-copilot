"""The bill lines of a page in Hindi, from two models' readings of it.

Handwritten digits are what readers get wrong most. Where the two read an amount differently, or
only one of them saw a line, the printed total can tell who is probably right: if there is exactly
one way to choose between them that makes the bill add up, that way is taken. An officer is asked
to look all the same. On a bill that really does not add up, one misread digit can make it so.
"""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from itertools import product
from math import prod

from claims_core.fields import Kind
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.hindi.script import fold, is_hindi, plain
from claims_core.hindi.translate import Translator
from claims_core.merge import DOUBTFUL, GROUNDED
from claims_core.normalise import parse_amount, similarity
from claims_core.readings import FieldReading, LineItem, Method, line_sum

MOST_WAYS = 256  # beyond this so much is open that a bill can add up by chance

type _Total = FieldReading | None
type _Items = tuple[LineItem, ...]
# What a line can be. The first is shown as long as that is open. None: there is no such line.
type _Line = tuple[LineItem, *tuple[LineItem | None, ...]]


def read_charges(
    first: Sequence[LineItem], page: HindiPage | None, total: _Total, translate: Translator
) -> tuple[_Items, _Total]:
    """The lines in English, and the printed total. `page` is None if no model read it again."""
    once = [item for item in first if item.method is not Method.OCR]  # OCR alone: noise in Hindi
    if page is None:
        return tuple(_line(item, None, HindiPage(), translate)[0] for item in once), total
    pairs = _pairs(once, page.charges, translate)
    return _settled([_line(*pair, page, translate) for pair in pairs], total)


def _pairs(
    first: Sequence[LineItem], second: Sequence[Charge], translate: Translator
) -> list[tuple[LineItem | None, Charge | None]]:
    """The same line in both readings: found by its words, and what is left then by its amount."""
    left = list(first)
    partners: dict[int, LineItem] = {}
    for same in (_by_words, _by_amount):
        for at, charge in enumerate(second):
            partner = same(charge, left, translate) if at not in partners else None
            if partner is not None:
                left.remove(partner)
                partners[at] = partner
    paired = [(partners.get(at), charge) for at, charge in enumerate(second)]
    return [*paired, *((item, None) for item in left)]


def _by_words(charge: Charge, items: list[LineItem], translate: Translator) -> LineItem | None:
    text, amount = charge.what.text, _amount(charge.amount)
    copies = [item for item in items if translate.one_line(item.description, text)]
    return max(
        copies, default=None,
        key=lambda i: (i.amount == amount, similarity(fold(i.description), fold(text))),
    )  # fmt: skip


def _by_amount(charge: Charge, items: list[LineItem], _: Translator) -> LineItem | None:
    amount = _amount(charge.amount)
    return next((item for item in items if amount is not None and item.amount == amount), None)


def _line(
    once: LineItem | None, again: Charge | None, page: HindiPage, translate: Translator
) -> _Line:
    if once is not None and not is_hindi(once.description):  # in Latin letters, as on any page
        if once.method is Method.AGREED:
            return (once,)
        if again is None:
            return once, None
    copy = Charge(Written(once.description), once.raw_amount) if once else None
    readings = [charge for charge in (again, copy) if charge is not None]
    text = readings[0].what.text
    meaning = translate.text(readings[0].what)
    same_words = len(readings) == 2 and translate.same_text(*(c.what.text for c in readings))
    raw = [c.amount for c in readings if _amount(c.amount) is not None] or [readings[0].amount]
    same_amount = len(raw) == 2 and _amount(raw[0]) == _amount(raw[1])
    item = LineItem(
        meaning.english or "", raw[0], _amount(raw[0]),
        Method.MODELS if same_amount else Method.LLM,
        GROUNDED if same_words and same_amount and meaning.sure else DOUBTFUL,
        page.place(text, raw[0]), written=text if is_hindi(text) else None,
    )  # fmt: skip
    if len(raw) == 2 and not same_amount:
        item = replace(item, alternative=raw[1])
        return item, _as_the_other_read(item)
    return (item,) if len(readings) == 2 else (item, None)


def _as_the_other_read(item: LineItem) -> LineItem:
    other = item.alternative or ""
    return replace(item, raw_amount=other, amount=_amount(other), alternative=item.raw_amount)


def _settled(lines: Sequence[_Line], total: _Total) -> tuple[_Items, _Total]:
    """The one way that adds up, if there is one. It makes nothing surer than it was."""
    shown = tuple(line[0] for line in lines)
    if total is None or prod(map(len, lines)) > MOST_WAYS:
        return shown, total
    choices = [tuple(item for item in way if item is not None) for way in product(*lines)]
    ways = [(c, seen) for seen in total.seen for c in choices if line_sum(c) == Decimal(seen)]
    if len(ways) != 1:
        return shown, total
    items, value = ways[0]
    if value != total.value:
        total = replace(total, raw=value, value=value, alternative=total.value)
    if len(items) < len(shown):  # a line that one model saw is left out, and no line can say so
        total = replace(total, confidence=DOUBTFUL)
    return items, total


def _amount(text: str) -> Decimal | None:
    return parse_amount(plain(Kind.AMOUNT, text))
