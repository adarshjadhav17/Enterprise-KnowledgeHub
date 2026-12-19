# Free prototype deployment

Use a Render free web service for FastAPI and WebSockets, and Vercel Hobby for the React static frontend. The app uses synthetic documents, an in-memory search index and in-memory run history. It has no database. Restarts clear history. Streamlit Community Cloud would require rewriting the React and FastAPI application.

1. Commit and push the deployment changes to your existing GitHub repository.
2. In Render, create a Blueprint from the repository and select `render.yaml`. The backend uses Python 3.12, installs `backend/requirements.txt` and runs one Uvicorn worker.
3. Set `CORS_ORIGINS` to your exact Vercel HTTPS origin once known, for example `https://your-app.vercel.app`. Redeploy after changing it. WebSocket origins use the same allow-list.
4. In Vercel, import the repository. Set the root directory to `frontend`, framework to Vite, build command to `npm run build`, and output directory to `dist`. Add the two public URLs from `frontend/.env.production.example`, using your Render URL and its `wss://` equivalent. Redeploy after changing build variables.
5. Open the Vercel site. Select an employee and ask a sample question. The initial backend wake-up can take around a minute. Retry if the first connection fails.

The default Render setting is `LLM_PROVIDER=local`. It runs keyword retrieval, access checks and cited excerpts without API keys or OpenAI charges. To enable model responses, set `LLM_PROVIDER=openai` and add `OPENAI_API_KEY` in Render's environment settings. Optional LangSmith credentials also belong only on Render. Never add secrets to Git or to Vercel `VITE_` variables. OpenAI usage is billed separately from hosting.

`CHAT_REQUESTS_PER_HOUR` limits accepted chat runs across the single process to 20 per rolling hour. It is a shared prototype safeguard, not a spending guarantee or per-user control. A restart resets the counter. Use OpenAI project spending limits as an additional control. Persona selection is simulated and traces are visible. Do not connect real confidential sources to this public demo.
