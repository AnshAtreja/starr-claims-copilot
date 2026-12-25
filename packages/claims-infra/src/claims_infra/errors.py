"""Errors raised by the adapters in `claims_infra` (AGENTS.md, section 6)."""


class InfraError(Exception):
    """Base class for every `claims_infra` error."""


class LlmError(InfraError):
    """Base class for LLM gateway errors."""


class LlmConfigError(LlmError):
    """Unusable LLM configuration: a malformed route, an unknown provider or an unpriced model."""


class ResidencyError(LlmError):
    """A route could send claim data to a provider outside the allowed regions."""


class ProviderError(LlmError):
    """A provider call failed. `retryable` says whether the same call may succeed later."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class CacheMissError(LlmError):
    """Replay-only mode found no recorded reply, so no model was called."""


class LlmUnavailableError(LlmError):
    """No model on the task's route returned a valid reply."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class DocumentError(InfraError):
    """A claim file that cannot be read: unsupported type, corrupt, too large or too many pages.

    Not retryable: the same bytes fail the same way. The claim goes to an officer instead.
    """


class WorkerLostError(InfraError):
    """A job's worker died, or was killed, before the last attempt was over. What does that every
    time, such as a claim that needs too much memory, is not tried again by itself."""

    retryable = False


class NotDecidableError(InfraError):
    """The claim is unknown, still being processed, or failed: there is no draft to decide on."""


class StaleDecisionError(InfraError):
    """The claim's decision changed after the officer opened it, so they must look again."""


class StaleDraftError(InfraError):
    """The claim was worked out again after the officer opened it, so they must look again."""


class NotFailedError(InfraError):
    """Only a claim whose processing failed can be processed again."""


class NotWaitingError(InfraError):
    """Only a claim that waits for a decision can be worked out again: a decided one stands."""


class NotAskableError(InfraError):
    """The chat cannot take a question on this claim now. The message says why, for the officer."""


class RulesetError(InfraError):
    """A ruleset or wording file that does not load or validate. Raised at startup, never later:
    a process must not run with rules it cannot read."""


class CoreError(InfraError):
    """Base class for errors of the insurer's core system."""


class CoreConfigError(CoreError):
    """Unusable core system settings, such as no password. Raised at startup."""


class CoreUnavailableError(CoreError):
    """The core gave no usable answer: down, busy, too slow, or refusing our login. The request
    itself may be fine, so the same call can succeed later."""

    retryable = True


class CoreRejectedError(CoreError):
    """The core refused the request as malformed. That is a bug on our side: never retried."""

    retryable = False
