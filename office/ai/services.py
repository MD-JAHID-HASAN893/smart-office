"""
One function per AI feature. Each one:
1. builds the context, 2. fills the versioned prompt, 3. calls Gemini,
4. validates the answer (one retry at a lower temperature if it fails),
5. saves an AIRequestLog row.
"""
import hashlib
import json
import time

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from office.models import AIRequestLog

from . import client
from .context import build_insight_context, build_leave_context, build_task_context
from .prompts import (
    INSIGHT_PROMPT_V1,
    LEAVE_PROMPT_V1,
    TASK_PROMPT_V1,
    USER_INPUT_END,
    USER_INPUT_START,
)
from .schemas import DailyInsight, LeaveLetter, TaskDraft
from .validators import (
    AIValidationError,
    build_insight_fallback,
    format_leave_letter,
    format_task_description,
    validate_daily_insight,
    validate_leave_letter,
    validate_task_draft,
)

AI_BUSY_MESSAGE = "AI is busy right now, please write it manually."


def _log(user, feature, prompt, started_at, success, error_message=""):
    AIRequestLog.objects.create(
        user=user if user and user.is_authenticated else None,
        feature=feature,
        prompt_version=prompt["version"],
        model_name=settings.GEMINI_MODEL,
        latency_ms=int((time.monotonic() - started_at) * 1000),
        success=success,
        error_message=error_message[:2000],
    )


def _generate_and_validate(prompt, user_prompt, schema, validate):
    """Call Gemini, validate, and retry once at a lower temperature if validation fails."""
    temperatures = [prompt["temperature"], max(prompt["temperature"] - 0.3, 0.0)]
    last_error = None
    for temperature in temperatures:
        result = client.generate_structured(
            system_instruction=prompt["system"],
            prompt=user_prompt,
            schema=schema,
            temperature=temperature,
            max_tokens=prompt["max_tokens"],
        )
        try:
            return validate(result)
        except AIValidationError as error:
            last_error = error
    raise last_error


# ---------------------------------------------------------------------------
# Feature 1: Task Description & Checklist Generator
# ---------------------------------------------------------------------------
def generate_task_draft(user, title, assignee, deadline):
    prompt = TASK_PROMPT_V1
    context = build_task_context(title, assignee, deadline)
    user_prompt = prompt["template"].format(start=USER_INPUT_START, end=USER_INPUT_END, **context)
    started_at = time.monotonic()
    try:
        draft = _generate_and_validate(prompt, user_prompt, TaskDraft, validate_task_draft)
    except (client.AIServiceError, AIValidationError) as error:
        _log(user, AIRequestLog.Feature.TASK_DRAFT, prompt, started_at, False, str(error))
        raise client.AIServiceError(AI_BUSY_MESSAGE) from error

    _log(user, AIRequestLog.Feature.TASK_DRAFT, prompt, started_at, True)
    return {
        "description": draft.description,
        "subtasks": draft.subtasks,
        "estimated_hours": draft.estimated_hours,
        "description_text": format_task_description(draft),
    }


# ---------------------------------------------------------------------------
# Feature 2: Formal Leave Application Writer
# ---------------------------------------------------------------------------
def generate_leave_letter(user, leave_type, start_date, end_date, reason):
    prompt = LEAVE_PROMPT_V1
    context = build_leave_context(user, leave_type, start_date, end_date, reason)
    user_prompt = prompt["template"].format(start=USER_INPUT_START, end=USER_INPUT_END, **context)
    started_at = time.monotonic()
    try:
        letter = _generate_and_validate(
            prompt,
            user_prompt,
            LeaveLetter,
            lambda result: validate_leave_letter(result, context),
        )
    except (client.AIServiceError, AIValidationError) as error:
        _log(user, AIRequestLog.Feature.LEAVE_LETTER, prompt, started_at, False, str(error))
        raise client.AIServiceError(AI_BUSY_MESSAGE) from error

    _log(user, AIRequestLog.Feature.LEAVE_LETTER, prompt, started_at, True)
    return {
        "subject": letter.subject,
        "body": letter.body,
        "letter_text": format_leave_letter(letter),
    }


# ---------------------------------------------------------------------------
# Feature 3: Daily Office Insight Summary
# ---------------------------------------------------------------------------
def generate_daily_insight(user):
    """
    Returns {"insight": {...}, "source": "ai" | "cache" | "fallback", "generated_at": "..."}.
    Never raises: if Gemini fails, a template summary built in Python is returned.
    """
    prompt = INSIGHT_PROMPT_V1
    context = build_insight_context()
    context_json = json.dumps(context, indent=2, ensure_ascii=False)
    context_hash = hashlib.sha256(context_json.encode("utf-8")).hexdigest()[:16]
    cache_key = f"daily-insight:{timezone.localdate().isoformat()}:{context_hash}"

    cached = cache.get(cache_key)
    if cached:
        return {**cached, "source": "cache"}

    user_prompt = prompt["template"].format(context_json=context_json)
    started_at = time.monotonic()
    try:
        insight = _generate_and_validate(
            prompt,
            user_prompt,
            DailyInsight,
            lambda result: validate_daily_insight(result, context),
        )
        source = "ai"
        _log(user, AIRequestLog.Feature.DAILY_INSIGHT, prompt, started_at, True)
    except (client.AIServiceError, AIValidationError) as error:
        insight = build_insight_fallback(context)
        source = "fallback"
        _log(
            user,
            AIRequestLog.Feature.DAILY_INSIGHT,
            prompt,
            started_at,
            False,
            f"{error} (template fallback used)",
        )

    result = {
        "insight": insight.model_dump(),
        "source": source,
        "generated_at": timezone.localtime().strftime("%I:%M %p"),
    }
    if source == "ai":
        cache.set(cache_key, result, settings.AI_INSIGHT_CACHE_SECONDS)
    return result
