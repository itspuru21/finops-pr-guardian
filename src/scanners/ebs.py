import boto3
from datetime import datetime, timezone

# Approximate monthly USD cost per GB by EBS volume type (baseline rates)
EBS_COST_PER_GB = {
    "gp3": 0.08,
    "gp2": 0.10,
    "io1": 0.125,
    "io2": 0.125,
    "st1": 0.045,
    "sc1": 0.015,
    "standard": 0.05,
}


def get_volume_name(tags: list | None) -> str:
    """Extract the 'Name' tag from an EBS volume if it exists."""
    if not tags:
        return "Unnamed"
    for tag in tags:
        if tag.get("Key") == "Name":
            return tag.get("Value", "Unnamed")
    return "Unnamed"


def scan_unattached_ebs(region: str | None = None) -> list[dict]:
    """Scan AWS for unattached ('available') EBS volumes and estimate monthly waste."""
    ec2 = boto3.client("ec2", region_name=region)

    # Filter directly on the AWS side so we only pull unattached volumes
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
        age_days = (now - create_time).days
        name = get_volume_name(vol.get("Tags"))

        rate = EBS_COST_PER_GB.get(vol_type, 0.08)
        monthly_cost = round(size_gb * rate, 2)

        findings.append({
            "resource_type": "EBS Volume",
            "resource_id": vol_id,
            "name": name,
            "details": f"{size_gb} GB ({vol_type}), age: {age_days}d",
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
