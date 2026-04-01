# Automatic Code Reviewer

An intelligent multi-LLM code review system that accepts a GitHub repository URL, analyzes the repository, gathers feedback from multiple model perspectives, and produces a structured review report with actionable engineering recommendations.

## Why this stands out

- Uses multiple LLM families instead of relying on a single model opinion.
- Assigns each model a specialized reviewer role: security, architecture, and testing/performance.
- Adds lightweight static analysis signals to ground the final report.
- Merges all findings into a single executive summary, risk score, issue list, and next-step plan.
- Includes a mock fallback mode so the project is always demoable during a hackathon.

## System architecture

1. Repository ingestion
   - Clones a GitHub repository into a temporary workspace.
   - Samples high-signal source and config files while skipping heavy folders like `node_modules` and `dist`.

2. Static analysis
   - Looks for risky strings such as secrets, dangerous APIs, and missing tests.
   - Produces supporting evidence that can be shown alongside LLM findings.

3. Multi-model review
   - `OpenAI` reviewer acts as a security-focused senior engineer.
   - `Anthropic` reviewer acts as an architecture and maintainability reviewer.
   - `Gemini` reviewer acts as a testing and performance reviewer.
   - All reviewers are asked to return structured JSON for predictable downstream parsing.

4. Consensus engine
   - Deduplicates overlapping issues.
   - Prioritizes findings by severity.
   - Computes a repository risk score.
   - Produces shared-risk and positive-signal sections.

5. Report generation
   - Exposes a simple web interface and API endpoint.
   - Saves both Markdown and JSON reports in `reports/`.

## Tech stack

- FastAPI for the web server and API
- GitPython for cloning repositories
- HTTPX for external LLM API calls
- Pydantic for strongly typed request/response models
- Vanilla HTML/CSS/JS for the demo UI

## Project structure

```text
app/
  config.py
  llm_clients.py
  main.py
  models.py
  prompts.py
  repo_loader.py
  report_writer.py
  review_orchestrator.py
  static_analyzer.py
  templates/index.html
requirements-dev.txt
.env.example
README.md
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`

## Environment variables

- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY`
- `GEMINI_API_KEY`
- `GITHUB_TOKEN`
- `DEFAULT_BRANCH`
- `MAX_FILES`
- `MAX_FILE_BYTES`
- `REPORTS_DIR`
- `TEMP_DIR`
- `CACHE_DIR`
- `CACHE_TTL_SECONDS`

If API keys are not provided, the system can still run in mock mode for demo purposes.

## API usage

### `POST /review`

Request:

```json
{
  "repo_url": "https://github.com/owner/repo",
  "branch": "main",
  "pr_url": null,
  "use_mock_fallback": true
}
```

Response:

```json
{
  "report_id": "7aa21d4562",
  "report": {
    "repo_name": "repo",
    "repo_url": "https://github.com/owner/repo",
    "branch": "main",
    "executive_summary": "Multi-model review found...",
    "risk_score": 76
  },
  "markdown_path": "reports/7aa21d4562.md",
  "json_path": "reports/7aa21d4562.json"
}
```

### `POST /review/async`

Creates a background review job and returns a `job_id`. Use the same request body as `/review`.

### `GET /jobs/{job_id}`

Polls job status until `status` becomes `succeeded` (includes `result`) or `failed`.

## Demo pitch

“Traditional automated code review tools either rely on static rules or one model opinion. Our system combines multiple LLM families with specialized reviewer roles and then synthesizes them into a single, structured engineering report. This reduces blind spots, improves confidence, and produces feedback that is far more actionable for real developer workflows.”

## Suggested live demo flow

1. Start the FastAPI app.
2. Paste a public GitHub repository URL into the UI.
3. Show the generated JSON response and the saved Markdown report in `reports/`.
4. Explain how each model contributes a distinct perspective.
5. Highlight the mock fallback as a reliability feature for offline demos.

## Future improvements

- Add PR-diff review instead of full repository sampling.
- Add embeddings or graph-based file selection for better context packing.
- Add confidence scoring and reviewer disagreement analysis.
- Support inline code annotations and GitHub pull request comments.
- Add benchmark datasets to evaluate review quality against human reviewers.
# Automatic-Code-Reviewer
