"""Mock of Starr Health's legacy SOAP core system, for tests, demos and fault drills.

It follows the published contract (docs/integration/core-soap-contract.md) and shares no code with
our SOAP client on purpose: a misreading of the contract on one side then fails against the other.
Where the contract is silent (the plan's name, a status, the shape of a fault) it answers as the
insurer's sandbox did when we called it on 22 Dec 2026.
"""
