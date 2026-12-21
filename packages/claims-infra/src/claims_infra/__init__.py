"""Adapters between the pure domain (claims_core) and the outside world.

Database, job queue, document storage, OCR, the LLM gateway, the SOAP core client and the
audit writer live here. Services depend on these; claims_core never does.
"""
