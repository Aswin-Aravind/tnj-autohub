"""
Module 2: Tamper-Proof Attendance Services
- Server-side IST watermark (DD-MMM-YYYY HH:MM:SS IST + Super Admin Name) via Pillow
- Exact SHA-256 + perceptual dHash duplicate photo rejection
- Haversine GPS distance validation against garage / branch coordinates
- Employee attendance audit enforcement (>24 hours requires edit_reason)
"""

from __future__ import annotations

import hashlib
import math
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from .models import (
    AttendanceEditLog,
    AttendanceRecord,
    Branch,
    Employee,
    SuperAdminAttendance,
)
from .push_services import actor_label, dispatch_push_notification

IST = ZoneInfo("Asia/Kolkata")
DHASH_MAX_HAMMING_DISTANCE = 6


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in meters between two GPS coordinates."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c


def compute_dhash_hex(pil_img: Image.Image) -> str:
    """Compute a 64-bit difference perceptual hash (dHash) robust to resizes/crops."""
    gray = pil_img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    bits = 0
    bit_index = 0
    for row in range(8):
        offset = row * 9
        for col in range(8):
            if pixels[offset + col] > pixels[offset + col + 1]:
                bits |= 1 << bit_index
            bit_index += 1
    return f"{bits:016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def apply_ist_watermark(
    pil_img: Image.Image, display_name: str, ist_dt
) -> ContentFile:
    """Burn server IST timestamp & Super Admin name cleanly onto the selfie corner."""
    img = pil_img.convert("RGB")
    max_w = 1280
    if img.width > max_w:
        ratio = max_w / float(img.width)
        img = img.resize((max_w, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = ImageFont.load_default()

    line1 = f"T&J AUTOHUB | {display_name}"
    line2 = ist_dt.strftime("%d-%b-%Y %H:%M:%S IST")

    bbox1 = draw.textbbox((0, 0), line1, font=font)
    bbox2 = draw.textbbox((0, 0), line2, font=font)
    text_w = max(bbox1[2] - bbox1[0], bbox2[2] - bbox2[0])
    line_h = max(bbox1[3] - bbox1[1], bbox2[3] - bbox2[1], 12)

    pad_x = 12
    pad_y = 8
    box_w = text_w + pad_x * 2
    box_h = line_h * 2 + pad_y * 2 + 6

    margin = 14
    x1 = max(margin, img.width - box_w - margin)
    y1 = max(margin, img.height - box_h - margin)
    x2 = min(img.width - margin, x1 + box_w)
    y2 = min(img.height - margin, y1 + box_h)

    draw.rounded_rectangle([x1, y1, x2, y2], radius=8, fill=(9, 9, 11, 210))
    draw.text((x1 + pad_x, y1 + pad_y), line1, font=font, fill=(250, 204, 21, 255))
    draw.text(
        (x1 + pad_x, y1 + pad_y + line_h + 4),
        line2,
        font=font,
        fill=(255, 255, 255, 255),
    )

    combined = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    buf = BytesIO()
    combined.save(buf, format="JPEG", quality=88)
    buf.seek(0)
    filename = f"sa_{ist_dt.strftime('%Y%m%d_%H%M%S')}.jpg"
    return ContentFile(buf.read(), name=filename)


@transaction.atomic
def submit_super_admin_selfie(
    *,
    user,
    image_file,
    latitude: Decimal | None = None,
    longitude: Decimal | None = None,
    branch_id: int | None = None,
    notes: str = "",
) -> SuperAdminAttendance:
    raw_bytes = image_file.read()
    if not raw_bytes:
        raise ValidationError("Empty selfie file received.")

    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    if SuperAdminAttendance.all_objects.filter(sha256_hash=sha256_hash).exists():
        raise ValidationError(
            "Duplicate photo blocked: this exact selfie was already submitted earlier."
        )

    try:
        pil_img = ImageOps.exif_transpose(Image.open(BytesIO(raw_bytes)))
        pil_img.load()
    except (UnidentifiedImageError, OSError):
        raise ValidationError("Invalid image file. Capture a fresh live camera selfie.")

    dhash = compute_dhash_hex(pil_img)
    for existing_dhash in SuperAdminAttendance.all_objects.values_list(
        "dhash", flat=True
    ):
        if existing_dhash and hamming_distance_hex(dhash, existing_dhash) <= DHASH_MAX_HAMMING_DISTANCE:
            raise ValidationError(
                "Duplicate or near-identical photo blocked. Take a brand new live selfie."
            )

    branch = (
        Branch.objects.filter(id=branch_id, is_active=True).first()
        if branch_id
        else Branch.objects.filter(is_headquarters=True, is_active=True).first()
    )

    target_lat = float(branch.garage_lat) if (branch and branch.garage_lat is not None) else settings.GARAGE_LAT
    target_lng = float(branch.garage_lng) if (branch and branch.garage_lng is not None) else settings.GARAGE_LNG
    radius_m = float(
        branch.garage_radius_meters
        if (branch and branch.garage_radius_meters)
        else settings.GARAGE_RADIUS_METERS
    )

    distance_meters: float | None = None
    if latitude is None or longitude is None:
        gps_status = SuperAdminAttendance.GpsStatus.GPS_UNAVAILABLE
        if settings.GARAGE_STRICT_GPS:
            raise ValidationError(
                "Strict GPS mode is enabled: allow location access before submitting attendance."
            )
    else:
        distance_meters = round(
            haversine_meters(float(latitude), float(longitude), target_lat, target_lng),
            1,
        )
        if distance_meters > radius_m:
            gps_status = SuperAdminAttendance.GpsStatus.OUTSIDE_GARAGE
            if settings.GARAGE_STRICT_GPS:
                raise ValidationError(
                    f"Attendance blocked: you are {distance_meters:.0f}m from the garage (allowed {radius_m:.0f}m)."
                )
        else:
            gps_status = SuperAdminAttendance.GpsStatus.ON_SITE

    server_now = timezone.now()
    ist_now = server_now.astimezone(IST)
    display_name = actor_label(user)
    watermarked_file = apply_ist_watermark(pil_img, display_name, ist_now)

    record = SuperAdminAttendance.objects.create(
        user=user,
        branch=branch,
        selfie=watermarked_file,
        sha256_hash=sha256_hash,
        dhash=dhash,
        latitude=latitude,
        longitude=longitude,
        distance_meters=distance_meters,
        gps_status=gps_status,
        server_ist_timestamp=server_now,
        notes=notes[:200],
    )

    if gps_status in {
        SuperAdminAttendance.GpsStatus.OUTSIDE_GARAGE,
        SuperAdminAttendance.GpsStatus.GPS_UNAVAILABLE,
    }:
        dist_txt = (
            f" ({distance_meters:.0f}m from garage)"
            if distance_meters is not None
            else " (GPS denied/unavailable)"
        )
        dispatch_push_notification(
            title=f"Partner Attendance Alert: {display_name}",
            body=f"Selfie marked {record.get_gps_status_display()}{dist_txt}",
            event_type="ATTENDANCE_ALERT",
            url="/",
            branch_id=branch.id if branch else None,
            is_alert_or_billing=True,
        )

    return record


@transaction.atomic
def mark_employee_attendance(
    *,
    employee: Employee,
    target_date,
    new_status: str,
    notes: str = "",
    edit_reason: str = "",
    marked_by=None,
) -> tuple[AttendanceRecord, bool]:
    existing = AttendanceRecord.objects.filter(
        employee=employee, date=target_date
    ).first()
    today_ist = timezone.now().astimezone(IST).date()
    is_past_over_24h = target_date < today_ist and (
        existing is None
        or (
            existing.created_at is not None
            and (timezone.now() - existing.created_at).total_seconds() > 86400
        )
        or (today_ist - target_date).days >= 2
    )

    if existing:
        changing_status = existing.status != new_status
        if is_past_over_24h and changing_status and not edit_reason.strip():
            raise ValidationError(
                "Editing attendance older than 24 hours requires a short audit reason."
            )
        prev_status = existing.status
        existing.status = new_status
        existing.notes = notes
        existing.marked_by = marked_by
        if not existing.branch_id and employee.branch_id:
            existing.branch_id = employee.branch_id
        existing.save()
        if changing_status and (edit_reason.strip() or is_past_over_24h):
            AttendanceEditLog.objects.create(
                attendance=existing,
                previous_status=prev_status,
                new_status=new_status,
                edit_reason=edit_reason.strip() or "Same-cycle correction",
                edited_by=marked_by,
            )
        return existing, False

    rec = AttendanceRecord.objects.create(
        employee=employee,
        branch=employee.branch,
        date=target_date,
        status=new_status,
        notes=notes,
        marked_by=marked_by,
    )
    if edit_reason.strip():
        AttendanceEditLog.objects.create(
            attendance=rec,
            previous_status="NONE",
            new_status=new_status,
            edit_reason=edit_reason.strip(),
            edited_by=marked_by,
        )
    return rec, True
