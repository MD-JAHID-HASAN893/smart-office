"""
Reset leave balances from the command line.

    python manage.py reset_leave_balances          # only users from an old year
    python manage.py reset_leave_balances --all    # everyone back to 15 now
"""
from django.core.management.base import BaseCommand

from accounts.leave_reset import reset_all_now, reset_for_new_year
from accounts.models import ANNUAL_LEAVE_DAYS


class Command(BaseCommand):
    help = "Reset leave balances to the yearly amount (15 days)."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true",
                            help="Reset every user now, even if already reset this year.")

    def handle(self, *args, **options):
        count = reset_all_now() if options["all"] else reset_for_new_year()
        self.stdout.write(self.style.SUCCESS(
            f"{count} user(s) now have {ANNUAL_LEAVE_DAYS} leave day(s)."
        ))
