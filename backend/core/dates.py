"""Clinic calendar shared by patient and visit validation."""

from datetime import datetime
from zoneinfo import ZoneInfo


# Today's date in India, used for visits, queue and age checks.
def clinic_today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()
