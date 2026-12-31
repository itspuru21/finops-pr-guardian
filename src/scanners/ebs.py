import boto3
from datetime import datetime, timezone
from src.pricing import get_live_ebs_price
from src.time_utils import format_regional_time, format_age


def get_volume_name(tags: list | None) -> str:
    """Extract the 'Name' tag from an EBS volume if it exists."""
    if not tags:
        return "Unnamed"
    for tag in tags:
        if tag.get("Key") == "Name":
            return tag.get("Value", "Unnamed")
    return "Unnamed"


def scan_unattached_ebs(region: str | None = None) -> list[dict]:
    """Scan AWS for unattached ('available') EBS volumes with live regional pricing."""
    session = boto3.session.Session(region_name=region)
    active_region = session.region_name
    ec2 = session.client("ec2")

    response = ec2.describe_volumes(
        Filters=[{"Name": "status", "Values": ["available"]}]
    )

    findings = []
    now = datetime.now(timezone.utc)

    for vol in response.get("Volumes", []):
        vol_id = vol["VolumeId"]
        vol_type = vol["VolumeType"]
        size_gb = vol["Size"]
        create_time = vol["CreateTime"]

        created_str = format_regional_time(create_time, active_region)
        age_str = format_age(create_time, now)
        name = get_volume_name(vol.get("Tags"))

        rate, price_source = get_live_ebs_price(active_region, vol_type)
        monthly_cost = round(size_gb * rate, 4)

        findings.append({
            "resource_type": "EBS Volume",
            "resource_id": vol_id,
            "name": name,
            "region": active_region,
            "volume_type": vol_type,
            "size_gb": size_gb,
            "created_at": created_str,
            "age": age_str,
            "rate_per_gb_usd": rate,
            "price_source": price_source,
            "monthly_waste_usd": monthly_cost,
        })

    return findings


if __name__ == "__main__":
    results = scan_unattached_ebs()
    if not results:
        print("Clean! No unattached EBS volumes found.")
    else:
        print(f"Found {len(results)} unattached EBS volume(s):")
        for item in results:
            print(item)
