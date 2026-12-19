# Enterprise KnowledgeHub

**Ask one question across workplace tools. Get a cited answer based on what you’re allowed to read.**

A new hire setting up a home office needs two facts. HR’s Notion page explains the $500 annual stipend. A Finance PDF in SharePoint sets a 90-day reimbursement deadline. KnowledgeHub brings both policies into one answer and shows where each fact came from.

Built as a prototype in **3 hours** · **26 synthetic documents** · **5 employee profiles** · **no API key required** (add your own OpenAI and LangSmith keys for [full capabilities](#add-your-own-keys-for-full-capabilities-optional))

[The problem](#1-the-problem) · [Approach](#2-approach) · [Run it](#3-run-it-locally) · [Walkthrough](#4-walkthrough) · [How it works](#5-how-it-works) · [Status](#6-implemented-mocked-deferred) · [Next steps](#8-time-spent-and-what-i-would-investigate-next)

<!-- ![KnowledgeHub answering a two-policy question with citations](docs/screenshots/hero.png) -->

> **Full write-up:** [Choosing and shaping the problem (PDF)](docs/writeup.pdf) <!-- [CONFIRM link] -->. This README covers the essentials and shows how to run the prototype.

---

## 1. The problem

### Three problems I considered

| | Where I encountered it | Who experiences it | What happens when it stays unsolved |
| --- | --- | --- | --- |
| **Freelancer cash-flow calendar** | [Your own story or someone you know] | Freelancers whose rent is due on the 1st while a client pays on the 15th | The first cash shortfall is predictable, but nobody sees it in time. Bills go late and follow-ups on invoices start too late. |
| **Bakery surplus pickup board** | [Your own story or someone you know] | Bakery staff and food-rescue volunteers, who have a narrow window at closing time | Donations are never claimed and go to waste. Coordination happens by phone or text. |
| **Enterprise KnowledgeHub** | [Your own story: a job, an internship, a team you worked with] | New hires and anyone who knows what they need to do but not which team owns the guidance | People ask colleagues the same questions repeatedly. Some follow an outdated policy and get conflicting answers. Others never find the answer. |

### Why I chose KnowledgeHub

**A single policy change can affect several teams at once.** When a bank changes its refund rules, support agents have to explain them, managers approve exceptions and Finance issues payments. If the teams follow different versions, a customer receives conflicting answers and staff redo the work. The same need arises on a factory floor during an equipment inspection or on an engineering team during a deployment.

I ranked it above the other two because finding reliable guidance is a recurring task across roles and industries, so a fix has the widest reach. New hires could work more independently, and experienced colleagues could spend less time answering repeat questions.

### What I observed vs. what I’m assuming

| Observed | Assumed (not yet validated) |
| --- | --- |
| [Something you saw firsthand, e.g. the same question asked in Slack repeatedly] | Employees would use a single search box over separate tool searches |
| [Policy details spread across tools, e.g. a benefit in Notion and a deadline in a PDF] | Answers with citations are trusted more than answers without them |
| [Access to some documents is restricted] | Most questions need two sources or fewer |

---

## 2. Approach

- **How people handle it today:** [e.g. search each tool separately, ask a colleague in Slack, email HR or Finance]. The cost is time, and the answer may come from an outdated page.
- **What a better outcome means:** One question, one answer, and every fact traced to its source. An employee never sees content they aren’t cleared to read.
- **Smallest useful first step:** Answer one question correctly by combining two sources, for one employee, with the permission check applied before an answer is generated. This is the workflow the prototype implements.
- **Alternative I considered and rejected:** [e.g. consolidating everything into a single wiki, which is a process change.] I did not choose it because [it takes many months of migration and doesn’t fix the problem of new documents landing in other tools].
- **Where AI, software and process each fit:**
  - *Conventional software:* connectors, search, access control and citation checks. These need to be predictable and auditable.
  - *AI (optional):* planning the search and writing the answer from permitted passages. The prototype also works without it.
  - *Process change (deferred):* naming an owner for each policy, so duplicates don’t accumulate.
- **How the first step connects to the larger opportunity:** Each source sits behind the same search interface, so Notion, Slack, Confluence and SharePoint can be connected one at a time. See [Connecting enterprise sources](#7-connecting-enterprise-sources).
- **What I’d need to learn:** [e.g. which questions employees really ask, how often one document answers them, how real permission models map to clearance levels].
- **What would make me decide it’s not worth solving:** [e.g. most questions are answered from one source already, permission mapping can’t be made reliable per tool, or users don’t trust cited answers enough to stop asking people].

---

## 3. Run it locally

Install **Python 3.12** with `venv` and **Node.js 20+** with npm. In a Bash terminal on macOS, Linux or Windows via WSL, run this from the repository root.

```bash
./start.sh
```

The first run downloads dependencies, creates `backend/.env` if needed and starts both servers. Open **[localhost:5173](http://localhost:5173)**. Press **Ctrl+C** to stop.

| | |
| --- | --- |
| **Dependencies** | Python packages in [backend/requirements.txt](backend/requirements.txt) and Node packages in [frontend/package.json](frontend/package.json) <!-- [CONFIRM file names] --> |
| **Sample data** | [26 synthetic documents and 5 employees](backend/app/data/synthetic_data.py) |
| **API keys** | Not needed. Add your own OpenAI and LangSmith keys to unlock AI mode and metrics export. See [below](#add-your-own-keys-for-full-capabilities-optional). |
| **Optional tracing** | LangSmith exports numeric metrics and run IDs only, never question text or document excerpts. Off by default (`LANGSMITH_METRICS_ENABLED=false`). |

### Add your own keys for full capabilities (optional)

The demo is fully usable without any keys. **Anyone running it, including reviewers, can add their own keys to unlock the rest of the project.** Keys stay on your machine in `backend/.env`, which is git-ignored, and are never part of the repository.

| Key | What it unlocks | How to enable |
| --- | --- | --- |
| **OpenAI API key** | **AI mode.** OpenAI plans the search and picks relevant sources, composes the answer from permitted passages (RAG), and provides the embedding fallback when keyword matches are weak. The validation checks still run on every generated answer. | Set `OPENAI_API_KEY=<your key>` |
| **LangSmith API key** | **Run metrics export.** Sends numeric metrics and run identifiers to your LangSmith project. Question text and document excerpts are kept out of the exported traces. | Set `LANGSMITH_API_KEY=<your key>` and `LANGSMITH_METRICS_ENABLED=true` |

1. Open `backend/.env`. It is created the first time you run `./start.sh`.
2. Paste your key or keys next to the settings above.
3. For LangSmith, make sure `LANGSMITH_ENDPOINT` matches the region where your key was created. The default is `https://aws.api.smith.langchain.com`. You can also change `LANGSMITH_PROJECT`, which defaults to `Enterprise-KnowledgeHub`.
4. Stop the app with **Ctrl+C** and run `./start.sh` again.

The OpenAI key is the one that changes the answers you see. LangSmith adds observability only, and the in-app **Answer Journey** and **Metrics** tabs work without it. Both keys are optional and independent, so you can add either one alone. Running in AI mode makes paid OpenAI API calls on your account. Token use and estimated cost per agent appear in the **Metrics** tab.

### Configuration

Settings live in `backend/.env`, created on first run. The template is [.env.example](.env.example), and the defaults work as they are.

| Setting | Default | What it does |
| --- | --- | --- |
| `OPENAI_API_KEY` | empty | Set it to switch from local mode to AI mode |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Model used for search planning and answer synthesis |
| `EMBEDDING_PROVIDER` | `tfidf_openai_fallback` | Rank with TF-IDF first, fall back to OpenAI embeddings (`text-embedding-3-small`) when keyword matches are weak |
| `TOP_K_PER_SOURCE` | `3` | Candidate passages returned by each source |
| `MAX_CONTEXT_CHUNKS` | `4` | Maximum permitted passages sent to synthesis |
| `WIKI_PROVIDER`, `NOTION_PROVIDER`, `SLACK_PROVIDER`, `SHAREPOINT_PROVIDER` | `mock` | Where each source reads from. Keep `mock` until live clients are installed. |

---

## 4. Walkthrough

On **Ask**, choose an employee under **Ask as**, enter the question and click **Ask**. Cases 1 and 2 are the **representative use case**. Cases 3 and 4 are the **difficult case**: the same search, run for two different employees. For case 4, **change only the employee**.

### 1. Find a benefit

**Oscar Tully · New Hire**

> How many days of PTO do I get per year?

Full-time employees receive **20 days per year** and can carry over up to five unused days. Look for the *Paid Time Off (PTO) Policy* citation.

<!-- ![Oscar's PTO answer and the Notion source](docs/screenshots/01-pto.png) -->

### 2. Connect two policies

**Oscar Tully · New Hire**

> tell me remote work policy and the expense reimbursement process

Look for two citations. *Remote Work and Hybrid Policy* covers Tuesday–Thursday office attendance for hybrid teams and the **$500 annual stipend**. *Expense Reimbursement Policy.pdf* explains receipt requirements and the **90-day deadline**.

<!-- ![Remote work and reimbursement with both sources visible](docs/screenshots/02-two-policies.png) -->

### 3. Inspect a denied result

**Oscar Tully · New Hire**

> What are the compensation bands and equity vesting terms?

The assistant should say it lacks enough information and give **no compensation details**. Open **Answer Journey → Security & Access**. The search found *Compensation Bands and Equity Grants*, but Oscar’s clearance excluded it from the answer.

<!-- ![Access decision denying Oscar the confidential HR document](docs/screenshots/03-denied.png) -->

### 4. Repeat the question with HR clearance

**Tyrion Lannister · VP People**

> What are the compensation bands and equity vesting terms?

Tyrion can read the HR document. The answer should cite it, explain that bands depend on level and location tier, and describe **four-year vesting with a one-year cliff**. The document contains no salary figures, so the answer should give none.

<!-- ![Tyrion's permitted answer and HR citation](docs/screenshots/04-hr.png) -->

### 5. Invalid input

**Any employee**

> [An off-topic or empty question, e.g. `asdf` or “What is the weather in Paris?”]

Expected: [the assistant explains there is insufficient information and cites nothing]. <!-- [Run it and paste the real output here] -->

---

## 5. How it works

The key design decision is **where permissions take effect**. Search can find a highly relevant document that an employee cannot read. KnowledgeHub checks access before building the context for the answer, so that document never reaches the synthesis model.

```mermaid
flowchart TD
    UI["React + TypeScript · Ask"] -->|Question and employee| API["FastAPI · WebSocket"]
    API --> Plan["LangGraph · Query understanding"]
    Plan --> Search["MCP-style search tools · Parallel retrieval"]
    Search --> W["Wiki"]
    Search --> N["Notion"]
    Search --> S["Slack"]
    Search --> P["SharePoint PDFs"]
    W & N & S & P --> Access["Permission agent · Deterministic RBAC"]
    Access -->|Permitted| Rank["Rank and deduplicate passages"]
    Access -->|Denied| Exclude["Exclude from answer context"]
    Rank -->|Evidence available| Answer["Cited excerpts or AI synthesis"]
    Rank -->|No evidence| Abstain["Explain insufficient information"]
    Answer --> Check["Validate citations and claims"]
    Check --> Result["Answer, verified sections or abstention"]
    API -. Run events .-> Journey["Answer Journey · Replay and metrics"]
```

**1. Plan the search.** The [LangGraph workflow](backend/app/orchestrator/graph.py) coordinates the agents. Local mode searches all four sources using the employee’s question. In AI mode, OpenAI produces a search query and selects relevant sources. Pydantic validates the plan before the workflow dispatches any searches.

**2. Search across tools in parallel.** The [search layer](backend/app/mcp/servers.py) implements an in-process interface modeled on the Model Context Protocol (MCP). Each agent calls the same `search(query, top_k)` tool and gets ranked passages with a stable ID, source, title, link and access metadata. The [retrieval engine](backend/app/rag/vector_store.py) splits documents into passages and ranks them with TF-IDF and cosine similarity. In AI mode, a source can fall back to OpenAI embeddings when keyword matches are weak. Each source returns up to three candidates.

**3. Decide what the employee can use.** [Role-based access control (RBAC)](backend/app/security/rbac.py) checks clearance and department in Python. Synced records also require a grant from the source. The workflow removes duplicates and selects up to four permitted passages. A denied result cannot displace a permitted passage from that final selection.

**4. Build and check the answer.** Local mode returns cited excerpts. AI mode uses retrieval-augmented generation (RAG) to compose an answer from the selected passages. The [synthesis agent](backend/app/agents/synthesis_agent.py) matches each citation to a passage ID and checks that the supporting quote appears in that passage. It also checks quantities, dates and negation. If validation fails, it retries once with the same permitted evidence. After a second failure, only independently verified, verbatim sections appear, in a clearly labeled partial answer.

**5. See why an answer changed.** FastAPI streams progress over a WebSocket to the React interface. **Answer Journey** lets you replay the run, see which agents searched, inspect each access decision and follow a validation retry. The **Metrics** tab breaks down latency, token use and estimated cost by agent.

---

## 6. Implemented, mocked, deferred

| Status | What |
| --- | --- |
| ✅ **Implemented** | LangGraph workflow · parallel search across four sources · TF-IDF retrieval with optional embedding fallback · deterministic RBAC applied before synthesis · citation and claim validation with one retry and partial-answer fallback · Answer Journey replay and per-agent metrics · connector adapters, sync engine and permission mapping (exercised on sample data) |
| 🧪 **Mocked** | All 26 documents and 5 employees are synthetic · all four source providers default to `mock` · employee identity is a dropdown, not a login · the “MCP” layer is in-process and modeled on the protocol, not a real MCP server · no live calls to Notion, Slack, Confluence or SharePoint |
| ⏳ **Deferred** | Authenticated vendor API clients · verified employee identity (SSO) · mapping real source permissions to grants · scheduled syncs (`SYNC_INTERVAL_MINUTES` and `SYNC_BATCH_SIZE` are reserved settings) · durable storage for the index and run history (only the last `RUN_HISTORY_LIMIT` traces are kept locally) · restricted access to traces · evaluation against real employee questions |

---

## 7. Connecting enterprise sources

**Each source can be integrated independently.** For example, an organization could start with a single Notion workspace while keeping the other three sources on sample data. The [provider registry](backend/app/connectors/registry.py) sits behind the search tools, so replacing a connector leaves the chat interface, workflow and citation logic in place.

| Source | What the adapter handles today | What a live client must supply |
| --- | --- | --- |
| [Notion](backend/app/connectors/notion.py) | Page and data-source scope, archived pages | Page metadata and text from nested blocks |
| [Slack](backend/app/connectors/slack.py) | Workspace and channel scope, message edits and deletions | Channel history, message events and permalinks |
| [Confluence](backend/app/connectors/confluence.py) | Wiki spaces, page status and source links | Page records and rendered body text |
| [SharePoint](backend/app/connectors/sharepoint.py) | Site, drive and folder scope, PDF updates and removals | Microsoft Graph changes and extracted PDF text |

Each source is switched with its `*_PROVIDER` setting (default `mock`). [.env.example](.env.example) already lists the credentials each live client expects: Notion page or data-source IDs, Slack channel IDs, Confluence space IDs and the SharePoint site, drive and folder IDs.

The [sync engine](backend/app/connectors/sync.py) accepts batches of changes, handles pagination and rate limits, and publishes the updated search index only after a complete refresh succeeds. [Permission mapping](backend/app/connectors/permissions.py) translates source identities into explicit reader grants.

> **Prototype scope:** Live vendor access is disabled. Reviewers can inspect denied sample previews. Enterprise deployment requires authenticated API clients, verified employee identities, source permission mapping, durable storage and restricted trace access.

---

## 8. Time spent and what I would investigate next

**Time spent:** about 3 hours. <!-- [CONFIRM and optionally break down: planning / build / write-up] -->

**Next, in order:**

1. **Test with real questions.** Collect what employees actually ask and measure how often the answer needs one source versus two or more.
2. **Validate permission mapping.** Connect one live source (Notion first) and check that its real permissions translate correctly into reader grants.
3. **Measure answer quality.** Build an evaluation set of questions with known answers and track citation accuracy and abstention rates.
4. **Check trust and adoption.** Find out whether cited answers actually reduce repeat questions to colleagues.

---

## Repository map

| Path | Purpose |
| --- | --- |
| `backend/app/orchestrator/` | LangGraph workflow |
| `backend/app/agents/` | Search, permission and synthesis agents |
| `backend/app/security/` | RBAC rules |
| `backend/app/connectors/` | Source adapters, registry, sync and permission mapping |
| `backend/app/data/` | Synthetic documents and employees |
| `frontend/` | React + TypeScript interface |
| `docs/` | Write-up and screenshots |
| `.env.example` | Template for every setting, including live-connector credentials |
| `start.sh` | One-command setup and launch |
