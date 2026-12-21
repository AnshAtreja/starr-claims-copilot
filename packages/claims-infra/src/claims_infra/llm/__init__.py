"""The LLM gateway (ADR-0008): the only way the system calls a model, whichever provider answers.

Code asks for a task (`LlmTask`), never a model; settings route each task to a `provider:model`.
"""
