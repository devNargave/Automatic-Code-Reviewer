from __future__ import annotations

import json
from typing import Any

import httpx

from app.models import ModelReview, ReviewIssue
from app.prompts import SYSTEM_PROMPT


class BaseReviewer:
    provider = "mock"

    def __init__(self, api_key: str = "") -> None:
        self.api_key = api_key

    def is_available(self) -> bool:
        return bool(self.api_key)

    async def review(self, role: str, snapshot_payload: str) -> ModelReview:
        raise NotImplementedError


class MockReviewer(BaseReviewer):
    provider = "mock"

    async def review(self, role: str, snapshot_payload: str) -> ModelReview:
        concerns = [
            ReviewIssue(
                title="Input validation appears shallow around repository ingestion",
                severity="high",
                category="security",
                file_path="ingestion layer",
                line_hint="review path handling",
                summary="Repository and file ingestion should validate size, path safety, and file-type trust boundaries.",
                recommendation="Add stricter repository URL validation, file size caps, and explicit allowlists for scanned file types.",
                source_model="mock",
            ),
            ReviewIssue(
                title="Testing strategy is under-specified",
                severity="medium",
                category="testing",
                file_path="repository",
                line_hint="",
                summary="The system needs regression tests for prompt formatting, JSON parsing, and consensus merging.",
                recommendation="Add unit tests for each stage of the review pipeline and golden tests for generated reports.",
                source_model="mock",
            ),
        ]
        return ModelReview(
            provider="mock",
            role=role,
            summary=(
                f"{role.title()} perspective: the repository shows a promising structure, "
                "but reliability depends on stronger validation, testing, and clearer review aggregation."
            ),
            strengths=[
                "Clear separation between ingestion, analysis, and reporting responsibilities.",
                "Good candidate for multi-model consensus because outputs can be normalized into shared JSON.",
            ],
            concerns=concerns,
            raw_excerpt="Generated in demo mode.",
        )


class OpenAIReviewer(BaseReviewer):
    provider = "openai"
    model = "gpt-4.1-mini"

    async def review(self, role: str, snapshot_payload: str) -> ModelReview:
        payload = {
            "model": self.model,
            "input": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Act as a {role}. Review this repository:\n{snapshot_payload}",
                },
            ],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.openai.com/v1/responses",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        text = _extract_openai_text(data)
        return _parse_model_review("openai", role, text)


class AnthropicReviewer(BaseReviewer):
    provider = "anthropic"
    model = "claude-3-5-sonnet-latest"

    async def review(self, role: str, snapshot_payload: str) -> ModelReview:
        payload = {
            "model": self.model,
            "system": SYSTEM_PROMPT,
            "max_tokens": 1800,
            "messages": [
                {
                    "role": "user",
                    "content": f"Act as a {role}. Review this repository:\n{snapshot_payload}",
                }
            ],
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        text = "\n".join(block.get("text", "") for block in data.get("content", []))
        return _parse_model_review("anthropic", role, text)


class GeminiReviewer(BaseReviewer):
    provider = "gemini"
    model = "gemini-1.5-pro"

    async def review(self, role: str, snapshot_payload: str) -> ModelReview:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [
                {
                    "parts": [
                        {"text": f"Act as a {role}. Review this repository:\n{snapshot_payload}"}
                    ]
                }
            ],
        }
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_model_review("gemini", role, text)


def _extract_openai_text(data: dict[str, Any]) -> str:
    output = data.get("output", [])
    for item in output:
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                return content.get("text", "")
    return ""


def _parse_model_review(provider: str, role: str, text: str) -> ModelReview:
    parsed = json.loads(text)
    concerns = [
        ReviewIssue(
            title=concern["title"],
            severity=concern["severity"],
            category=concern["category"],
            file_path=concern["file_path"],
            line_hint=concern.get("line_hint", ""),
            summary=concern["summary"],
            recommendation=concern["recommendation"],
            source_model=provider,
        )
        for concern in parsed.get("concerns", [])
    ]
    return ModelReview(
        provider=provider,  # type: ignore[arg-type]
        role=role,
        summary=parsed.get("summary", ""),
        strengths=parsed.get("strengths", []),
        concerns=concerns,
        raw_excerpt=text[:500],
    )
