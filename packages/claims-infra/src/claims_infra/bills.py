"""A bill register held in memory, for evals and tests; the worker's is db/bills_repo.py."""

from collections.abc import Sequence

from claims_core.bills import BillIdentity, EarlierBill, PresentedBill


class InMemoryBillRegister:
    def __init__(self) -> None:
        # A dict keeps a key's first place when its value is replaced, as the register must.
        self._bills: dict[tuple[str, int], EarlierBill] = {}

    async def present(self, claim_id: str, bills: Sequence[BillIdentity]) -> list[PresentedBill]:
        presented: list[PresentedBill] = []
        for position, bill in enumerate(bills):
            self._bills[claim_id, position] = EarlierBill(claim_id, bill)
            place = list(self._bills).index((claim_id, position))
            before = list(self._bills.values())[:place]
            earlier = tuple(other for other in before if other.claim_id != claim_id)
            presented.append(PresentedBill(bill, earlier))
        return presented
