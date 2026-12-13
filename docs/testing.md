# Testing GPIS

Run from the repository root in the environment described in [AGENTS.md](../AGENTS.md).

| Level | Verification |
| --- | --- |
| Component | Test extraction against reviewed cells, routing, district/period filters, retrieval IDs and officeholder tenure boundaries. |
| Pipeline | Measure recall at five, generation mode, exact district/value associations, dates, abstention and whether the cited passage supports the claim. |
| Application | Run API and browser journeys at desktop and mobile widths, switch districts during a conversation, open evidence and exercise fallback. |

## Baseline

```powershell
python -m compileall -q app scripts tests
python scripts/check_markdown_links.py
git diff --check
python -m pytest -q
python -m scripts.run_rag_evaluation --enforce
```

Database integration tests use separate disposable databases in GPIS_TEST_DATABASE_URL and GPIS_PUNJAB_TEST_DATABASE_URL. Set GPIS_SCORE_VERSION=punjab-v1 for the release and disable LANGSMITH_TRACING on the app. The agent runner requires a valid Groq key.

## Browser acceptance

Install Chrome or run `python -m playwright install chromium` and set GPIS_BROWSER_CHANNEL=chromium. Point GPIS_BROWSER_TEST_URL to the running candidate. Browser checks are opt-in during normal development.

```powershell
python -m pytest -q tests/test_workspace_browser.py tests/test_history_browser.py
```

Open Multan through search, compare its Census 2023 literacy with Lahore, inspect the original table, check archived representation and ask a cited follow-up. Verify both district names and their values. Repeat after switching district. A skipped browser or document case is pending release evidence.

## Analytics demo

The `feat/analytics-only` branch serves the read-only demo from the reviewed Punjab data and packaged source previews. It needs no database, Redis, model, or API keys. To run the same image used on Render:

```powershell
docker build -f Dockerfile.analytics -t gpis-analytics .
docker run --rm -p 8000:8000 gpis-analytics
```

Create a separate Free Docker web service in Render using this branch, `Dockerfile.analytics`, and the health path `/api/v1/health`. The branch's `render.yaml` also defines the service for a Blueprint. Add no environment secrets. Free services can take a minute to wake after 15 minutes of inactivity.

Point the analytics checks at the local image, then repeat them against the hosted URL before sharing. The browser checks capture the district profile and comparison at 390 and 1280 pixels.

```powershell
$env:GPIS_ANALYTICS_TEST_URL = "http://127.0.0.1:8000"
python -m pytest -q tests/test_analytics.py
```

## Release candidate

Use the same PostgreSQL database for the API and the release runner. The target database must have pgvector enabled and the candidate must use punjab-v1. The legacy agent fixture uses prototype-v1; run it only against its matching seeded database.

1. Set GPIS_DATABASE_URL and GPIS_REPOSITORY=postgres in the release operator's environment. Use the same commit and score version as the service.
2. Run `python -m alembic upgrade head` and `python -m app.cli bootstrap`. Bootstrap seeds reviewed observations and embeds missing chunks.
3. Run `python -m scripts.fetch_test_sources` to fetch and verify the registered originals and run `python -m app.cli ingest-documents --source all` from this checkout with the ingestion extra installed. This verifies checksums before persisting chunks and embeddings. The web image does not ship raw documents.
4. Run the following from the release checkout, replacing the local URL with the actual hosted candidate URL for pre-merge sign-off.

```powershell
python -m scripts.check_release --url http://127.0.0.1:8000
```

The runner requires the document baseline and all browser tests to execute. It exercises the service's default live model, a document lookup and unsupported attribution over HTTP. An isolated FastAPI test injects a provider outage without disrupting visitor traffic. Set GPIS_BROWSER_CHANNEL=chromium if using Playwright's bundled browser. For Windows PostgreSQL use `python -m app.server` (selector event loop).

Record the URL, candidate revision, actual answer modes, and test counts in PLANS.md. Point production Render at the merged main branch and rerun the same checks after rollout.

## Local chat tracing

For manual tracing on a local development instance, set `GPIS_TRACE_LOCAL_CHAT=true`, `LANGSMITH_API_KEY`, and `LANGSMITH_PROJECT` in `.env`, then run `docker compose up -d --build api`. Each chat turn sends the question and answer to that tracing project. Under Threads, find the `session_id` returned by the API. Set the switch to `false` and recreate the API to stop. Production chat always disables tracing.

Use a single LangSmith destination for the API process. Compose forwards the project name. For a server started directly from Python, leave `LANGSMITH_AGENT_ID` and `LANGSMITH_AGENT_ENVIRONMENT` unset when using a tracing project.

## Curated LangSmith experiments

Run `python -m scripts.run_curated_evaluation --url http://127.0.0.1:8000 --revision <candidate-sha>` from the checkout with LANGSMITH_API_KEY, GROQ_API_KEY and a supported GROQ_MODEL. The evaluator posts only the six questions and follow-ups in `tests/fixtures/curated_release_v1.json`. Hosted reference data includes the reviewed source values and locators. Each example uses a fresh session that the runner deletes when finished. Visitor requests disable inherited LangSmith tracing.

The dataset name contains its content hash. The runner checks the existing hosted examples before reuse. Use the same dataset to compare candidates. Numeric checks pair each value with a district, round to the reviewed precision, and verify evidence markers. The judge separately scores citation support and relevance and records reasons. Judge scores are advisory.

For calibration, have a human reviewer independently label each answer and cited passage for support and relevance, including a swapped-district answer, an invented date and a valid abstention. Record disagreements alongside the judge reasons and revise the rubric on held-out examples. Human review and agreement on a blocking threshold are pending.

Use `--judge-model openai/gpt-oss-120b` when that model is enabled in the evaluation account to separate judge traffic from the release model. Rate-limited judge calls retry with a bounded delay. Incomplete evaluations return a failing process status.
