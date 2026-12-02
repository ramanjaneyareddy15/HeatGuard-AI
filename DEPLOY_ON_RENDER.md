# Deploy HeatGuard AI (Gemini-integrated) on Render

Status: **configuration prepared and statically checked (render.yaml parses; start command verified locally with PORT; /health responds). Not deployed, and not tested on Render - the build environment has no Render access.** Do not describe the site as deployed until you have opened the live URL and used all three modules.

## 1. Put the code on GitHub
1. Create a repository (e.g. `heatguard-ai-g15`) and upload the contents of this folder at the repository root.
2. Check that `.env` is **not** uploaded (`.gitignore` excludes it). Never commit an API key.

## 2. Create the Render service
1. render.com → **New +** → **Web Service** (or **Blueprint** to use `render.yaml`) → connect the repository.
2. Settings (already in `render.yaml`): runtime Python, build `pip install -r requirements.txt`, start `python backend.py`, health check path `/health`. The server listens on the `PORT` that Render provides.

## 3. Environment variables (Dashboard → your service → Environment)
| Key | Value |
|---|---|
| `GEMINI_API_KEY` | your Gemini API key (mark as secret; never put it in the repo or in chat) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` (or another model your key supports) |
Optional: `GEMINI_TIMEOUT_SECONDS` (default 30), `GEMINI_MAX_RETRIES` (default 1).
With a Blueprint, Render asks for `GEMINI_API_KEY` during creation because it is declared with `sync: false`.

## 4. Verify after the service is Live (use a private window)
1. Open `https://<your-service>.onrender.com/health` → `{"status": "ok"}`.
2. Open the home page → the status line should say the key is configured; press **Test connection** → "Connected to Gemini; model is available."
3. Choose a sample case → **Generate AI Advisory** → **Adapt** → **Review advisory**.
4. If you see "model not available", change `GEMINI_MODEL` to a model listed for your key in Google AI Studio and redeploy.

## Notes
- Free Render services sleep when idle; the first request can take about a minute.
- Gemini rate limits apply to your key; the app shows a clear message if they are hit.
