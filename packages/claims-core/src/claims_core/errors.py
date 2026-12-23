"""Errors the domain raises: a rule was broken, not a system that failed."""


class ClaimsError(Exception):
    """Base class for every error raised by claims_core."""
