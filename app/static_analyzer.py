from __future__ import annotations

from app.models import RepositorySnapshot, StaticSignal

SECRET_PATTERNS = ("api_key", "secret", "password", "token", "private_key")
DANGEROUS_PATTERNS = ("eval(", "exec(", "subprocess.Popen(", "pickle.loads(", "innerHTML")
TEST_HINTS = ("test_", "_test.", "spec.", "tests/")


def enrich_with_static_analysis(snapshot: RepositorySnapshot) -> RepositorySnapshot:
    signals: list[StaticSignal] = []
    has_tests = False

    for file_summary in snapshot.file_summaries:
        file_path = file_summary["path"]
        preview = file_summary["preview"]
        lowered = preview.lower()

        if any(marker in file_path.lower() for marker in TEST_HINTS):
            has_tests = True

        for pattern in SECRET_PATTERNS:
            if pattern in lowered:
                signals.append(
                    StaticSignal(
                        kind="secret-risk",
                        file_path=file_path,
                        message=f"Potential sensitive string pattern found: `{pattern}`",
                        severity="high",
                    )
                )

        for pattern in DANGEROUS_PATTERNS:
            if pattern.lower() in lowered:
                signals.append(
                    StaticSignal(
                        kind="dangerous-api",
                        file_path=file_path,
                        message=f"Potentially dangerous API usage detected: `{pattern}`",
                        severity="medium",
                    )
                )

        if "todo" in lowered or "fixme" in lowered:
            signals.append(
                StaticSignal(
                    kind="maintenance",
                    file_path=file_path,
                    message="Open TODO/FIXME markers found in selected file preview.",
                    severity="low",
                )
            )

    if not has_tests:
        signals.append(
            StaticSignal(
                kind="testing-gap",
                file_path="repository",
                message="No obvious test files were detected in the sampled repository contents.",
                severity="medium",
            )
        )

    snapshot.static_signals = signals
    return snapshot
