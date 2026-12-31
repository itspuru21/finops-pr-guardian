import boto3
from src.pricing import get_live_eip_price, HOURS_PER_MONTH


def get_eip_name(tags: list | None) -> str:
    """Extract the 'Name' tag from an Elastic IP if it exists."""
    if not tags:
        return "Unnamed"
    for tag in tags:
        if tag.get("Key") == "Name":
            return tag.get("Value", "Unnamed")
    return "Unnamed"


def scan_idle_eips(region: str | None = None) -> list[dict]:
    """Scan AWS for unassociated (idle) Elastic IPs with live regional pricing."""
    session = boto3.session.Session(region_name=region)
    active_region = session.region_name
    ec2 = session.client("ec2")

    response = ec2.describe_addresses()
    hourly_rate, price_source = get_live_eip_price(active_region)
    monthly_cost = round(hourly_rate * HOURS_PER_MONTH, 2)

    findings = []

    for addr in response.get("Addresses", []):
        # If 'AssociationId' is missing, the Elastic IP is unattached (idle)
        if "AssociationId" not in addr:
            alloc_id = addr.get("AllocationId", "Unknown")
            public_ip = addr.get("PublicIp", "Unknown")
            name = get_eip_name(addr.get("Tags"))

            findings.append({
                "resource_type": "Elastic IP",
                "resource_id": alloc_id,
                "name": name,
                "region": active_region,
                "public_ip": public_ip,
                "created_at": "N/A",
                "age": "N/A",
                "hourly_rate_usd": hourly_rate,
                "price_source": price_source,
                "monthly_waste_usd": monthly_cost,
            })

    return findings


if __name__ == "__main__":
    results = scan_idle_eips()
    if not results:
        print("Clean! No idle Elastic IPs found.")
    else:
        print(f"Found {len(results)} idle Elastic IP(s):")
        for item in results:
            print(item)
