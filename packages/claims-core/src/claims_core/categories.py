"""What a bill line is, in the policy's terms (clauses 2.1, 4.1, 4.2 and 5.1)."""

from enum import StrEnum


class LineCategory(StrEnum):
    ROOM_RENT = "room_rent"
    NURSING = "nursing"
    DOCTOR_VISITS = "doctor_visits"
    SURGEON = "surgeon"
    ANAESTHETIST = "anaesthetist"
    OT = "ot"
    PHARMACY = "pharmacy"
    IMPLANTS = "implants"
    CONSUMABLES = "consumables"
    DIAGNOSTICS = "diagnostics"
    NON_PAYABLE = "non_payable"
