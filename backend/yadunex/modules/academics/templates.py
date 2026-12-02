"""Institute templates (FR-CFG-007): opinionated starting structures for each segment. Everything they create
is ordinary data that the institute can edit afterwards — no segment-specific code paths exist."""

from __future__ import annotations

from datetime import date, time

from django.db import transaction

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import DependencyConflict, ValidationFailed


def _periods(start_hour: int, start_min: int, lesson_minutes: int, layout: list[str]) -> list[dict]:
    """layout entries: "L" lesson, "B<minutes>" break."""
    out, h, m, n = [], start_hour, start_min, 0

    def add(minutes):
        nonlocal h, m
        total = h * 60 + m + minutes
        h, m = divmod(total, 60)

    for item in layout:
        start = time(h, m)
        if item == "L":
            n += 1
            add(lesson_minutes)
            out.append({"name": f"P{n}", "start_time": start, "end_time": time(h, m)})
        else:
            add(int(item[1:]))
            out.append(
                {
                    "name": "Break" if int(item[1:]) < 30 else "Lunch",
                    "start_time": start,
                    "end_time": time(h, m),
                    "is_break": True,
                }
            )
    return out


K12_SUBJECTS = [
    ("ENG", "English"),
    ("MATH", "Mathematics"),
    ("SCI", "Science"),
    ("SST", "Social Studies"),
    ("LANG2", "Second Language"),
    ("CS", "Computer Science"),
    ("PE", "Physical Education"),
    ("ART", "Art"),
]
TEMPLATES = {
    "k12": {
        "label": "K-12 school",
        "units": [("PRI", "Primary School", "school", None), ("SEC", "Secondary School", "school", None)],
        "programs": [
            {
                "unit": "PRI",
                "code": "PRIMARY",
                "name": "Primary (Grades 1–5)",
                "type": "grade_band",
                "structure": "annual",
                "levels": [f"Grade {i}" for i in range(1, 6)],
            },
            {
                "unit": "SEC",
                "code": "MIDDLE",
                "name": "Middle (Grades 6–8)",
                "type": "grade_band",
                "structure": "annual",
                "levels": [f"Grade {i}" for i in range(6, 9)],
            },
            {
                "unit": "SEC",
                "code": "SECONDARY",
                "name": "Secondary (Grades 9–12)",
                "type": "grade_band",
                "structure": "annual",
                "levels": [f"Grade {i}" for i in range(9, 13)],
            },
        ],
        "subjects": [(c, n, "activity" if c in ("PE", "ART") else "theory") for c, n in K12_SUBJECTS],
        "curriculum": {
            "PRIMARY": {"ENG": 6, "MATH": 6, "SCI": 4, "SST": 3, "LANG2": 4, "PE": 2, "ART": 2},
            "MIDDLE": {"ENG": 6, "MATH": 6, "SCI": 6, "SST": 5, "LANG2": 4, "CS": 2, "PE": 2},
            "SECONDARY": {"ENG": 5, "MATH": 7, "SCI": 8, "SST": 5, "CS": 3, "PE": 2},
        },
        "terms": ["Term 1", "Term 2"],
        "bell": (
            "School day",
            (1, 2, 3, 4, 5, 6),
            _periods(8, 0, 40, ["L", "L", "L", "B15", "L", "L", "L", "B30", "L", "L"]),
        ),
        "sections": ["A"],
        "terminology": {"academics.terminology.section": "Section", "academics.terminology.level": "Grade"},
    },
    "college": {
        "label": "College / university",
        "units": [
            ("FOE", "Faculty of Engineering", "faculty", None),
            ("CSE", "Department of Computer Science", "department", "FOE"),
        ],
        "programs": [
            {
                "unit": "CSE",
                "code": "BTECH-CSE",
                "name": "B.Tech Computer Science",
                "type": "degree",
                "structure": "semester",
                "levels": [f"Semester {i}" for i in range(1, 9)],
                "credits": 160,
            },
        ],
        "subjects": [
            ("CS101", "Programming Fundamentals", "theory"),
            ("CS101L", "Programming Lab", "lab"),
            ("MA101", "Engineering Mathematics I", "theory"),
            ("PH101", "Engineering Physics", "theory"),
            ("HS101", "Professional Communication", "theory"),
            ("CS201", "Data Structures", "theory"),
            ("MA201", "Discrete Mathematics", "theory"),
            ("CS202", "Database Systems", "theory"),
        ],
        "curriculum": {"BTECH-CSE": {"CS101": 4, "CS101L": 2, "MA101": 4, "PH101": 3, "HS101": 2}},
        "curriculum_level": 1,
        "terms": ["Odd Semester", "Even Semester"],
        "bell": ("Teaching day", (1, 2, 3, 4, 5), _periods(9, 0, 55, ["L", "L", "B15", "L", "L", "B45", "L", "L"])),
        "sections": ["A", "B"],
        "terminology": {"academics.terminology.section": "Division", "academics.terminology.level": "Semester"},
    },
    "coaching": {
        "label": "Coaching institute",
        "units": [("COMP", "Competitive Exams", "division", None)],
        "programs": [
            {
                "unit": "COMP",
                "code": "JEE-2Y",
                "name": "JEE Two-Year Program",
                "type": "batch",
                "structure": "modular",
                "levels": ["Year 1", "Year 2"],
            },
            {
                "unit": "COMP",
                "code": "NEET-2Y",
                "name": "NEET Two-Year Program",
                "type": "batch",
                "structure": "modular",
                "levels": ["Year 1", "Year 2"],
            },
        ],
        "subjects": [
            ("PHY", "Physics", "theory"),
            ("CHEM", "Chemistry", "theory"),
            ("MATH", "Mathematics", "theory"),
            ("BIO", "Biology", "theory"),
        ],
        "curriculum": {"JEE-2Y": {"PHY": 4, "CHEM": 4, "MATH": 4}, "NEET-2Y": {"PHY": 4, "CHEM": 4, "BIO": 4}},
        "terms": ["Phase 1", "Phase 2"],
        "bell": ("Morning batch", (1, 2, 3, 4, 5, 6), _periods(7, 0, 90, ["L", "B15", "L", "B15", "L"])),
        "sections": ["Morning-1"],
        "terminology": {"academics.terminology.section": "Batch", "academics.terminology.level": "Year"},
    },
}


