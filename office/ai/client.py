"""
A small wrapper around the google-genai SDK.

- Uses settings.GEMINI_API_KEY and settings.GEMINI_MODEL.
- Asks Gemini for structured JSON that matches a Pydantic schema.
- Has a request timeout and one retry with backoff for temporary errors.
"""
import time

from django.conf import settings
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}

_client = None


class AIServiceError(Exception):
    """Gemini could not give us a usable answer (network, quota, bad JSON...)."""


class AIConfigError(AIServiceError):
    """GEMINI_API_KEY is missing."""


def get_client():
    """Create the Gemini client once and reuse it."""
    global _client
    if not settings.GEMINI_API_KEY:
        raise AIConfigError("GEMINI_API_KEY is not set in the .env file.")
    if _client is None:
        _client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=int(settings.AI_TIMEOUT_SECONDS * 1000)),
        )
    return _client


def generate_structured(*, system_instruction, prompt, schema, temperature, max_tokens, retries=1):
    """
    Call Gemini and return an instance of `schema` (a Pydantic model).
    Raises AIServiceError when no valid answer could be produced.
    """
    client = get_client()
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_tokens,
        response_mime_type="application/json",
        response_schema=schema,
    )

    last_error = "Unknown error"
    for attempt in range(retries + 1):
        try:
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=config,
            )
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, schema):
                return parsed
            text = response.text
            if not text:
                raise AIServiceError("Gemini returned an empty response.")
            return schema.model_validate_json(text)

        except errors.APIError as error:
            last_error = f"Gemini API error {getattr(error, 'code', '')}: {error}"
            transient = getattr(error, "code", None) in TRANSIENT_STATUS_CODES
            if not transient or attempt >= retries:
                raise AIServiceError(last_error) from error
        except (ValidationError, ValueError) as error:
            last_error = f"Gemini returned invalid JSON: {error}"
            if attempt >= retries:
                raise AIServiceError(last_error) from error
        except AIServiceError as error:
            last_error = str(error)
            if attempt >= retries:
                raise
        except Exception as error:  # timeouts and network problems
            last_error = f"{type(error).__name__}: {error}"
            if attempt >= retries:
                raise AIServiceError(last_error) from error

        time.sleep(1.5 * (attempt + 1))  # backoff before the retry

    raise AIServiceError(last_error)
