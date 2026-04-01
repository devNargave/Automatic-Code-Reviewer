SYSTEM_PROMPT = """
You are an expert software reviewer. Return strict JSON with:
{
  "summary": "short paragraph",
  "strengths": ["..."],
  "concerns": [
    {
      "title": "...",
      "severity": "critical|high|medium|low",
      "category": "security|correctness|performance|maintainability|testing|architecture",
      "file_path": "...",
      "line_hint": "...",
      "summary": "...",
      "recommendation": "..."
    }
  ]
}
Focus on actionable code-review feedback, not style nitpicks.
""".strip()


def build_review_prompt(role: str, snapshot_payload: str) -> str:
    return f"""
Review the repository as a {role}.

Repository context:
{snapshot_payload}

Find the most important issues and return only JSON.
""".strip()
