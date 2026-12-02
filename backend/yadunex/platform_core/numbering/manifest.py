from yadunex.platform_core.common.modules import ModuleManifest, Setting

_SCHEMA = {
    "type": "object",
    "required": ["pattern"],
    "properties": {
        "pattern": {"type": "string", "minLength": 1, "maxLength": 64, "pattern": ".*\\{SEQ(:[1-9])?\\}.*"},
        "reset": {"type": "string", "enum": ["never", "yearly"]},
        "per_campus": {"type": "boolean"},
    },
    "additionalProperties": False,
}


def _seq(code, pattern, *, reset="yearly", per_campus=True, description=""):
    return Setting(
        f"numbering.{code}",
        _SCHEMA,
        {"pattern": pattern, "reset": reset, "per_campus": per_campus},
        scopes=("institute",),
        description=description,
    )


MANIFESTS = [
    ModuleManifest(
        code="numbering",
        name="Numbering sequences",
        tier="platform",
        toggleable=False,
        depends_on={"institute": "hard"},
        settings=(
            _seq("admission_no", "{CAMPUS}/{YYYY}/{SEQ:5}", description="Student admission numbers"),
            _seq("application_no", "APP/{YYYY}/{SEQ:5}", per_campus=False, description="Admission application numbers"),
            _seq("employee_no", "EMP{SEQ:4}", reset="never", per_campus=False, description="Faculty & staff numbers"),
        ),
    ),
]
