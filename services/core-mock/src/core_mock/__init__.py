"""Mock of Starr Health's legacy SOAP core system.

Mirrors what the brief describes (SOAP/XML, 2-6 second responses, expiring sessions) so the
adapter's session handling, retries and idempotency can be tested without the hosted sandbox.
"""
