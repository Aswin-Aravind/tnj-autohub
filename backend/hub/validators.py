import re
from django.core.exceptions import ValidationError

VALID_INDIAN_STATE_CODES = (
    "AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|"
    "MH|ML|MN|MP|MZ|NL|OD|OR|PB|PY|RJ|SK|TG|TN|TR|TS|UA|UK|UP|WB"
)

# State/UT format: e.g. KL07AB1234, KL07A1234, KL071234, MH12ABC1234, DL1CAB1234
STATE_PLATE_RE = re.compile(
    rf"^(?:DL(?:0[1-9]|[1-9][0-9]|[1-9])[A-Z]{{1,3}}(?!0000)[0-9]{{4}}|"
    rf"(?:{VALID_INDIAN_STATE_CODES})(?:0[1-9]|[1-9][0-9])[A-Z]{{0,3}}(?!0000)[0-9]{{4}})$"
)

# Bharat (BH) National Series format: e.g. 22BH1234AA, 24BH0001A
BH_PLATE_RE = re.compile(r"^(?:0[1-9]|[1-9][0-9])BH(?!0000)[0-9]{4}[A-Z]{1,2}$")


def validate_indian_plate(raw_plate: str) -> str:
    """Validate strict Indian registration plates with zero spaces or special characters."""
    if not isinstance(raw_plate, str) or not raw_plate:
        raise ValidationError("Vehicle registration number is required.")

    if not re.fullmatch(r"[A-Za-z0-9]+", raw_plate):
        raise ValidationError(
            "Enter only letters and numbers with no spaces, hyphens, commas, colons, or special characters."
        )

    plate = raw_plate.upper()
    if STATE_PLATE_RE.fullmatch(plate) or BH_PLATE_RE.fullmatch(plate):
        return plate

    raise ValidationError(
        "Enter a valid Indian registration number (e.g. KL07AB1234, DL1CAB1234, or 23BH1234AB)."
    )
