# Enterprise KnowledgeHub

**Ask one question across workplace tools. Get a cited answer based on what you’re allowed to read.**

A new hire setting up a home office needs two facts. HR’s Notion page explains the $500 annual stipend. A Finance PDF in SharePoint sets a 90-day reimbursement deadline. KnowledgeHub brings both policies into one answer and shows where each fact came from.

I built this prototype from scratch in **3 hours**. It runs with **26 synthetic documents**, **5 employee profiles** and **no API key required**.

## Run locally

Install **Python 3.12** with `venv` and **Node.js 20+** with npm. In a Bash terminal on macOS, Linux or Windows via WSL, run this from the repository root.

```bash
./start.sh
```

The first run downloads dependencies, creates `backend/.env` if needed and starts both servers. Open **[localhost:5173](http://localhost:5173)**. Press **Ctrl+C** to stop.

## Architecture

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

### How a question becomes an answer

**1. Plan the search.** The [LangGraph workflow](backend/app/orchestrator/graph.py) coordinates the agents. Local mode searches all four sources using the employee’s question. In AI mode, OpenAI produces a search query and selects relevant sources. Pydantic validates the plan before the workflow dispatches any searches.

**2. Search across tools in parallel.** The [search layer](backend/app/mcp/servers.py) implements an in-process interface modeled on the Model Context Protocol (MCP). Each agent calls the same `search(query, top_k)` tool. The connector returns ranked passages with a stable ID, source, title, link and access metadata. This lets the workflow combine a Notion page and a SharePoint PDF without knowing how either vendor stores documents.

The [retrieval engine](backend/app/rag/vector_store.py) splits documents into passages and ranks keyword matches using TF-IDF and cosine similarity. In AI mode, a source can fall back to OpenAI embeddings when keyword matches are weak. By default, each source returns up to three candidates.

**3. Decide what the employee can use.** [Role-based access control (RBAC)](backend/app/security/rbac.py) checks clearance and department in Python. Synced records also require a grant from the source. The workflow removes duplicates and selects up to four permitted passages. A denied result cannot displace a permitted passage from that final selection.

**4. Build and check the answer.** Local mode returns cited excerpts. AI mode uses retrieval-augmented generation (RAG) to compose an answer from the selected passages. The [synthesis agent](backend/app/agents/synthesis_agent.py) matches each citation to a passage ID and checks that the supporting quote appears in that passage. It also checks quantities, dates and negation. If validation fails, it retries once using the same permitted evidence. After a second claim failure, only independently verified, verbatim sections can appear in a clearly labeled partial answer.

### See why an answer changed

FastAPI streams progress over a WebSocket to the React interface. **Answer Journey** lets you replay the run, see which agents searched, inspect each access decision and follow a validation retry. The **Metrics** tab breaks down latency, token use and estimated cost by agent.

The key-free demo runs locally. An OpenAI key enables generated answers and semantic fallback. Optional LangSmith tracing exports numeric metrics and run identifiers while keeping question text and document excerpts out of the exported traces.

## Connecting enterprise sources

**Each source can be integrated independently.** For example, an organization could start with a single Notion workspace while keeping the other three sources on sample data. The [provider registry](backend/app/connectors/registry.py) sits behind the search tools, so replacing a connector leaves the chat interface, workflow and citation logic in place.

| Source | What the adapter handles today | What a live client must supply |
| --- | --- | --- |
| [Notion](backend/app/connectors/notion.py) | Page and data-source scope, archived pages | Page metadata and text from nested blocks |
| [Slack](backend/app/connectors/slack.py) | Workspace and channel scope, message edits and deletions | Channel history, message events and permalinks |
| [Confluence](backend/app/connectors/confluence.py) | Wiki spaces, page status and source links | Page records and rendered body text |
| [SharePoint](backend/app/connectors/sharepoint.py) | Site, drive and folder scope, PDF updates and removals | Microsoft Graph changes and extracted PDF text |

The [sync engine](backend/app/connectors/sync.py) accepts batches of changes, handles pagination and rate limits, and publishes the updated search index only after a complete refresh succeeds. [Permission mapping](backend/app/connectors/permissions.py) translates source identities into explicit reader grants.

> **Prototype scope** — The app uses [synthetic documents and selectable employees](backend/app/data/synthetic_data.py). Reviewers can inspect denied sample previews. Live vendor access is disabled. Enterprise deployment requires authenticated API clients, verified employee identities, source permission mapping, durable storage and restricted trace access.

## A 15-minute walkthrough

On **Ask**, choose an employee under **Ask as**, enter the question and click **Ask**. For the last two cases, **change only the employee**. Watch how the same search leads to a different answer.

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

## Why I chose this problem

I considered three projects. The deciding factor was how widely the problem could affect people’s everyday work.

| Project | Problem and proposed solution |
| --- | --- |
| **1. Freelancer cash-flow calendar** | A freelancer’s rent is due on the 1st, but a client pays on the 15th. A calendar combining invoices and bills could flag the first day cash runs short, giving the freelancer time to follow up. |
| **2. Bakery surplus pickup board** | At closing time, bakery staff and food-rescue volunteers have a narrow window to coordinate. Unclaimed donations can go to waste. A shared board could let one volunteer reserve a pickup and confirm delivery. |
| **3. Enterprise KnowledgeHub** | Employees often know what they need to do without knowing which team owns the guidance. One search across workplace tools could help them find the relevant instructions and verify the source. |

**A single policy change can affect several teams at once.** When a bank changes its refund rules, support agents have to explain them, managers approve exceptions and Finance issues payments. If the teams follow different versions, a customer can receive conflicting answers and staff may have to redo the work.

The same need arises on a factory floor during an equipment inspection or on an engineering team during a deployment. I chose KnowledgeHub because finding reliable guidance is a recurring task across roles and industries. New hires could work more independently, and experienced colleagues could spend less time answering repeat questions.
