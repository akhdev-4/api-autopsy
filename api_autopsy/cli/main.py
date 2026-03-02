"""
CLI entry point for API Autopsy.

Usage:
    api-autopsy analyze [--format json|text] [--output FILE]
                        [--threshold SCORE] [--baseline FILE]
    api-autopsy cleanup [--hours HOURS]
    api-autopsy info
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any, Dict, List, Optional


def _get_storage(dsn: str = "autopsy.db") -> Any:
    from api_autopsy.storage.sqlite import SQLiteStorage

    return SQLiteStorage(dsn=dsn)


def _compute_report(storage: Any) -> Dict[str, Any]:
    """Generate a full analysis report from stored data."""
    summaries = storage.get_endpoint_summaries()
    recent = storage.query(limit=200)

    # Collect all findings
    all_findings: List[Dict[str, Any]] = []
    for req in recent:
        findings = req.get("findings", [])
        if isinstance(findings, list):
            for f in findings:
                f["endpoint"] = req.get("endpoint", "")
                all_findings.append(f)

    # Deduplicate
    seen: set = set()
    unique_findings = []
    for f in all_findings:
        key = f.get("category", "") + "|" + f.get("message", "")
        if key not in seen:
            seen.add(key)
            unique_findings.append(f)

    # Overall stats
    total_requests = sum(s.get("request_count", 0) for s in summaries)
    avg_score = (
        sum(s.get("avg_score", 0) for s in summaries) / len(summaries)
        if summaries
        else 0
    )

    return {
        "generated_at": time.time(),
        "total_endpoints": len(summaries),
        "total_requests": total_requests,
        "average_score": round(avg_score, 1),
        "endpoints": summaries,
        "findings": unique_findings,
        "findings_by_severity": {
            "critical": len([f for f in unique_findings if f.get("severity") == "critical"]),
            "warning": len([f for f in unique_findings if f.get("severity") == "warning"]),
            "info": len([f for f in unique_findings if f.get("severity") == "info"]),
        },
    }


def _check_regression(
    report: Dict[str, Any], baseline_path: Optional[str], threshold: float
) -> bool:
    """
    Compare current report against a baseline.
    Returns True if regression is detected.
    """
    if baseline_path:
        try:
            with open(baseline_path, "r") as f:
                baseline = json.load(f)
            baseline_score = baseline.get("average_score", 100)
            current_score = report.get("average_score", 0)
            if current_score < baseline_score - threshold:
                return True
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    # Even without baseline, fail if score is below threshold
    if report.get("average_score", 100) < threshold:
        return True

    return False


def cmd_analyze(args: argparse.Namespace) -> int:
    """Run the analyze command."""
    storage = _get_storage(args.dsn)
    report = _compute_report(storage)
    storage.close()

    output = json.dumps(report, indent=2, default=str)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Report written to {args.output}", file=sys.stderr)
    else:
        print(output)

    if args.format == "text":
        _print_text_report(report)

    # Regression check
    if _check_regression(report, args.baseline, args.threshold):
        print(
            f"\n❌ Performance regression detected! "
            f"Average score: {report['average_score']} "
            f"(threshold: {args.threshold})",
            file=sys.stderr,
        )
        return 1

    crit = report["findings_by_severity"]["critical"]
    if crit > 0:
        print(
            f"\n⚠️  {crit} critical findings detected.",
            file=sys.stderr,
        )
        return 1

    print(
        f"\n✅ Score: {report['average_score']}/100 — "
        f"{report['total_endpoints']} endpoints, "
        f"{report['total_requests']} requests analyzed.",
        file=sys.stderr,
    )
    return 0


def _print_text_report(report: Dict[str, Any]) -> None:
    """Print a human-readable summary."""
    print("\n" + "=" * 60, file=sys.stderr)
    print("API AUTOPSY REPORT", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    print(f"Endpoints: {report['total_endpoints']}", file=sys.stderr)
    print(f"Requests:  {report['total_requests']}", file=sys.stderr)
    print(f"Avg Score: {report['average_score']}/100", file=sys.stderr)
    print(f"Findings:  {len(report['findings'])}", file=sys.stderr)
    sev = report["findings_by_severity"]
    print(
        f"  Critical: {sev['critical']}  Warning: {sev['warning']}  Info: {sev['info']}",
        file=sys.stderr,
    )
    print("=" * 60, file=sys.stderr)


def cmd_cleanup(args: argparse.Namespace) -> int:
    """Run the cleanup command."""
    storage = _get_storage(args.dsn)
    before = time.time() - (args.hours * 3600)
    deleted = storage.cleanup(before)
    storage.close()
    print(f"Cleaned up {deleted} records older than {args.hours}h.", file=sys.stderr)
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    """Print package info."""
    from api_autopsy import __version__
    from api_autopsy.config import detect_framework

    framework = detect_framework()
    print(f"api-autopsy v{__version__}")
    print(f"Detected framework: {framework.value}")
    print(f"Storage DSN: {args.dsn}")
    return 0


def cli() -> None:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="api-autopsy",
        description="API Autopsy — Performance Analysis for Django & FastAPI",
    )
    parser.add_argument("--dsn", default="autopsy.db", help="Storage DSN/path")

    subparsers = parser.add_subparsers(dest="command")

    # analyze
    analyze_parser = subparsers.add_parser("analyze", help="Generate performance report")
    analyze_parser.add_argument(
        "--format", choices=["json", "text"], default="json", help="Output format"
    )
    analyze_parser.add_argument("--output", "-o", help="Output file path")
    analyze_parser.add_argument(
        "--threshold", type=float, default=50.0,
        help="Minimum acceptable score (exit non-zero if below)",
    )
    analyze_parser.add_argument("--baseline", help="Path to baseline report for regression comparison")

    # cleanup
    cleanup_parser = subparsers.add_parser("cleanup", help="Clean up old records")
    cleanup_parser.add_argument("--hours", type=int, default=72, help="Delete records older than N hours")

    # info
    subparsers.add_parser("info", help="Print package info")

    args = parser.parse_args()

    if args.command == "analyze":
        sys.exit(cmd_analyze(args))
    elif args.command == "cleanup":
        sys.exit(cmd_cleanup(args))
    elif args.command == "info":
        sys.exit(cmd_info(args))
    else:
        parser.print_help()
        sys.exit(0)


if __name__ == "__main__":
    cli()
