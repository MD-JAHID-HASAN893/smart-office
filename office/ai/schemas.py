from pydantic import BaseModel, Field


class TaskDraft(BaseModel):
    """Feature 1: Task Description & Checklist Generator (HR)."""

    description: str = Field(
        description="A clear task description of 2 to 4 sentences, between 40 and 600 characters."
    )
    subtasks: list[str] = Field(
        description="Between 3 and 7 short, concrete checklist items, each starting with a verb."
    )
    estimated_hours: int = Field(
        description="A realistic estimate of total working hours needed, between 1 and 200."
    )


class LeaveLetter(BaseModel):
    """Feature 2: Formal Leave Application Writer (Employee)."""

    subject: str = Field(description="A short, formal subject line for the leave application.")
    body: str = Field(
        description="The full formal leave application in English, 80 to 250 words, addressed to HR."
    )


class DailyInsight(BaseModel):
    """Feature 3: Daily Office Insight Summary (Admin and HR)."""

    headline: str = Field(description="One sentence that summarises today in the office.")
    highlights: list[str] = Field(description="2 to 4 positive or neutral facts about today.")
    concerns: list[str] = Field(description="0 to 4 issues that need attention today.")
    suggested_actions: list[str] = Field(description="1 to 4 practical actions for HR or Admin.")
