# NeverAgain hosted demonstration

The original localhost mode still works via start.bat. This patch adds an optional
Groq explanation of a saved test report; it never changes the recorded verdict or
the benchmark selection path. Successful explanations are cached per review and
count toward the same cloud-attempt budget. They are generated only when requested.

## Render (free Web Service, Python)
- Connect this GitHub repository, branch main.
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Health check path: `/healthz`
- Set these environment variables in the Render dashboard, not in the repository:
  - NEVERAGAIN_HOSTED=1
  - NEVERAGAIN_DEMO_PASSWORD: a unique randomly generated password of at least 20 characters
  - NEVERAGAIN_LIVE=1
  - NEVERAGAIN_MAX_CLOUD_CALLS=20 (conservative demo budget, per server process)
  - HINDSIGHT_API_KEY: your private key
  - HINDSIGHT_BANK_ID: preferably a dedicated demo bank
  - HINDSIGHT_BASE_URL=https://api.hindsight.vectorize.io
  - GROQ_API_KEY: your private key
  - GROQ_MODEL=openai/gpt-oss-120b

Render provides RENDER_EXTERNAL_HOSTNAME automatically. The hosted app requires this exact host
and a password; login username is demo. Share the password privately with authorized judges,
not on GitHub or in the URL. Do not reuse any other account password. Use HTTPS only.
Only /healthz is unauthenticated; browser mutations require same-origin HTTPS and are serialized.
This is shared-password protection for a trusted synthetic demo, not enterprise auth.
The budget resets when the process restarts: keep the password private and monitor provider usage.
Free Render storage is temporary: initialize verified lessons again after a restart if needed.
Hindsight cloud memory may survive, but the local approval registry must still be verified.
The previously committed benchmark_v2.json is displayed as archived evidence if its test hash matches.
Do not run the live benchmark on this 20-attempt budget. Demo targeted reviews and explanations instead.

## Local verification
```
.venv\Scripts\python.exe -m unittest tests.test_app tests.test_hosted -v
```
These tests use the disposable local DB and mocked AI calls, not your live keys.
For live testing, start.bat, open a review, and select Explain with Groq.
