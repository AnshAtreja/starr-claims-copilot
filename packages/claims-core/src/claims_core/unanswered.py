"""What an officer reads where an AI model or the core system was needed and there was no answer.

The words are the same everywhere, because a claim that carries one of them can be read again once
the service is back (`claims_infra.db.read_again`).
"""

NO_ANSWER = "the AI service did not answer"
NO_ANSWER_FROM_CORE = "the core system did not answer"
NOT_SET_UP = "no AI model is set up"  # the configuration that reads with OCR alone
