"""
Create realistic demo data for the Smart Office Management System.

Examples (PowerShell):
    python manage.py seed_demo_data
    python manage.py seed_demo_data --days 45
    python manage.py seed_demo_data --month 11 --year 2026
    python manage.py seed_demo_data --clear

Users that are created:
    1 Admin  (your own superuser, or demo_admin if there is none)
    1 HR     (hr01)
    2 Employees in every department, numbered in order:
        IT          -> emp01, emp02
        HR & Admin  -> emp03, emp04
        Marketing   -> emp05, emp06
        Finance     -> emp07, emp08
        Operations  -> emp09, emp10
"""
import calendar
import random
from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from faker import Faker

from accounts.models import CustomUser
from office.models import Attendance, LeaveRequest, MeetingRoom, RoomBooking, Task

DEMO_PASSWORD = "Demo@12345"

# Friday and Saturday are the weekend in Bangladesh (Monday=0 ... Sunday=6).
WEEKEND_DAYS = {4, 5}

# Full names are kept as (first, last) pairs for each gender, so a female
# first name never gets a male surname (and the other way round).
MALE_NAMES = [
    ("Arif", "Hossain"), ("Rakib", "Karim"), ("Tanvir", "Ahmed"), ("Nayeem", "Islam"),
    ("Rifat", "Rahman"), ("Sakib", "Hasan"), ("Fahim", "Chowdhury"), ("Imran", "Khan"),
    ("Mahmudul", "Hasan"), ("Shuvo", "Sarker"), ("Sagor", "Mia"), ("Akash", "Uddin"),
    ("Sadman", "Alam"), ("Rashed", "Talukder"), ("Mehedi", "Hasan"), ("Shakil", "Ahmed"),
]
FEMALE_NAMES = [
    ("Jannatul", "Ferdous"), ("Tasnim", "Akter"), ("Nusrat", "Jahan"), ("Sumaiya", "Sultana"),
    ("Farhana", "Yasmin"), ("Sadia", "Afrin"), ("Tanjila", "Akter"), ("Nabila", "Nahar"),
    ("Lamia", "Khatun"), ("Mim", "Akter"), ("Shirin", "Sultana"), ("Fatema", "Begum"),
    ("Sharmin", "Akter"), ("Israt", "Jahan"), ("Rumana", "Parvin"), ("Nasrin", "Nahar"),
]

DEPARTMENTS = [
    CustomUser.Department.IT,
    CustomUser.Department.HR_ADMIN,
    CustomUser.Department.MARKETING,
    CustomUser.Department.FINANCE,
    CustomUser.Department.OPERATIONS,
]

DESIGNATIONS = {
    CustomUser.Department.IT: ["Software Engineer", "Senior Software Engineer", "QA Engineer", "System Administrator", "UI/UX Designer"],
    CustomUser.Department.HR_ADMIN: ["Admin Officer", "Recruitment Executive", "Office Coordinator"],
    CustomUser.Department.MARKETING: ["Marketing Executive", "Digital Marketing Specialist", "Content Writer", "Brand Manager"],
    CustomUser.Department.FINANCE: ["Accountant", "Finance Executive", "Senior Accountant", "Payroll Officer"],
    CustomUser.Department.OPERATIONS: ["Operations Executive", "Supply Chain Officer", "Customer Support Executive", "Operations Manager"],
}

TASK_TITLES = {
    CustomUser.Department.IT: [
        "Fix login page bug on staff portal", "Set up automated database backup",
        "Update antivirus on office computers", "Write unit tests for payroll module",
        "Migrate file server to cloud storage", "Prepare server maintenance report",
    ],
    CustomUser.Department.HR_ADMIN: [
        "Organise new employee orientation", "Update office attendance policy",
        "Arrange annual team picnic", "Collect documents for staff ID cards",
    ],
    CustomUser.Department.MARKETING: [
        "Prepare Q4 marketing report", "Design Facebook campaign for winter sale",
        "Write blog post on company anniversary", "Analyse competitor pricing",
        "Plan product launch event", "Update company website banners",
    ],
    CustomUser.Department.FINANCE: [
        "Prepare monthly expense report", "Reconcile bank statements for October",
        "Process vendor payments", "Draft annual budget proposal", "Calculate staff overtime pay",
    ],
    CustomUser.Department.OPERATIONS: [
        "Audit warehouse inventory", "Negotiate delivery rates with courier",
        "Prepare customer complaint summary", "Update standard operating procedures",
        "Schedule vehicle maintenance",
    ],
}

