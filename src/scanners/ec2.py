import boto3
from datetime import datetime, timedelta, timezone
from src.pricing import get_live_ec2_price, HOURS_PER_MONTH
from src.time_utils import format_regional_time, format_age


def get_instance_name(tags: list | None) -> str:
    """Extract the 'Name' tag from an EC2 instance if it exists."""
    if not tags:
        return "Unnamed"
    for tag in tags:
        if tag.get("Key") == "Name":
            return tag.get("Value", "Unnamed")
    return "Unnamed"


def get_average_cpu(cloudwatch_client, instance_id: str, lookback_days: int = 7) -> float | None:
    """Fetch the average CPUUtilization (%) for an EC2 instance over the last N days."""
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(days=lookback_days)

    response = cloudwatch_client.get_metric_statistics(
        Namespace="AWS/EC2",
        MetricName="CPUUtilization",
        Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        StartTime=start_time,
        EndTime=end_time,
        Period=86400,  # 1-day buckets
        Statistics=["Average"],
    )

    datapoints = response.get("Datapoints", [])
    if not datapoints:
        return None

    avg_cpu = sum(dp["Average"] for dp in datapoints) / len(datapoints)
    return round(avg_cpu, 2)


def scan_zombie_ec2(
    region: str | None = None,
    cpu_threshold: float = 5.0,
    lookback_days: int = 7,
) -> list[dict]:
    """Scan AWS for running EC2 instances with average CPU below cpu_threshold."""
    session = boto3.session.Session(region_name=region)
    active_region = session.region_name
    ec2 = session.client("ec2")
    cloudwatch = session.client("cloudwatch")

    response = ec2.describe_instances(
        Filters=[{"Name": "instance-state-name", "Values": ["running"]}]
    )

    findings = []
    now = datetime.now(timezone.utc)

    for reservation in response.get("Reservations", []):
        for inst in reservation.get("Instances", []):
            instance_id = inst["InstanceId"]
            instance_type = inst["InstanceType"]
            launch_time = inst["LaunchTime"]
            name = get_instance_name(inst.get("Tags"))

            # AWS sets Platform='windows' only for Windows instances; Linux omits it
            os_type = "Windows" if inst.get("Platform") == "windows" else "Linux"

            avg_cpu = get_average_cpu(cloudwatch, instance_id, lookback_days)
            if avg_cpu is not None and avg_cpu < cpu_threshold:
                hourly_rate, price_source = get_live_ec2_price(
                    active_region, instance_type, os_type
                )
                monthly_cost = round(hourly_rate * HOURS_PER_MONTH, 2)

                findings.append({
                    "resource_type": "EC2 Instance",
                    "resource_id": instance_id,
                    "name": name,
                    "region": active_region,
                    "instance_type": instance_type,
                    "os": os_type,
                    "avg_cpu_percent": avg_cpu,
                    "created_at": format_regional_time(launch_time, active_region),
                    "age": format_age(launch_time, now),
                    "hourly_rate_usd": hourly_rate,
                    "price_source": price_source,
                    "monthly_waste_usd": monthly_cost,
                })

    return findings


if __name__ == "__main__":
    results = scan_zombie_ec2()
    if not results:
        print("Clean! No zombie EC2 instances found.")
    else:
        print(f"Found {len(results)} zombie EC2 instance(s):")
        for item in results:
            print(item)
