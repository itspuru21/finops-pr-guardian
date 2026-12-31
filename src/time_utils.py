from datetime import datetime, timezone
from zoneinfo import ZoneInfo

# Maps AWS regions to their physical IANA timezone (handles DST automatically)
REGION_TIMEZONES = {
    "ap-south-1": "Asia/Kolkata",      # Mumbai (IST, +05:30)
    "ap-south-2": "Asia/Kolkata",      # Hyderabad (IST, +05:30)
    "ap-southeast-1": "Asia/Singapore",
    "ap-northeast-1": "Asia/Tokyo",
    "us-east-1": "America/New_York",   # N. Virginia
    "us-east-2": "America/New_York",   # Ohio
    "us-west-1": "America/Los_Angeles",
    "us-west-2": "America/Los_Angeles",
    "eu-west-1": "Europe/Dublin",
    "eu-west-2": "Europe/London",
    "eu-central-1": "Europe/Berlin",
    "me-south-1": "Asia/Bahrain",
    "sa-east-1": "America/Sao_Paulo",
}


def format_regional_time(dt: datetime, region: str | None) -> str:
    """Convert a UTC datetime to the AWS region's local 12-hour AM/PM time."""
    tz_name = REGION_TIMEZONES.get(region or "", "UTC")
    local_dt = dt.astimezone(ZoneInfo(tz_name))
    return local_dt.strftime("%Y-%m-%d %I:%M %p %Z")


def format_age(create_time: datetime, now: datetime | None = None) -> str:
    """Format duration down to days, hours, and minutes (e.g., '3d 4h 12m')."""
    if now is None:
        now = datetime.now(timezone.utc)
    total_minutes = int((now - create_time).total_seconds() // 60)
    days, remainder = divmod(total_minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    return f"{days}d {hours}h {minutes}m"
