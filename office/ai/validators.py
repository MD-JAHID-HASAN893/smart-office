"""
Checks on Gemini's output. If a check fails, the service retries once at a
lower temperature; for the daily insight it then falls back to a template.
"""
import re

from .schemas import DailyInsight, LeaveLetter, TaskDraft

PLACEHOLDER_PATTERN = re.compile(
    r"\[[^\]]{1,40}\]|<[^>]{1,40}>|\{\{|\}\}|\byour name\b|\blorem ipsum\b|\bTBD\b|\bXX+\b",
    re.IGNORECASE,
)

# Medical words the model must not add unless the user mentioned them.
# Each entry lists words (English, Banglish and Bangla) that count as "mentioned".
MEDICAL_TERMS = {
    "fever": ["fever", "jor", "jwor", "jhor", "জ্বর"],
    "cold": ["cold", "sordi", "shordi", "ঠান্ডা", "সর্দি"],
    "cough": ["cough", "kashi", "kasi", "কাশি"],
    "flu": ["flu", "influenza"],
    "covid": ["covid", "corona", "করোনা"],
    "dengue": ["dengue", "ডেঙ্গু"],
    "typhoid": ["typhoid", "টাইফয়েড"],
    "migraine": ["migraine", "matha betha", "mathabetha", "মাথা ব্যথা"],
    "headache": ["headache", "matha betha", "mathabetha", "মাথা ব্যথা"],
    "surgery": ["surgery", "operation", "অপারেশন"],
    "hospital": ["hospital", "haspatal", "hospitale", "হাসপাতাল"],
    "infection": ["infection", "ইনফেকশন"],
    "injury": ["injury", "accident", "betha", "byatha", "ব্যথা", "দুর্ঘটনা"],
    "fracture": ["fracture", "bhenge", "bhanga", "ভাঙ্গা"],
    "diarrhoea": ["diarrhoea", "diarrhea", "patla paykhana", "ডায়রিয়া"],
    "food poisoning": ["food poisoning", "pet kharap", "পেট খারাপ"],
    "pregnancy": ["pregnan", "maternity", "গর্ভ"],
}


class AIValidationError(Exception):
    """Gemini returned JSON that does not pass our quality checks."""


def _has_placeholder(text):
    return bool(PLACEHOLDER_PATTERN.search(text or ""))


def _word_count(text):
    return len(re.findall(r"\b[\w'-]+\b", text or ""))


# ---------------------------------------------------------------------------
# Feature 1
# ---------------------------------------------------------------------------
def validate_task_draft(draft: TaskDraft) -> TaskDraft:
    description = re.sub(r"\s+", " ", draft.description).strip()
    subtasks = [re.sub(r"\s+", " ", item).strip(" -*•\t") for item in draft.subtasks]
    subtasks = [item for item in subtasks if item]

    if not 40 <= len(description) <= 600:
        raise AIValidationError(f"Description length {len(description)} is outside 40-600 characters.")
    if not 3 <= len(subtasks) <= 7:
        raise AIValidationError(f"Expected 3-7 subtasks, got {len(subtasks)}.")
    if len(subtasks) != len(draft.subtasks):
        raise AIValidationError("One or more subtasks were empty.")
    if any(len(item) > 200 for item in subtasks):
        raise AIValidationError("A subtask is longer than 200 characters.")
    if _has_placeholder(description) or any(_has_placeholder(item) for item in subtasks):
        raise AIValidationError("The draft contains a placeholder such as [Name].")
    if not 1 <= draft.estimated_hours <= 200:
        raise AIValidationError("estimated_hours must be between 1 and 200.")

    return TaskDraft(description=description, subtasks=subtasks, estimated_hours=draft.estimated_hours)


def format_task_description(draft: TaskDraft) -> str:
    """Text that goes into the Task description textarea."""
    checklist = "\n".join(f"[ ] {item}" for item in draft.subtasks)
    return (
        f"{draft.description}\n\n"
        f"Checklist:\n{checklist}\n\n"
        f"Estimated effort: {draft.estimated_hours} hour(s)"
    )


