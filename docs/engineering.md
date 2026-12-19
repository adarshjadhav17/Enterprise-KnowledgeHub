# Engineering guide

[Start the app and follow the four demo cases](../README.md)

The launcher chooses local excerpts when the OpenAI key is blank or when started with `LLM_PROVIDER=local ./start.sh`. It uses the original question, all four synthetic sources, TF-IDF ranking and deterministic access checks. The local answer includes permitted matches scoring at least half as high as the best permitted match. The backend validates the excerpts and their citation positions. Local mode has no model confidence estimate or API usage. After changing credentials, stop the launcher and start it again.

## OpenAI workflow

### Multi-agent flow

A **LangGraph StateGraph** coordinates four stages.

1. **Query Understanding Agent** — cleans the question into a search query and selects relevant sources.
2. **Wiki / Notion / Slack / SharePoint-PDF Agents** — call MCP `search` tools that route to independently configured connectors. Selected mock connectors search concurrently in worker threads. They share a lazily initialized synthetic index. Query embeddings are reused only within one request, separately for TF-IDF and OpenAI.
3. **Permission Agent** — deterministic RBAC logic evaluates every candidate chunk against the employee's department and clearance. Denials are logged with a readable reason.
4. **Synthesis Agent** — generates the final answer only from permitted chunks, with inline citations and a confidence score.

The backend requests JSON and validates query plans, synthesis responses and evaluation verdicts with strict Pydantic models. An invalid plan stops retrieval. Synthesis requires each selected chunk to carry an explicit positive access decision. Inline numbers must match the exact chunk IDs in order of first mention. Each cited source must also contain the model’s supporting excerpt, with whitespace normalized. The backend discards the excerpts after verification. The claim consistency check matches each sentence to the cited excerpt by word overlap before checking quantities, dates and negation. A narrow deadline rule accepts an instruction to submit within a stated period when the source rejects late requests with the same subject, duration and reference date. It can reject equivalent paraphrases and miss contradictions involving meaning or scope. It does not establish semantic faithfulness.

If synthesis returns invalid JSON, an invalid answer structure, unsupported citations or inconsistent claims, the agent makes one additional model call. The retry uses the same permitted chunks in the same order and a predefined correction message. The rejected output stays out of prompts and traces. After a second claim failure, only independently validated paragraphs copied as complete sentences from permitted sources can survive. Partial answers carry a visible warning and zero overall confidence. Other validation failures withhold the answer. Empty context and valid abstentions skip the retry.

Answer Journey shows the first failure under guardrails and the final outcome on completion. Synthesis usage and latency include both attempts. The LangSmith Synthesis span reports `retry_count`, `retry_due_to_*`, `retry_recovered` and `failed_due_to_*`. Recovery requires a validated cited answer. A retry can increase model costs and response time.

When evidence is insufficient, the application returns a fixed abstention. When validation fails, it withholds unverified content and flags the check in Answer Journey → Security & Access. Both paths preserve the existing answer format.

The Ask page receives live `TraceEvent` updates over WebSocket. **Answer Journey** replays the events from the backend’s in-memory run history. Both views distinguish skipped, unavailable and failed agents. History keeps active runs plus the most recent 100 finished runs per process by default. Set `RUN_HISTORY_LIMIT` to a positive integer to change this. Restarting the backend clears local history. Leaving Ask closes its WebSocket.

### Security model (RBAC)

* **PUBLIC** — visible to everyone.
* **INTERNAL** — visible to employees with INTERNAL or CONFIDENTIAL clearance.
* **CONFIDENTIAL** — visible only to users with CONFIDENTIAL clearance who belong to the owning department, or to Executives.

The policy is enforced in `backend/app/security/rbac.py` and documented in `backend/app/skills/permission_agent.skill.md`, keeping the security logic auditable and outside the prompt.

### Explainability & observability

