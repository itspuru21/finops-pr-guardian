import os
import sys
from datetime import datetime, timezone
from github import Auth, Github, GithubException
from tabulate import tabulate

from src.scanners.ebs import scan_unattached_ebs
from src.scanners.eip import scan_idle_eips
from src.scanners.ec2 import scan_zombie_ec2
from src.time_utils import format_regional_time


def run_all_scanners(region: str | None = None, cpu_threshold: float = 5.0) -> list[dict]:
    """Run all AWS FinOps scanners and combine findings into a single list."""
    findings = []
    findings.extend(scan_unattached_ebs(region=region))
    findings.extend(scan_idle_eips(region=region))
    findings.extend(scan_zombie_ec2(region=region, cpu_threshold=cpu_threshold))
    return findings


def build_markdown_report(findings: list[dict], region: str) -> tuple[str, float]:
    """Generate a clean Markdown FinOps report and return (markdown_text, total_monthly_waste)."""
    now = datetime.now(timezone.utc)
    scan_time = format_regional_time(now, region)
    total_monthly = round(sum(item["monthly_waste_usd"] for item in findings), 2)
    total_annual = round(total_monthly * 12, 2)

    headers = [
        "Type",
        "Resource ID",
        "Name",
        "Created / Launched",
        "Age",
        "Monthly Waste (USD)",
        "Price Source",
    ]
    rows = [
        [
            item["resource_type"],
            f"`{item['resource_id']}`",
            item["name"],
            item["created_at"],
            item["age"],
            f"${item['monthly_waste_usd']:.2f}",
            item["price_source"],
        ]
        for item in findings
    ]

    table_md = tabulate(rows, headers=headers, tablefmt="github")

    report = (
        f"# AWS FinOps Audit Report\n\n"
        f"**Region:** `{region}`  \n"
        f"**Scan Time:** {scan_time}  \n"
        f"**Total Idle Resources Found:** {len(findings)}  \n"
        f"**Estimated Monthly Waste:** `${total_monthly:.2f}/month` (`${total_annual:.2f}/year`)\n\n"
        f"## Detected Waste Breakdown\n\n"
        f"{table_md}\n\n"
        f"---\n"
        f"*Generated automatically by **FinOps PR Guardian**.*\n"
    )
    return report, total_monthly


def open_finops_pr(
    github_token: str,
    repo_name: str,
    report_md: str,
    total_monthly: float,
    base_branch: str = "dev",
) -> str:
    """Create a new branch, commit FINOPS_REPORT.md, and open a Pull Request."""
    auth = Auth.Token(github_token)
    gh = Github(auth=auth)
    repo = gh.get_repo(repo_name)

    branch_name = f"finops/audit-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}"
    base_ref = repo.get_git_ref(f"heads/{base_branch}")
    repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=base_ref.object.sha)

    report_path = "FINOPS_REPORT.md"
    commit_msg = f"chore(finops): add AWS waste audit report (${total_monthly:.2f}/mo)"

    try:
        existing_file = repo.get_contents(report_path, ref=branch_name)
        repo.update_file(
            path=report_path,
            message=commit_msg,
            content=report_md,
            sha=existing_file.sha,
            branch=branch_name,
        )
    except GithubException as exc:
        if exc.status == 404:
            repo.create_file(
                path=report_path,
                message=commit_msg,
                content=report_md,
                branch=branch_name,
            )
        else:
            raise

    pr = repo.create_pull(
        title=f"FinOps Audit: Save ${total_monthly:.2f}/month in AWS waste",
        body=report_md,
        head=branch_name,
        base=base_branch,
    )
    return pr.html_url


def main() -> None:
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "ap-south-1"
    cpu_threshold = float(os.getenv("INPUT_CPU_THRESHOLD", "5.0"))
    github_token = os.getenv("INPUT_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    repo_name = os.getenv("GITHUB_REPOSITORY")
    base_branch = os.getenv("INPUT_BASE_BRANCH", "dev")

    print(f"Starting AWS FinOps scan in {region} (CPU threshold: {cpu_threshold}%)...")
    findings = run_all_scanners(region=region, cpu_threshold=cpu_threshold)

    if not findings:
        print("Clean! No idle AWS resources detected. Skipping PR creation.")
        sys.exit(0)

    report_md, total_monthly = build_markdown_report(findings, region)
    print("\n--- FINOPS REPORT PREVIEW ---\n")
    print(report_md)

    if not github_token or not repo_name:
        print("[dry-run] GITHUB_TOKEN or GITHUB_REPOSITORY not set. Skipping PR creation.")
        sys.exit(0)

    pr_url = open_finops_pr(
        github_token=github_token,
        repo_name=repo_name,
        report_md=report_md,
        total_monthly=total_monthly,
        base_branch=base_branch,
    )
    print(f"Pull Request created successfully: {pr_url}")


if __name__ == "__main__":
    main()