def _year_bounds(today: date, start_month: int) -> tuple[str, date, date]:
    y = today.year if today.month >= start_month else today.year - 1
    start = date(y, start_month, 1)
    end_month = start_month - 1 or 12
    end_year = y + 1 if start_month != 1 else y
    import calendar

    end = date(end_year, end_month, calendar.monthrange(end_year, end_month)[1])
    return (f"{y}-{str(y + 1)[-2:]}" if start_month != 1 else str(y)), start, end


@transaction.atomic
def apply_template(code: str, *, create_sections: bool = True, today: date | None = None) -> dict:
    from yadunex.modules.academics import services as academics
    from yadunex.modules.academics.models import CurriculumSubject, CurriculumVersion, Program
    from yadunex.modules.department import services as departments
    from yadunex.platform_core.configuration import services as config
    from yadunex.platform_core.modules import services as modules
    from yadunex.platform_core.tenancy.models import Campus

    tpl = TEMPLATES.get(code)
    if tpl is None:
        raise ValidationFailed(
            errors=[{"field": "template", "code": "unknown", "message": f"Choose one of: {', '.join(TEMPLATES)}"}]
        )
    if Program.objects.exists():
        raise DependencyConflict(
            "This institute already has an academic structure; templates only apply to a fresh institute"
        )
    enabled = modules.enable("academics", with_dependencies=True)
    with_timetable = modules.is_entitled("timetable")
    if with_timetable:
        enabled += modules.enable("timetable", with_dependencies=False)

    for key, value in tpl["terminology"].items():
        config.set_value(key, value, reason=f"{tpl['label']} template")
    units = {}
    for ucode, name, utype, parent in tpl["units"]:
        units[ucode] = departments.create_unit(
            code=ucode, name=name, unit_type=utype, parent_id=units[parent].id if parent else None
        )
    subjects = {}
    for scode, name, stype in tpl["subjects"]:
        subjects[scode] = academics.create_subject(code=scode, name=name, subject_type=stype)
    programs = {}
    for p in tpl["programs"]:
        programs[p["code"]] = academics.create_program(
            org_unit_id=units[p["unit"]].id,
            code=p["code"],
            name=p["name"],
            program_type=p["type"],
            structure=p["structure"],
            duration_levels=len(p["levels"]),
            level_names=p["levels"],
            total_credits=p.get("credits"),
        )

    label, start, end = _year_bounds(today or date.today(), config.get("institute.academic_year_start_month"))
    from datetime import timedelta

    mid = start + (end - start) / 2  # term dates are inclusive: Term 2 starts the day after Term 1 ends
    year = academics.create_year(
        label=label,
        start_date=start,
        end_date=end,
        terms=[
            {"name": tpl["terms"][0], "start_date": start, "end_date": mid},
            {"name": tpl["terms"][1], "start_date": mid + timedelta(days=1), "end_date": end},
        ],
    )
    academics.set_current_year(year)
    for pcode, weekly in tpl["curriculum"].items():
        program = programs[pcode]
        cv = CurriculumVersion.objects.create(program=program, label=f"{label} curriculum", effective_from=start)
        levels = program.levels.all()
        if "curriculum_level" in tpl:
            levels = levels.filter(sequence=tpl["curriculum_level"])
        for level in levels:
            for scode, periods in weekly.items():
                CurriculumSubject.objects.create(
                    curriculum=cv, program_level=level, subject=subjects[scode], weekly_periods=periods
                )

    head = Campus.objects.filter(is_head_campus=True).first() or Campus.objects.first()
    sections = 0
    if create_sections and head:
        for pcode, program in programs.items():
            weekly = tpl["curriculum"].get(pcode, {})
            for level in program.levels.all():
                if "curriculum_level" in tpl and level.sequence != tpl["curriculum_level"]:
                    continue
                for suffix in tpl["sections"]:
                    section = academics.create_section(
                        campus_id=head.id,
                        academic_year_id=year.id,
                        program_level_id=level.id,
                        name=f"{level.name} {suffix}",
                    )
                    sections += 1
                    for scode, periods in weekly.items():
                        academics.add_offering(section, subject_id=subjects[scode].id, weekly_periods=periods)
    bells = 0
    if with_timetable:
        from yadunex.modules.timetable import services as timetable

        bell_name, days, periods = tpl["bell"]
        for campus in Campus.objects.exclude(status="archived"):
            timetable.create_period_template(campus_id=campus.id, name=bell_name, periods=periods, working_days=days)
            bells += 1
    summary = {
        "template": code,
        "modules_enabled": enabled,
        "org_units": len(units),
        "programs": len(programs),
        "subjects": len(subjects),
        "academic_year": label,
        "sections": sections,
        "bell_schedules": bells,
    }
    audit.record("academics.template.apply", "academics.template", code, changes=summary)
    return summary


def describe() -> list[dict]:
    return [
        {"code": k, "label": v["label"], "programs": [p["name"] for p in v["programs"]], "subjects": len(v["subjects"])}
        for k, v in TEMPLATES.items()
    ]
