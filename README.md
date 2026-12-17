# NeverAgain
**Fix it once. Remember it forever.** A regression-prevention agent that links historical failures to approved executable checks and retains verified feedback.

## Start (Windows)
1. Extract the ZIP. Open the NeverAgain folder.
2. Double-click `setup.bat` (requires Python 3.10+ and Git; package downloads require internet).
3. Open `.env` in Notepad. Set your own Hindsight API key, the **bank ID** of a dedicated NeverAgain memory bank, and Groq API key. Keep the keys private. Set `NEVERAGAIN_LIVE=1` only when ready to use existing credits.
4. Double-click `start.bat`. The dashboard opens at http://127.0.0.1:8000.

Without keys the app still executes real tests and stores local records; it explicitly labels reviews offline. No hosting or paid subscription is needed. Check your existing credit balance before enabling live integration. Set the cloud call cap deliberately. It caps request attempts per process, not provider charges.

### macOS/Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env locally if using cloud
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Demo in three minutes
- Click **Initialize 3 verified lessons**. Real fail/pass checks verify the historical incidents; live mode retains each record in Hindsight. Check the Memory library: Hindsight retained vs Local record.
- Select **Checkout coupon refactor**, run **NeverAgain · memory-guided**. In live mode, inspect Hindsight facts, selected incident and actual failure. BUG-001 checks that a coupon cannot be used twice.
- Restore the verified fixture and rerun. The same test passes. Confirm and retain human-verified feedback.
- For learning: review **Rewards calculation rewrite** before approving BUG-004, then approve **Rewards points round up** using its distinct original fixture. Review the held-out rewrite again. Inspect the new selection. For a live demonstration, check the new record was retained and the response actually cites it.
- On Evaluation, run the 12-case offline benchmark. Live comparison is optional and consumes up to 36 API attempts; the raw Groq baseline and Hindsight path require both keys. The default cap is 36 total per server run, so increase it deliberately only after checking credits if needed.

A memory-guided covered pass is not a release approval. A novel defect may be missed. Full suite remains required.

## Architecture
```
Git diff (controlled candidate)
       │
       ├── Hindsight semantic recall ── Groq relevance ranking
       │                                    │
       └── local registry fallback          │
                          └── trusted SQLite incident/test mapping
                                       │
                               fixed pytest/unittest runner
                                       │
                        current evidence → reviewer → Hindsight retain
```
- `app/catalog.py`: 12 synthetic frozen candidate changes, 11 trusted checks, actual Git diffs, allowlisted runner.
- `app/memory.py`: immutable incident/run/feedback records in SQLite, Hindsight retain/recall and Groq structured ranking. Only exact trusted IDs or approved test names map recalled facts to tests. Stable document IDs and local delivery ledger support repeat-safe retention.
- `app/agent.py`: memory-guided review, explicit no-match/error states, fixed baseline comparison, feedback and benchmark.
- `app/main.py`: local FastAPI API; no arbitrary code, shell commands, or repository paths accepted.
- `app/web/`: responsive dependency-free dashboard. Unlike the initial React/Tailwind plan, standard HTML/CSS/JS avoids frontend installation/build dependencies.
- `fixtures/`: synthetic checkout implementation and test cases. The runner uses pytest when installed, falling back to stdlib unittest for restricted/offline environments.

## Evidence and limits
`python -m unittest discover -s tests -v` executes local functional tests with a temporary database, including a mocked cloud-selection path and degraded fallback. Live authentication and Hindsight/Groq behavior must be verified with your own credentials. Run `setup.bat` to install the intended pytest and SDK dependencies.

Included `evidence/offline_benchmark.json` is a measured synthetic run, not an enterprise benchmark or a live Hindsight result. No claims that NeverAgain outperforms commercial competitors. Full-suite timing uses a single invocation per change, just like selection; test count does not imply cost savings for a real repository. One repeat only. Benchmark uses the three initial historical lessons, not the new rewards lesson.

Security: localhost-only prototype; HTTP origin checks; no arbitrary/untrusted code, only checked-in candidate fixtures; no AI-provided executable IDs outside allowlist; bounded subprocess; sanitized output; secrets kept server-side. A timeout is not a sandbox. Do not expose publicly or run against untrusted repositories.

## Links
- Hindsight SDK: https://hindsight.vectorize.io/sdks/python
- Hindsight cloud SDK: https://docs.dev.hindsight.vectorize.io/cloud/python-sdk/
- Groq model: https://console.groq.com/docs/model/openai/gpt-oss-120b
- Hindsight source: https://github.com/vectorize-io/hindsight
- Agent memory: https://vectorize.io/what-is-agent-memory

## Band AI and submission
Band AI desktop is required by the event. Open the extracted repo in the Band room and use the existing Express/Codex workflow to perform the local integration check. See `BAND_HANDOFF.md`. The content guide requires each team member's public technical article (800–1500 words), LinkedIn post, and one public team video (2–5 min, 1080p), with Hindsight and Code.in links/tags as specified. Do not mention the hackathon in article or social post. Record live Hindsight calls and do not claim unmeasured results. Create a GitHub repository only after checking `.gitignore` and excluding `.env`, `.venv`, `data` and caches.

## Hosted demo and optional AI explanation

See [DEPLOYMENT.md](DEPLOYMENT.md) for the protected Render demo and Groq evidence explanations.
