"""OpenAI client wrapper with retries and error handling.

All LLM calls in the project go through this module.
"""
import json
import os
import random
import time

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APITimeoutError,
    BadRequestError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

load_dotenv()

# Default: cheapest current small model, suited to classification/extraction.
# If your account rejects this ID, set OPENAI_MODEL in .env (e.g. gpt-5.4-nano
# or gpt-4o-mini). Section 4 must name the model actually used.
MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
MAX_RETRIES = 4
BASE_DELAY = 1.0  # seconds, doubled after each failed attempt
TIMEOUT = 30.0  # seconds per request

# Errors worth retrying. Auth errors and bad requests are not retried.
RETRYABLE = (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError)

_client = None


class LLMError(Exception):
    """Raised when a call still fails after all retries."""


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not os.getenv("OPENAI_API_KEY"):
            raise LLMError("OPENAI_API_KEY is not set. Add it to your .env file.")
        _client = OpenAI(timeout=TIMEOUT)
    return _client


def chat(messages, temperature=0.0, json_mode=False, model=None) -> str:
    """Send a chat request and return the reply text.

    Retries transient errors with exponential backoff and jitter.
    """
    kwargs = {
        "model": model or MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = _get_client().chat.completions.create(**kwargs)
            return response.choices[0].message.content or ""
        except RETRYABLE as e:
            last_error = e
            if attempt == MAX_RETRIES:
                break
            time.sleep(BASE_DELAY * (2**attempt) + random.uniform(0, 0.5))
        except BadRequestError as e:
            # Some models only accept the default temperature. Drop it and retry once.
            if "temperature" in str(e).lower() and "temperature" in kwargs:
                del kwargs["temperature"]
                continue
            raise LLMError(f"OpenAI call failed: {e}") from e
        except Exception as e:  # auth, unknown model, etc.: fail immediately
            raise LLMError(f"OpenAI call failed: {e}") from e

    raise LLMError(f"OpenAI call failed after {MAX_RETRIES + 1} attempts: {last_error}")


def chat_json(messages, temperature=0.0, model=None) -> dict:
    """Like chat(), but returns parsed JSON. Raises LLMError if the reply is not valid JSON."""
    text = chat(messages, temperature=temperature, json_mode=True, model=model)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError(f"Model returned invalid JSON: {text[:200]!r}") from e


def transcribe(audio_bytes: bytes) -> str:
    """Transcribe audio using OpenAI Whisper. Returns the transcribed text."""
    import io
    buf = io.BytesIO(audio_bytes)
    buf.name = "audio.wav"
    try:
        result = _get_client().audio.transcriptions.create(model="whisper-1", file=buf)
        return result.text.strip()
    except Exception as e:
        raise LLMError(f"Transcription failed: {e}") from e


if __name__ == "__main__":
    # Quick manual check: python -m src.llm
    print(chat([{"role": "user", "content": "Say hello in five words."}]))