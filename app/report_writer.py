from __future__ import annotations

from pathlib import Path

from app.models import ReviewReport


def write_report(report_id: str, report: ReviewReport, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{report_id}.json"
    markdown_path = output_dir / f"{report_id}.md"

    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    markdown_path.write_text(_to_markdown(report), encoding="utf-8")
    return markdown_path, json_path


def _to_markdown(report: ReviewReport) -> str:
    lines = [
        f"# Multi-LLM Code Review Report: {report.repo_name}",
        "",
        f"- Repository: {report.repo_url}",
        f"- Branch: {report.branch}",
        f"- Generated At: {report.generated_at.isoformat()}",
        f"- Risk Score: {report.risk_score}/100",
        "",
        "## Executive Summary",
        report.executive_summary,
        "",
        "## Top Issues",
    ]

    if not report.top_issues:
        lines.append("- No major issues were identified.")
    else:
        for issue in report.top_issues:
            lines.extend(
                [
                    f"### {issue.title}",
                    f"- Severity: {issue.severity}",
                    f"- Category: {issue.category}",
                    f"- File: {issue.file_path}",
                    f"- Model: {issue.source_model}",
                    f"- Line Hint: {issue.line_hint or 'N/A'}",
                    f"- Summary: {issue.summary}",
                    f"- Recommendation: {issue.recommendation}",
                    "",
                ]
            )

    lines.append("## Consensus")
    for section in report.consensus:
        lines.append(f"### {section.headline}")
        for detail in section.details:
            lines.append(f"- {detail}")
        lines.append("")

    lines.append("## Static Signals")
    if not report.static_signals:
        lines.append("- No static-analysis signals were detected.")
    else:
        for signal in report.static_signals:
            lines.append(f"- [{signal.severity}] {signal.file_path}: {signal.message}")
    lines.append("")

    lines.append("## Model Perspectives")
    for review in report.model_reviews:
        lines.extend(
            [
                f"### {review.provider.title()} ({review.role})",
                review.summary,
                "",
            ]
        )
        for strength in review.strengths:
            lines.append(f"- Strength: {strength}")
        for concern in review.concerns[:3]:
            lines.append(f"- Concern: {concern.title}")
        lines.append("")

    lines.append("## Recommended Next Steps")
    for step in report.next_steps:
        lines.append(f"- {step}")

    return "\n".join(lines).strip() + "\n"