# ---------------------------------------------------------------------------
# Feature 2
# ---------------------------------------------------------------------------
def validate_leave_letter(letter: LeaveLetter, context: dict) -> LeaveLetter:
    subject = re.sub(r"\s+", " ", letter.subject).strip()
    body = letter.body.strip()
    body_lower = body.lower()
    reason_lower = context["reason"].lower()

    if not subject or len(subject) > 150:
        raise AIValidationError("Subject is empty or longer than 150 characters.")
    words = _word_count(body)
    if not 80 <= words <= 250:
        raise AIValidationError(f"Body has {words} words; expected 80-250.")
    if context["full_name"].lower() not in body_lower:
        raise AIValidationError("Body does not contain the employee's full name.")
    if context["start_date"].lower() not in body_lower:
        raise AIValidationError("Body does not contain the exact start date.")
    if context["end_date"].lower() not in body_lower:
        raise AIValidationError("Body does not contain the exact end date.")
    if _has_placeholder(subject) or _has_placeholder(body):
        raise AIValidationError("The letter contains a placeholder such as [Name].")

    for term, aliases in MEDICAL_TERMS.items():
        if re.search(rf"\b{re.escape(term)}\b", body_lower):
            if not any(alias in reason_lower for alias in aliases):
                raise AIValidationError(f"The letter adds a medical detail ('{term}') the user did not give.")

    return LeaveLetter(subject=subject, body=body)


def format_leave_letter(letter: LeaveLetter) -> str:
    """Text that goes into the Reason textarea."""
    return f"Subject: {letter.subject}\n\n{letter.body}"


# ---------------------------------------------------------------------------
# Feature 3
# ---------------------------------------------------------------------------
NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")


def _collect_numbers(value, found):
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        found.add(_normalise_number(str(value)))
    elif isinstance(value, str):
        for match in NUMBER_PATTERN.findall(value):
            found.add(_normalise_number(match))
    elif isinstance(value, dict):
        for key, item in value.items():
            _collect_numbers(key, found)
            _collect_numbers(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_numbers(item, found)


def _normalise_number(text):
    number = float(text)
    return str(int(number)) if number.is_integer() else str(number)


def allowed_numbers(context: dict) -> set:
    found = set()
    _collect_numbers(context, found)
    return found


def validate_daily_insight(insight: DailyInsight, context: dict) -> DailyInsight:
    headline = insight.headline.strip()
    highlights = [item.strip() for item in insight.highlights if item.strip()]
    concerns = [item.strip() for item in insight.concerns if item.strip()]
    actions = [item.strip() for item in insight.suggested_actions if item.strip()]

    if not headline:
        raise AIValidationError("Headline is empty.")
    if not 1 <= len(highlights) <= 5:
        raise AIValidationError("Expected 1-5 highlights.")
    if len(concerns) > 5:
        raise AIValidationError("Too many concerns.")
    if not 1 <= len(actions) <= 5:
        raise AIValidationError("Expected 1-5 suggested actions.")

    allowed = allowed_numbers(context)
    all_text = " ".join([headline, *highlights, *concerns, *actions])
    for match in NUMBER_PATTERN.findall(all_text):
        if _normalise_number(match) not in allowed:
            raise AIValidationError(f"The number {match} does not appear in the office data.")
    if _has_placeholder(all_text):
        raise AIValidationError("The insight contains a placeholder.")

    return DailyInsight(
        headline=headline,
        highlights=highlights,
        concerns=concerns,
        suggested_actions=actions,
    )


def build_insight_fallback(context: dict) -> DailyInsight:
    """A plain Python summary used when Gemini is unavailable or fails validation."""
    today = context["today"]
    tasks = context["tasks"]
    leaves = context["leave_requests"]

    headline = (
        f"{today['checked_in']} of {today['total_staff']} staff have checked in on "
        f"{context['date']}, with {today['late']} late arrival(s)."
    )
    highlights = [
        f"{today['present_on_time']} staff arrived on time.",
        f"{today['on_approved_leave']} staff are on approved leave today.",
        f"Average check-in time today: {context['average_check_in_time_today']}.",
    ]

    concerns = []
    if today["not_checked_in"]:
        concerns.append(f"{today['not_checked_in']} staff have not checked in yet.")
    if context["missed_check_outs_yesterday"]:
        concerns.append(f"{context['missed_check_outs_yesterday']} missed check-out(s) from yesterday.")
    if tasks["overdue"]:
        concerns.append(f"{tasks['overdue']} task(s) are overdue.")
    if leaves["pending"]:
        concerns.append(
            f"{leaves['pending']} leave request(s) are pending; the oldest is "
            f"{leaves['oldest_pending_age_days']} day(s) old."
        )

    actions = []
    if leaves["pending"]:
        actions.append("Review the pending leave requests.")
    if tasks["overdue"]:
        actions.append("Follow up with employees who have overdue tasks.")
    if today["late"]:
        actions.append("Remind late staff about the office start time.")
    if context["missed_check_outs_yesterday"]:
        actions.append("Remind staff to check out at the end of the day.")
    if not actions:
        actions.append("No urgent action needed. Keep up the good work.")

    return DailyInsight(
        headline=headline,
        highlights=highlights,
        concerns=concerns,
        suggested_actions=actions,
    )
