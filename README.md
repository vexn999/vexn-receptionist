# VEXN Receptionist

One AI agent platform serving multiple businesses. Each client gets its own receptionist with its own knowledge base, tone, rules and actions, all driven by a config file rather than new code.

Built for two clients with opposite needs:

| Client | Who uses it | Where it runs | What it does |
|---|---|---|---|
| **Northstar Utility Group** (business energy broker) | Customers on the website, and staff | **Cloud** (Azure) | Answers questions, captures quote requests and market-report sign-ups; staff see them at `/staff` |
| **Birch Care Group** (children's residential care) | The director and managers, internally. Never on the website | **On-prem** (their own server) | Answers questions on policies, procedures and inspections; adds tasks; hard safeguarding guardrail |

## One codebase, three deployments

Each client's `config.yaml` says where it belongs (`deployment: cloud` or `on-prem`). Each running instance sets `DEPLOYMENT` and only serves its own clients:

| `DEPLOYMENT` | Serves | Search | Records | Model (`LLM_PROVIDER`) |
|---|---|---|---|---|
| `cloud` | Public clients | Azure AI Search | Cosmos DB | Azure AI Foundry |
| `on-prem` | Internal clients | SQLite FTS5 on the server | SQLite on the server | A local OpenAI-compatible server (Ollama, LM Studio, vLLM), or Azure while prototyping |
| `demo` | Everyone, with sample documents | Azure AI Search | Cosmos DB | Azure AI Foundry |

The page banner always says where data and the model live, including when an on-prem instance is temporarily using a cloud model.

```bash
# Birch Care on-prem (documents and records stay in ./data)
DEPLOYMENT=on-prem uvicorn app.main:app --port 8001
# ...with a model on the same server
DEPLOYMENT=on-prem LLM_PROVIDER=openai-compatible LOCAL_LLM_MODEL=qwen2.5:7b uvicorn app.main:app --port 8001
```

Embed the public assistant on a website:

```html
<iframe src="https://<your-app>/?client=northstar&embed=1" style="width:400px;height:600px;border:0"></iframe>
```

Birch Care's policy documents are **SAMPLE** documents written for this prototype. They are not Birch Care's approved policies, and the assistant says so in its answers.

## How it works

```
User ──► FastAPI /chat/{client}
           │
           ├─ 1. Guardrails (deterministic, before the model)
           │      safeguarding keywords → 999/NSPCC message + urgent human handoff
           │
           ├─ 2. Retrieve ──► Azure AI Search, or SQLite FTS5 on-prem (one index per client)
           │
           ├─ 3. Reason ───► Azure AI Foundry, or a local model on-prem (with client's tools)
           │
           ├─ 4. Act ──────► validated tool call ──► Cosmos DB, or SQLite on-prem
           │                 (partitioned by client_id)
           │
           └─ 5. Reply with cited sources + action references
```

**Design choices**
- **Config, not code, per client.** `clients/<id>/config.yaml` defines scope, refusals, data it must never collect, actions and handoff contacts. Adding a client means adding a folder.
- **RAG with citations.** The model answers only from the client's own documents and cites the file it used. If the answer isn't there, it says so.
- **The model requests actions; the code decides.** Tool arguments are validated (required fields, email format, unknown fields dropped) before anything is saved.
- **Safety doesn't depend on the model.** For Birch Care, safeguarding concerns are caught before the LLM is called. If the model spots a concern the keywords missed, it flags it, and the code (not the model) sends the official safeguarding message.
- **Data location is a deployment choice, not a rewrite.** Search, storage and the model sit behind small interfaces, so the same agent runs on Azure or on a client's own server.
- **Bounded agent loop.** Max three tool rounds, then a graceful fallback to a human.
- **Tenant isolation.** Separate search index per client, Cosmos partition per client, and a client can only call its own actions.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # fill in your Azure values
python -m scripts.ingest          # upload knowledge bases to AI Search
uvicorn app.main:app --reload     # open http://localhost:8000
```

## Tests

```bash
pytest -q
```

The tests use fakes for the model, search and database, so they run in under a second with no Azure account. GitHub Actions runs them and builds the Docker image on every push and pull request.

## Deploy

```bash
docker build -t vexn-receptionist .
```

Deploy the image to Azure Container Apps. The same image runs on Kubernetes (AKS).

## Next steps
- Managed identity instead of API keys
- Hybrid (vector + keyword) search with semantic ranking
- Conversation logging and evaluation set per client
- React chat widget that clients embed on their own sites
- Local model benchmarking for Birch Care's server hardware
- Authentication for internal assistants (currently relies on the server being on the internal network)

Built with VS Code and Claude Code.
