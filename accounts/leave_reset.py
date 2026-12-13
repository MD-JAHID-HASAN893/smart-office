"""
Yearly leave reset.

Every user gets ANNUAL_LEAVE_DAYS (15) leave days per year. Old leave requests
(the history) are never deleted; only the balance number goes back to 15.

How the automatic reset works (no cron or Task Scheduler needed):
    Each user has `leave_balance_year`. The YearlyLeaveResetMiddleware calls
    reset_for_new_year() on the first request it sees in a new year. Every user
    whose leave_balance_year is older than this year gets 15 days again.
"""
from django.db import transaction
from django.utils import timezone

from .models import ANNUAL_LEAVE_DAYS, CustomUser


def reset_for_new_year(year=None):
    """Give 15 days to every user whose balance is from an older year.
    Returns how many users were reset. Safe to call many times."""
    year = year or timezone.localdate().year
    return CustomUser.objects.filter(leave_balance_year__lt=year).update(
        leave_balance=ANNUAL_LEAVE_DAYS,
        leave_balance_year=year,
    )


def reset_all_now():
    """Admin button: set every user's balance to 15 right now."""
    year = timezone.localdate().year
    with transaction.atomic():
        return CustomUser.objects.update(
            leave_balance=ANNUAL_LEAVE_DAYS,
            leave_balance_year=year,
        )


class YearlyLeaveResetMiddleware:
    """Checks once per year (per running server) if balances must be reset."""

    _checked_year = None

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        year = timezone.localdate().year
        if YearlyLeaveResetMiddleware._checked_year != year:
            reset_for_new_year(year)
            YearlyLeaveResetMiddleware._checked_year = year
        return self.get_response(request)