LEAVE_REASONS = [
    "jor hoise, 2 din rest lagbe",
    "Family wedding in Chattogram.",
    "Need to visit my village for a family matter.",
    "Feeling unwell, doctor advised rest.",
    "amar baby er tika dite hobe",
    "Personal work at the bank and land office.",
    "matha betha, rest dorkar",
    "Attending my brother's university convocation.",
    "Moving to a new flat this week.",
    "pet kharap, office ashte parbo na",
]

ROOMS = [
    ("Conference Room A", 12),
    ("Conference Room B", 8),
    ("Board Room", 20),
    ("Focus Room", 4),
]

MEETING_PURPOSES = [
    "Weekly team meeting", "Client presentation", "Sprint planning", "Budget review",
    "Interview session", "Marketing brainstorm", "Training session", "Vendor meeting",
]


class Command(BaseCommand):
    help = "Seed demo users, attendance, rooms, bookings, tasks and leave requests."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30,
                            help="Number of past calendar days of attendance to create (default 30).")
        parser.add_argument("--month", type=int,
                            help="Create attendance for this month (1-12) instead of --days.")
        parser.add_argument("--year", type=int,
                            help="Year for --month (default: current year).")
        parser.add_argument("--per-department", type=int, default=2,
                            help="Employees in each department (default 2, so 10 in total).")
        parser.add_argument("--clear", action="store_true",
                            help="Delete existing demo users and all office data before seeding.")
        parser.add_argument("--seed", type=int, default=42,
                            help="Random seed, so the same command gives the same data.")

    # ------------------------------------------------------------------
    def handle(self, *args, **options):
        self.random = random.Random(options["seed"])
        self.faker = Faker("en_IN")
        self.faker.seed_instance(options["seed"])
        self.tz = timezone.get_current_timezone()
        self.today = timezone.localdate()
        self.now = timezone.localtime()

        days = self._working_days(options)
        if options["per_department"] < 1:
            raise CommandError("--per-department must be at least 1.")

        with transaction.atomic():
            if options["clear"]:
                self._clear()
            admin, hrs, employees = self._create_users(options["per_department"])
            staff = hrs + employees
            rooms = self._create_rooms()
            leave_days = self._create_leaves(staff, hrs, admin)
            attendance_count = self._create_attendance(staff, days, leave_days)
            booking_count = self._create_bookings(rooms, staff)
            task_count = self._create_tasks(employees, hrs)

        self.stdout.write(self.style.SUCCESS("Demo data is ready!"))
        self.stdout.write(f"  Users:       1 admin, {len(hrs)} HR, {len(employees)} employees")
        self.stdout.write(f"  Attendance:  {attendance_count} new rows over {len(days)} working day(s)"
                          f" ({days[0]:%d %b %Y} to {days[-1]:%d %b %Y})" if days else "  Attendance:  none")
        self.stdout.write(f"  Rooms:       {len(rooms)}, bookings created: {booking_count}")
        self.stdout.write(f"  Tasks:       {task_count} created")
        self.stdout.write(f"  Leaves:      {LeaveRequest.objects.count()} in total")
        self.stdout.write("")
        self.stdout.write(self.style.WARNING(f"Demo logins (password for all: {DEMO_PASSWORD})"))
        self.stdout.write(f"  Admin:    {admin.username}")
        self.stdout.write("  HR:       hr01")
        for department in DEPARTMENTS:
            names = ", ".join(e.username for e in employees if e.department == department)
            self.stdout.write(f"  Employee: {names}  ({department.label})")

    # ------------------------------------------------------------------
    def _working_days(self, options):
        if options["month"]:
            month = options["month"]
            year = options["year"] or self.today.year
            if not 1 <= month <= 12:
                raise CommandError("--month must be between 1 and 12.")
            last_day = calendar.monthrange(year, month)[1]
            start, end = date(year, month, 1), date(year, month, last_day)
            if start > self.today:
                raise CommandError("That month is in the future. Choose a past or current month.")
            end = min(end, self.today)
        else:
            if options["days"] < 1:
                raise CommandError("--days must be at least 1.")
            if options["year"]:
                raise CommandError("--year can only be used together with --month.")
            end = self.today
            start = self.today - timedelta(days=options["days"] - 1)

        days = []
        current = start
        while current <= end:
            if current.weekday() not in WEEKEND_DAYS:
                days.append(current)
            current += timedelta(days=1)
        return days

    def _aware(self, day, clock):
        return datetime.combine(day, clock, tzinfo=self.tz)

    # ------------------------------------------------------------------
    def _clear(self):
        RoomBooking.objects.all().delete()
        MeetingRoom.objects.all().delete()
        Task.objects.all().delete()
        LeaveRequest.objects.all().delete()
        Attendance.objects.all().delete()
        demo_users = CustomUser.objects.filter(is_superuser=False).filter(
            username__regex=r"^(demo_admin|hr\d{2}|emp\d{2,})$"
        )
        count = demo_users.count()
        demo_users.delete()
        self.stdout.write(f"Cleared office data and {count} demo user(s).")

    def _unique_name(self):
        """Pick an unused full name. About half the demo users are male and
        half female, and the first and last name always match the gender."""
        if not hasattr(self, "_name_pool"):
            male = self.random.sample(MALE_NAMES, k=len(MALE_NAMES))
            female = self.random.sample(FEMALE_NAMES, k=len(FEMALE_NAMES))
            pool = []
            while male or female:  # take turns: female, male, female, male ...
                if female:
                    pool.append(female.pop())
                if male:
                    pool.append(male.pop())
            self._name_pool = pool
        if self._name_pool:
            return self._name_pool.pop(0)
        # More users than names (only with a big --per-department): reuse a name.
        return self.random.choice(MALE_NAMES + FEMALE_NAMES)

    def _make_user(self, username, role, department, designation):
        first_name, last_name = self._unique_name()
        user, created = CustomUser.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "email": f"{username}@smartoffice.local",
                "role": role,
                "department": department,
                "designation": designation,
                "leave_balance": 15,
                "date_joined": timezone.now() - timedelta(days=self.random.randint(60, 900)),
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
        return user

    def _create_users(self, per_department):
        admin = CustomUser.objects.filter(is_superuser=True).first()
        if admin is None:
            admin = self._make_user("demo_admin", CustomUser.Role.ADMIN,
                                    CustomUser.Department.HR_ADMIN, "Office Administrator")
            admin.is_staff = True
            admin.save(update_fields=["is_staff"])
        hrs = [
            self._make_user("hr01", CustomUser.Role.HR, CustomUser.Department.HR_ADMIN, "HR Manager"),
        ]
        employees = []
        number = 1
        for department in DEPARTMENTS:
            designations = self.random.sample(DESIGNATIONS[department], k=len(DESIGNATIONS[department]))
            for index in range(per_department):
                designation = designations[index % len(designations)]
                employees.append(
                    self._make_user(f"emp{number:02d}", CustomUser.Role.EMPLOYEE, department, designation)
                )
                number += 1
        return admin, hrs, employees

    def _create_rooms(self):
        rooms = []
        for name, capacity in ROOMS:
            room, _ = MeetingRoom.objects.get_or_create(
                name=name, defaults={"capacity": capacity, "is_available": True}
            )
            rooms.append(room)
        return rooms

    # ------------------------------------------------------------------
    def _create_leaves(self, staff, hrs, admin):
        """About 8 leave requests. Returns {user_id: set(dates on approved leave)}."""
        leave_days = {}
        if LeaveRequest.objects.exists():
            for leave in LeaveRequest.objects.filter(status=LeaveRequest.Status.APPROVED):
                for offset in range(leave.total_days):
                    leave_days.setdefault(leave.employee_id, set()).add(leave.start_date + timedelta(days=offset))
            return leave_days

        candidates = self.random.sample(staff, k=min(8, len(staff)))
        for index, person in enumerate(candidates):
            length = self.random.choice([1, 1, 2, 2, 3])
            if index < 4:
                start = self.today - timedelta(days=self.random.randint(3, 25))
                status = self.random.choice([LeaveRequest.Status.APPROVED] * 3 + [LeaveRequest.Status.REJECTED])
            elif index < 5:
                start = self.today - timedelta(days=length - 1)  # on leave today
                status = LeaveRequest.Status.APPROVED
            else:
                start = self.today + timedelta(days=self.random.randint(1, 20))
                status = self.random.choice([LeaveRequest.Status.PENDING] * 3 + [LeaveRequest.Status.APPROVED])
            end = start + timedelta(days=length - 1)

            leave = LeaveRequest.objects.create(
                employee=person,
                leave_type=self.random.choice(LeaveRequest.LeaveType.values),
                start_date=start,
                end_date=end,
                reason=self.random.choice(LEAVE_REASONS),
                status=status,
            )
            age = self.random.randint(0, 6) if status == LeaveRequest.Status.PENDING else self.random.randint(1, 30)
            LeaveRequest.objects.filter(pk=leave.pk).update(created_at=timezone.now() - timedelta(days=age))

            if status == LeaveRequest.Status.APPROVED and person.leave_balance >= length:
                person.leave_balance -= length
                person.save(update_fields=["leave_balance"])
                for offset in range(length):
                    leave_days.setdefault(person.id, set()).add(start + timedelta(days=offset))
        return leave_days

    # ------------------------------------------------------------------
    def _create_attendance(self, staff, days, leave_days):
        created = 0
        office_start = Attendance.office_start_time()
        for day in days:
            is_today = day == self.today
            for person in staff:
                if day in leave_days.get(person.id, set()):
                    continue
                if self.random.random() < 0.04:  # absent without leave
                    continue
                if Attendance.objects.filter(user=person, date=day).exists():
                    continue

                if self.random.random() < 0.15:  # about 15% late
                    minutes_after = self.random.randint(1, 75)
                    start_minutes = office_start.hour * 60 + office_start.minute + minutes_after
                else:
                    start_minutes = self.random.randint(8 * 60 + 40, office_start.hour * 60 + office_start.minute)
                check_in = self._aware(day, time(start_minutes // 60, start_minutes % 60, self.random.randint(0, 59)))

                if is_today and check_in > self.now:
                    continue  # this person has not arrived yet today

                check_out = None
                if not is_today and self.random.random() > 0.05:  # about 5% missed check-out
                    end_minutes = self.random.randint(17 * 60 + 15, 19 * 60 + 15)
                    check_out = self._aware(day, time(end_minutes // 60, end_minutes % 60, self.random.randint(0, 59)))

                Attendance.objects.create(user=person, check_in=check_in, check_out=check_out)
                created += 1
        return created

    # ------------------------------------------------------------------
    def _create_bookings(self, rooms, staff):
        if RoomBooking.objects.filter(date__gte=self.today).exists():
            return 0
        created = 0
        slots = [(time(9, 30), time(10, 30)), (time(11, 0), time(12, 0)), (time(12, 30), time(13, 30)),
                 (time(14, 0), time(15, 0)), (time(15, 30), time(16, 30)), (time(16, 30), time(17, 30))]
        for offset in range(0, 7):
            day = self.today + timedelta(days=offset)
            if day.weekday() in WEEKEND_DAYS:
                continue
            for room in rooms:
                for start, end in self.random.sample(slots, k=self.random.randint(0, 3)):
                    if day == self.today and start <= self.now.time():
                        continue
                    RoomBooking.objects.create(
                        room=room,
                        booked_by=self.random.choice(staff),
                        date=day,
                        start_time=start,
                        end_time=end,
                        purpose=self.random.choice(MEETING_PURPOSES),
                    )
                    created += 1
        return created

    # ------------------------------------------------------------------
    def _create_tasks(self, employees, hrs):
        if Task.objects.exists():
            return 0
        total = len(employees) * self.random.randint(3, 4)  # about 3-4 tasks per employee
        for _ in range(total):
            assignee = self.random.choice(employees)
            title = self.random.choice(TASK_TITLES[assignee.department])
            deadline = self.today + timedelta(days=self.random.randint(-15, 20))
            if deadline < self.today:
                status = self.random.choice([Task.Status.DONE] * 3 + [Task.Status.IN_PROGRESS, Task.Status.PENDING])
            else:
                status = self.random.choice([Task.Status.PENDING, Task.Status.PENDING, Task.Status.IN_PROGRESS, Task.Status.DONE])
            checklist = "\n".join(f"[ ] {self.faker.sentence(nb_words=6).rstrip('.')}" for _ in range(3))
            Task.objects.create(
                title=title,
                description=f"{self.faker.paragraph(nb_sentences=2)}\n\nChecklist:\n{checklist}",
                assigned_to=assignee,
                assigned_by=self.random.choice(hrs),
                deadline=deadline,
                status=status,
            )
        return total
