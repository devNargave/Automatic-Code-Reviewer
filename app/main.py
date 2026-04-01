from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from git import Repo

from app.cache import get_cached, set_cached
from app.config import get_settings
from app.diff_utils import build_pr_diff_payload
from app.github_client import extract_owner_repo, list_pr_files, parse_pr_url
from app.job_store import JobStore, run_job
from app.models import AsyncReviewResponse, JobStatusResponse, ReviewRequest, ReviewResponse
from app.repo_loader import build_snapshot, cleanup_repository, clone_repository
from app.report_writer import write_report
from app.review_orchestrator import run_multi_model_review, run_pr_diff_review
from app.static_analyzer import enrich_with_static_analysis

app = FastAPI(title="Automatic Code Reviewer", version="1.0.0")
job_store = JobStore()


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    html_path = Path(__file__).parent / "templates" / "index.html"
    return html_path.read_text(encoding="utf-8")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/review", response_model=ReviewResponse)
async def review_repository(request: ReviewRequest) -> ReviewResponse:
    settings = get_settings()
    local_path = None
    branch = request.branch or settings.default_branch
    effective_repo_url = str(request.repo_url)
    if effective_repo_url.startswith("https://github.com/"):
        parsed_repo = extract_owner_repo(effective_repo_url)
        if parsed_repo is None:
            raise HTTPException(status_code=400, detail="Invalid GitHub repository URL")
        owner, repo = parsed_repo
        effective_repo_url = f"https://github.com/{owner}/{repo}"

    try:
        cache_key = {
            "repo_url": effective_repo_url,
            "branch": branch,
            "pr_url": str(request.pr_url) if request.pr_url else None,
            "max_files": settings.max_files,
            "max_file_bytes": settings.max_file_bytes,
        }
        cached = get_cached(settings.cache_dir, settings.cache_ttl_seconds, cache_key)
        if cached is not None:
            return ReviewResponse(**cached)

        if request.pr_url:
            parsed = parse_pr_url(str(request.pr_url))
            if parsed is None:
                raise HTTPException(status_code=400, detail="Invalid GitHub PR URL")
            owner, repo, pr_number = parsed
            pr_files = await list_pr_files(owner, repo, pr_number, settings.github_token or None)
            pr_payload = build_pr_diff_payload(str(request.pr_url), pr_files)
            report = await run_pr_diff_review(
                repo_name=repo,
                repo_url=effective_repo_url,
                pr_branch_label=f"PR #{pr_number}",
                pr_payload=pr_payload,
                settings=settings,
                use_mock_fallback=request.use_mock_fallback,
            )
            report_id = uuid.uuid4().hex[:10]
            markdown_path, json_path = write_report(report_id, report, settings.reports_dir)
            response = ReviewResponse(
                report_id=report_id,
                report=report,
                markdown_path=str(markdown_path),
                json_path=str(json_path),
            )
            set_cached(settings.cache_dir, cache_key, response.model_dump())
            return response

        local_path = clone_repository(effective_repo_url, request.branch, settings)
        repo = Repo(local_path)
        active_branch = request.branch or repo.active_branch.name
        snapshot = build_snapshot(effective_repo_url, local_path, active_branch, settings)
        snapshot = enrich_with_static_analysis(snapshot)
        report = await run_multi_model_review(snapshot, settings, request.use_mock_fallback)
        report_id = uuid.uuid4().hex[:10]
        markdown_path, json_path = write_report(report_id, report, settings.reports_dir)
        response = ReviewResponse(
            report_id=report_id,
            report=report,
            markdown_path=str(markdown_path),
            json_path=str(json_path),
        )
        set_cached(settings.cache_dir, cache_key, response.model_dump())
        return response
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        if local_path is not None:
            cleanup_repository(local_path)


@app.post("/review/async", response_model=AsyncReviewResponse)
async def review_repository_async(request: ReviewRequest) -> AsyncReviewResponse:
    job = await job_store.create("queued")
    settings = get_settings()

    async def work(update):
        await update(0.05, "starting")
        response = await review_repository(request)
        await update(1.0, "done")
        return response.model_dump()

    asyncio.create_task(run_job(job_store, job.job_id, work))
    return AsyncReviewResponse(job_id=job.job_id)


@app.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str) -> JobStatusResponse:
    job = await job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    result = ReviewResponse(**job.result) if isinstance(job.result, dict) else None
    return JobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        progress=job.progress,
        message=job.message,
        result=result,
        error=job.error,
    )
