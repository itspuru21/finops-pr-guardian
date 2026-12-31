import json
from functools import lru_cache
import boto3
from botocore.exceptions import ClientError

# EBS Volumes Section

# Fallback rates (USD per GB-month) used only if Pricing API is unreachable
FALLBACK_EBS_RATES = {
    "gp3": 0.08,
    "gp2": 0.10,
    "io1": 0.125,
    "io2": 0.125,
    "st1": 0.045,
    "sc1": 0.015,
    "standard": 0.05,
}


@lru_cache(maxsize=64)
def get_live_ebs_price(region: str, volume_type: str) -> tuple[float, str]:
    """
    Fetch the live On-Demand USD/GB-month price for an EBS volume type in a specific region.
    Returns: (price_per_gb, source) where source is 'live' or 'fallback'.
    """
    # AWS Pricing API endpoints are hosted in us-east-1, eu-central-1, and ap-south-1
    pricing_client = boto3.client("pricing", region_name="ap-south-1")

    try:
        response = pricing_client.get_products(
            ServiceCode="AmazonEC2",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "Storage"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
                {"Type": "TERM_MATCH", "Field": "volumeApiName", "Value": volume_type},
            ],
            MaxResults=1,
        )

        price_list = response.get("PriceList", [])
        if price_list:
            product_data = json.loads(price_list[0])
            on_demand_terms = product_data.get("terms", {}).get("OnDemand", {})
            for term in on_demand_terms.values():
                for dimension in term.get("priceDimensions", {}).values():
                    usd_price = float(dimension["pricePerUnit"]["USD"])
                    return usd_price, "live"

    except (ClientError, KeyError, ValueError) as exc:
        print(f"[warn] Live pricing lookup failed for {volume_type} in {region}: {exc}")

    return FALLBACK_EBS_RATES.get(volume_type, 0.08), "fallback"


# EIP Section

HOURS_PER_MONTH = 730
FALLBACK_EIP_HOURLY_USD = 0.005

@lru_cache(maxsize=64)
def get_live_eip_price(region: str) -> tuple[float, str]:
    """
    Fetch the live hourly USD price for an idle Elastic IP (Public IPv4) in a region.
    Returns: (hourly_rate_usd, source) where source is 'live' or 'fallback'.
    """
    pricing_client = boto3.client("pricing", region_name="ap-south-1")

    try:
        response = pricing_client.get_products(
            ServiceCode="AmazonVPC",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "IP Address"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
            ],
            MaxResults=10,
        )

        for item in response.get("PriceList", []):
            product_data = json.loads(item)
            attrs = product_data.get("product", {}).get("attributes", {})
            # Match the Idle Public IPv4 meter
            if "IdleAddress" in attrs.get("usagetype", ""):
                on_demand_terms = product_data.get("terms", {}).get("OnDemand", {})
                for term in on_demand_terms.values():
                    for dimension in term.get("priceDimensions", {}).values():
                        usd_price = float(dimension["pricePerUnit"]["USD"])
                        if usd_price > 0:
                            return usd_price, "live"

    except (ClientError, KeyError, ValueError) as exc:
        print(f"[warn] Live EIP pricing lookup failed in {region}: {exc}")

    return FALLBACK_EIP_HOURLY_USD, "fallback"


# EC2 Section

@lru_cache(maxsize=128)
def get_live_ec2_price(
    region: str, instance_type: str, operating_system: str = "Linux"
) -> tuple[float, str]:
    """
    Fetch the live On-Demand hourly USD price for an EC2 instance type in a region.
    Returns: (hourly_rate_usd, source) where source is 'live' or 'fallback'.
    """
    pricing_client = boto3.client("pricing", region_name="ap-south-1")

    try:
        response = pricing_client.get_products(
            ServiceCode="AmazonEC2",
            Filters=[
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": operating_system},
                {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
                {"Type": "TERM_MATCH", "Field": "capacitystatus", "Value": "Used"},
            ],
            MaxResults=1,
        )

        price_list = response.get("PriceList", [])
        if price_list:
            product_data = json.loads(price_list[0])
            on_demand_terms = product_data.get("terms", {}).get("OnDemand", {})
            for term in on_demand_terms.values():
                for dimension in term.get("priceDimensions", {}).values():
                    usd_price = float(dimension["pricePerUnit"]["USD"])
                    if usd_price > 0:
                        return usd_price, "live"

    except (ClientError, KeyError, ValueError) as exc:
        print(f"[warn] Live EC2 pricing lookup failed for {instance_type} in {region}: {exc}")

    return 0.0, "fallback"
