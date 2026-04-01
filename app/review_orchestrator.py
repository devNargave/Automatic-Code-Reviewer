from __future__ import annotations

import json
import asyncio
from collections import Counter

from app.config import Settings
from app.llm_clients import (
    AnthropicReviewer,
    GeminiReviewer,
    MockReviewer,
    OpenAIReviewer,
)
from app.models import ConsensusSection, ReviewIssue, ReviewReport, RepositorySnapshot, StaticSignal

REVIEW_ROLES = {
    "openai": "security-focused senior reviewer",
    "anthropic": "architecture and maintainability reviewer",
    "gemini": "testing and performance reviewer",
}


def build_snapshot_payload(snapshot: RepositorySnapshot) -> str:
    payload = {
        "repo_name": snapshot.repo_name,
        "repo_url": snapshot.repo_url,
        "branch": snapshot.branch,
        "total_files": snapshot.total_files,
        "selected_files": snapshot.file_summaries,
        "static_signals": [signal.model_dump() for signal in snapshot.static_signals],
    }
    return json.dumps(payload, indent=2)


async def run_multi_model_review(snapshot: RepositorySnapshot, settings: Settings, use_mock_fallback: bool) -> ReviewReport:
    snapshot_payload = build_snapshot_payload(snapshot)
    snapshot_consensus_details = [
        f"Sampled {len(snapshot.selected_files)} files out of {snapshot.total_files} detected text files.",
        f"Static analyzer produced {len(snapshot.static_signals)} supporting signals.",
    ]
    return await _run_review_from_payload(
        repo_name=snapshot.repo_name,
        repo_url=snapshot.repo_url,
        branch=snapshot.branch,
        payload=snapshot_payload,
        static_signals=snapshot.static_signals,
        snapshot_details=snapshot_consensus_details,
        settings=settings,
        use_mock_fallback=use_mock_fallback,
    )


async def run_pr_diff_review(
    repo_name: str,
    repo_url: str,
    pr_branch_label: str,
    pr_payload: dict,
    settings: Settings,
    use_mock_fallback: bool,
) -> ReviewReport:
    payload = json.dumps(pr_payload, indent=2)
    details = [
        f"PR/Diff review mode enabled.",
        f"Included {pr_payload.get('included_files', 0)} file patches out of {pr_payload.get('file_count', 0)} changed files.",
    ]
    return await _run_review_from_payload(
        repo_name=repo_name,
        repo_url=repo_url,
        branch=pr_branch_label,
        payload=payload,
        static_signals=[],
        snapshot_details=details,
        settings=settings,
        use_mock_fallback=use_mock_fallback,
    )


async def _run_review_from_payload(
    *,
    repo_name: str,
    repo_url: str,
    branch: str,
    payload: str,
    static_signals: list[StaticSignal],
    snapshot_details: list[str],
    settings: Settings,
    use_mock_fallback: bool,
) -> ReviewReport:
    reviewers = []

    openai = OpenAIReviewer(settings.openai_api_key)
    anthropic = AnthropicReviewer(settings.anthropic_api_key)
    gemini = GeminiReviewer(settings.gemini_api_key)

    if openai.is_available():
        reviewers.append(openai)
    if anthropic.is_available():
        reviewers.append(anthropic)
    if gemini.is_available():
        reviewers.append(gemini)

    if not reviewers and use_mock_fallback:
        reviewers = [MockReviewer(), MockReviewer(), MockReviewer()]

    tasks = []
    for reviewer in reviewers:
        role = REVIEW_ROLES.get(reviewer.provider, "general software reviewer")
        tasks.append(reviewer.review(role, payload))
    model_reviews = await asyncio.gather(*tasks)

    issues = _merge_issues(model_reviews)
    risk_score = _compute_risk_score(issues, static_signals)

    return ReviewReport(
        repo_name=repo_name,
        repo_url=repo_url,
        branch=branch,
        executive_summary=_build_executive_summary(model_reviews, issues, repo_name),
        risk_score=risk_score,
        top_issues=issues[:10],
        consensus=_build_consensus(model_reviews, snapshot_details),
        model_reviews=model_reviews,
        static_signals=static_signals,
        next_steps=_build_next_steps(issues, static_signals),
    )


def _merge_issues(model_reviews) -> list[ReviewIssue]:
    issues: list[ReviewIssue] = []
    for review in model_reviews:
        for concern in review.concerns:
            if isinstance(concern, ReviewIssue):
                issues.append(concern)
            else:
                issues.append(ReviewIssue(**concern, source_model=review.provider))
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    deduped: dict[tuple[str, str], ReviewIssue] = {}
    for issue in issues:
        key = (issue.title.lower(), issue.file_path.lower())
        previous = deduped.get(key)
        if previous is None or severity_order[issue.severity] < severity_order[previous.severity]:
            deduped[key] = issue
    return sorted(deduped.values(), key=lambda item: severity_order[item.severity])


def _compute_risk_score(issues: list[ReviewIssue], static_signals: list[StaticSignal]) -> int:
    score = 25
    score += sum({"critical": 25, "high": 15, "medium": 8, "low": 3}[issue.severity] for issue in issues[:8])
    score += sum({"critical": 15, "high": 10, "medium": 6, "low": 2}[signal.severity] for signal in static_signals[:8])
    return min(score, 100)


def _build_executive_summary(model_reviews, issues: list[ReviewIssue], repo_name: str) -> str:
    primary_risks = ", ".join(issue.category for issue in issues[:3]) or "maintainability"
    return (
        f"Multi-model review of {repo_name} found {len(issues)} notable issues across "
        f"{len(model_reviews)} reviewer perspectives. The highest-risk themes are {primary_risks}, "
        "with static analysis also highlighting repository-level hygiene gaps."
    )


def _build_consensus(model_reviews, snapshot_details: list[str]) -> list[ConsensusSection]:
    categories = Counter()
    strengths = Counter()
    for review in model_reviews:
        categories.update(issue.category for issue in review.concerns)
        strengths.update(review.strengths)

    return [
        ConsensusSection(
            headline="Shared Risk Themes",
            details=[f"{category}: flagged by {count} reviewer(s)" for category, count in categories.most_common(4)]
            or ["No major concerns were shared across reviewers."],
        ),
        ConsensusSection(
            headline="Positive Signals",
            details=[f"{strength}: mentioned {count} time(s)" for strength, count in strengths.most_common(4)]
            or ["No strengths were explicitly mentioned."],
        ),
        ConsensusSection(
            headline="Repository Snapshot",
            details=snapshot_details,
        ),
    ]


def _build_next_steps(issues: list[ReviewIssue], static_signals: list[StaticSignal]) -> list[str]:
    steps = [
        "Address the top two high-severity findings first and re-run the review pipeline.",
        "Add automated tests for core flows, especially parsing, validation, and report aggregation.",
        "Integrate git diff awareness so future reviews focus on changed files instead of whole-repo sampling.",
    ]
    if any(signal.kind == "testing-gap" for signal in static_signals):
        steps.insert(0, "Introduce a baseline test suite before scaling the repository further.")
    return steps