* Generated answers include cited sources and a model-reported confidence score. Local excerpts have no model confidence score.
* The Security & Access tab shows denied chunks and the reason for each decision.
* Answer Journey → Metrics shows per-agent latency, chat and embedding usage, semantic fallbacks, index builds, and estimated costs. When tracing is configured, copy the trace ID or filter LangSmith by the `local_run_id` metadata field. A local ID does not confirm successful delivery.
* LangSmith receives numeric summaries, guardrail outcomes, fixed agent names and generated identifiers. Raw queries, user profiles, source text, evidence quotes and answers stay out of these traces. Source spans include mean and top similarity scores. Scores describe retrieval behavior and cannot establish answer quality.
* The root trace retains chat-only `tokens` and `cost_usd`. Its `total_cost_usd` includes estimated embedding costs. Shared index and query calls count once under the source that made each call. Counts represent SDK calls, excluding internal retries. Failed calls and missing usage are flagged separately. The default `PRICE_EMBEDDING_PER_1K` is $0.00002 for [text-embedding-3-small](https://developers.openai.com/api/docs/models/text-embedding-3-small). Update the rate if your model or billing changes.

### Voice input

Questions and answers use English. Voice input uses the browser Web Speech API, so no additional backend service is required.

## Search configuration

Set `OPENAI_API_KEY` in `backend/.env`. Optional LangSmith metrics use `LANGSMITH_METRICS_ENABLED`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` and the endpoint for your account region. Keep automatic LangChain tracing off to limit exports to the metrics selected by the application.

In OpenAI mode, each mock source ranks local TF-IDF matches by descending cosine similarity. The lexical index counts titles twice and keeps hyphenated terms together. Semantic embeddings and synthesis still use the original chunk text. When no positive keyword match meets the configured cutoff, the source can fall back to OpenAI embeddings. This can incur embedding charges even when weak keyword matches exist. Both paths discard nonpositive scores and return up to the configured limit. Concurrent workers in a request share one index initialization attempt, including failures. A later request can retry. Offline evaluations keep external embedding calls disabled.

| Setting | Default | Effect |
| --- | ---: | --- |
| `TFIDF_MIN_SCORE` | 0.10 | Minimum keyword similarity |
| `SEMANTIC_MIN_SCORE` | 0.25 | Minimum embedding similarity. For at least four candidates the cutoff also has to meet the source median plus one median absolute deviation. |
| `MAX_CONTEXT_CHUNKS` | 4 | Maximum number of distinct permitted chunks passed to synthesis |

After RBAC the system ranks candidates by the fraction of the score range above the method's base cutoff, breaking ties by chunk ID. This heuristic is not a probability. The semantic default needs validation on labeled embedding results. Custom providers should return normalized scores between zero and one. Denied chunks and duplicate text do not consume context slots. Answer Journey → Security & Access shows raw similarity, method, rank and the position used for citations.

## Run evaluations

```bash
cd backend
venv/bin/python -m unittest discover -s app/eval
OPENAI_API_KEY="" venv/bin/python -m app.eval.eval_runner
```

The default benchmark runs offline even with API keys configured. It exercises the mock MCP registry, deterministic permission checks and context selection. It bypasses query planning and semantic fallback. A failed check exits with status 1.

- 37 queries cover all 26 documents. Precision@3, Recall@3 and MRR use the 33 queries with labeled evidence, including restricted evidence before context selection. Three queries have two targets. Fixed-denominator Precision@3 therefore tops out at 36/99. Four unrelated queries must return zero candidates.
- Independent labels check all 130 persona/document combinations. Separate fixtures check injection and PII flags, citation mismatches, invented quotes, numeric contradictions and empty-context abstention. These fixtures cannot establish general factual accuracy.
- Three batches of five personas query the same restricted topic concurrently. Latency and throughput include local retrieval, filtering and scoring, including index startup. These small samples do not predict end-to-end production latency.

From the backend directory, combine any of these flags with `venv/bin/python -m app.eval.eval_runner`.

| Flag | Effect |
| --- | --- |
| `--report /tmp/ekh-phase7.json` | Write case IDs, outcomes, counts and timings without queries, answer text or document contents. |
| `--trace-metrics` | Queue numeric summary metrics through the configured LangSmith integration. |
| `--live` | After offline checks pass, use the configured OpenAI key for paid synthesis and judging on the original eight cases. Only permitted context goes to models. Require expected citations and a faithful verdict without unsupported claims, or abstention for restricted-only questions. Report token usage, model latency and estimated cost at configured rates. |

The benchmark rejects duplicate chunk IDs and mismatches between a synthetic document and its labeled chunk before synthesis. If a model request fails, the run continues and exits with status 1. The JSON report records the failed stage and a sanitized error category. Usage totals include only reported tokens. An unavailable provider can leave those totals at zero even when calls were attempted.

## Project structure

```text
Enterprise-KnowledgeHub/
├── README.md
├── .env.example
├── start.sh
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py                FastAPI entrypoint
│       ├── config.py              Settings and provider selection
│       ├── orchestrator/          LangGraph workflow, tracing, state
│       ├── agents/                Query, Retrieval, Permission, Synthesis
│       ├── connectors/            Source registry, mock search and incremental sync
│       ├── mcp/                   MCP servers by data source
│       ├── rag/                   Chunker, embeddings, vector store
│       ├── skills/                Versioned agent/policy skill files
│       ├── security/              RBAC and guardrails
│       ├── data/                  Synthetic enterprise knowledge base
│       ├── eval/                  Evaluation dataset and harness
│       ├── observability/         Cost/latency accounting, run registry
│       ├── models/                Shared Pydantic schemas
│       └── routers/               Chat WS, flow REST, users REST
└── frontend/
    ├── package.json
    └── src/
        ├── pages/Chat.tsx         Persona-aware, voice-enabled chat
        ├── pages/Flow.tsx         Answer Journey page
        ├── components/            AgentGraph, MetricsPanel, SecurityPanel...
        ├── hooks/                 useChatRun, useUsers, useVoiceInput
        └── styles/index.css       Design tokens
```

## Troubleshooting

| Symptom                      | Likely cause / fix                                                                                  |
| ---------------------------- | --------------------------------------------------------------------------------------------------- |
| Chat connection error        | Backend is not running, or `VITE_WS_BASE_URL` does not match the backend host/port                  |
| `#/flow` shows "No runs yet"  | No question has been asked in the current backend process; the in-memory registry resets on restart |
| Mic button is missing        | Browser does not support Web Speech API; Chrome/Edge recommended, with graceful fallback to text    |
| OpenAI returns `401`         | Check `OPENAI_API_KEY` in `backend/.env`, then restart the backend                                          |
| Live evaluation is unavailable | Check the OpenAI key and explicitly use `--live` for paid model checks                        |

## Extending the system

### Knowledge source providers

The backend reads four independent settings from `backend/.env`. Each defaults to `mock`. This checkout ships with synthetic data and no live service bindings. An unknown selection stops startup so a configuration mistake cannot silently substitute demo data.

```dotenv
WIKI_PROVIDER=mock
NOTION_PROVIDER=mock
SLACK_PROVIDER=mock
SHAREPOINT_PROVIDER=mock
```

**Vendor adapters (offline).** Run `venv/bin/python -m app.connectors` from `backend` to check field presence and scope formatting without sending credentials or making API calls. Missing vendor fields are expected in mock mode. The checker reports the first configuration issue for each source. Configuration values belong only in `backend/.env`. Keep the shared `.env.example` free of real credentials.

| Module in `backend/app/connectors/` | Required settings | Optional settings |
| --- | --- | --- |
| `notion.py` | `NOTION_API_TOKEN` and at least one of `NOTION_PAGE_IDS`, `NOTION_DATA_SOURCE_IDS` | Both ID lists can be used together |
| `slack.py` | `SLACK_BOT_TOKEN`, `SLACK_WORKSPACE_ID`, `SLACK_CHANNEL_IDS` | `SLACK_HISTORY_DAYS` defaults to 90 |
| `sharepoint.py` | `SHAREPOINT_TENANT_ID`, `SHAREPOINT_CLIENT_ID`, `SHAREPOINT_CLIENT_SECRET`, `SHAREPOINT_SITE_ID`, `SHAREPOINT_DRIVE_ID` | `SHAREPOINT_FOLDER_ID` narrows the drive to a subtree |
| `confluence.py` (Wiki) | `CONFLUENCE_BASE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN`, `CONFLUENCE_SPACE_IDS` | The HTTPS base URL may include the trailing `/wiki` |

Use comma-separated IDs for list fields. Each adapter converts supplied metadata and text into the existing upsert/delete format. The application rejects `live` at startup, even with complete settings. Remaining integration work includes vendor authentication, network clients, pagination, Notion block traversal, Confluence text rendering, PDF extraction, and trusted identity and permission feeds. No vendor requests run in mock mode.

`permissions.py` maps expanded provider principals to application IDs using a trusted per-workspace dictionary. Unknown principals fail validation. Never derive access grants from document content. The existing sync engine reads `SYNC_MAX_RETRIES` and `SYNC_TIMEOUT_SECONDS`. `SYNC_INTERVAL_MINUTES` (30), `SYNC_BATCH_SIZE` (100) and Slack history length are reserved for a future scheduler and vendor clients. Current sync remains search-triggered.

**Incremental sync.** Bind one `SyncConnector` per source and workspace at application startup. Its async token provider returns a fresh or cached `SecretStr` per fetch. The adapter implements `ChangeFeed.fetch(cursor, token)` in `backend/app/connectors/sync.py`. Keep credentials, raw responses and cursors out of logs. Use the existing MCP client construction site in `app/mcp/servers.py` to inject bindings. The following example assumes the feed, credential provider and policy map are already supplied by the application.

```python
notion = SyncConnector("notion", notion_feed, token_provider, policies)
registry = build_registry(get_settings(), synced={"notion": notion})
mcp_client = MCPClient(registry)
```

Select `NOTION_PROVIDER=sync` only after installing that binding. Missing or mismatched bindings fail at startup. The other provider variables work independently. The SharePoint source ID is `sharepoint_pdf`. The offline benchmark always uses the mock registry.

- Start at cursor `None` with a full snapshot. Return ordered `ChangePage` records with the source, changes, next cursor and `more` flag. A terminal page with no changes may keep its cursor. Use opaque, stable document IDs. The connector namespaces them by source.
- Return full upserts for edits and permission changes, and deletes for removals or lost visibility. Use canonical HTTPS links without embedded credentials, query strings or fragments. The connector checks for changes on every search, commits only complete batches and rebuilds the local TF-IDF index when documents change. Failed refreshes never serve stale rows. Documents and cursors live in memory and restart from a fresh snapshot.
- Map provider permissions to trusted `SourcePolicy` entries with department, sensitivity and explicit application reader IDs. Unknown policies fail the refresh. Empty reader lists deny all users. RBAC still checks clearance and department. Denied synced results hide their text, URL and title. Demo data retains its original previews.
- Translate throttling into `RateLimited(retry_after)` in seconds. Long waits pause subsequent fetches for that connector. Defaults allow one initial attempt and three retries per page, a ten-second timeout per attempt, two seconds maximum inline wait and 100 pages per refresh. Authentication and validation errors must propagate without transient retries. Answer Journey and LangSmith report numeric sync counts.

Run `venv/bin/python -m unittest app.eval.test_sync` from `backend` for working synthetic feed examples across all four sources. Direct search integrations can still implement `KnowledgeSource.search(query, top_k)` and return ranked `KnowledgeChunk` records through the registry.

Connectors may raise `SourceUnavailable` for temporary outages. Chat shows a warning when only some sources respond. If all selected sources are unavailable, the run stops before synthesis. Invalid metadata and duplicate chunk IDs also stop the run. The metrics panel sums agent time, which can exceed elapsed time when searches overlap.

Keep real data disconnected until source permissions and authenticated identities are mapped to deterministic access checks and demo-only trace visibility is restricted. Mock sources use synthetic documents in both local and OpenAI modes.

* **Swap the vector store:** replace `backend/app/rag/vector_store.py` with pgvector, Pinecone, or Weaviate. Mock and synced connectors share the vector store implementation with separate indexes.
* **Add a new source:** update `SOURCE_NODE_MAP` in `backend/app/orchestrator/graph.py`, register the connector, source type, provider setting and MCP server mapping, and update the frontend agent labels and graph positions.
* **Tighten RBAC:** update `backend/app/security/rbac.py`; the skill file documents the policy in plain language for security and compliance review.


## Validation limits and pilot design

The [walkthrough test](../backend/app/eval/test_readme_demo.py) exercises all four README examples through the chat WebSocket. The offline benchmark covers 37 retrieval scenarios and 130 employee–document access decisions. Claim checks can miss changes in rate units, such as a daily amount restated as a weekly amount. Add tests for rates and units before relying on generated policy summaries.

To assess usefulness, compare the time new hires need to reach a correct, cited answer using a curated directory and KnowledgeHub. Track follow-up questions and inspect every denial. If the directory performs equally well, prefer the simpler option. If gaps in documentation account for most errors, prioritize repairing the source material. A pilot should start with a single read-only source, authenticated identities and restricted traces. Any restricted content appearing in an answer should block rollout.
