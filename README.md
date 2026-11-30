# VEXN Receptionist

One AI agent platform serving multiple businesses. Each client gets its own receptionist with its own knowledge base, tone, rules and actions, all driven by a config file rather than new code.

Built for two clients:

| Client | Sector | What the bot does |
|---|---|---|
| **Northstar Utility Group** | Business energy broker | Answers questions, captures quote requests, signs people up to market reports |
| **Birch Care Group** | Children's residential care | Handles local-authority placement enquiries and careers interest, with strict safeguarding guardrails |

## How it works

```
User ──► FastAPI /chat/{client}
           │
           ├─ 1. Guardrails (deterministic, before the model)
           │      safeguarding keywords → 999/NSPCC message + urgent human handoff
           │
           ├─ 2. Retrieve ──► Azure AI Search (one index per client)
           │
           ├─ 3. Reason ───► Azure AI Foundry model (with client's tools)
           │
           ├─ 4. Act ──────► validated tool call ──► Azure Cosmos DB
           │                 (partitioned by client_id)
           │
           └─ 5. Reply with cited sources + action references
```

**Design choices**
- **Config, not code, per client.** `clients/<id>/config.yaml` defines scope, refusals, data it must never collect, actions and handoff contacts. Adding a client means adding a folder.
- **RAG with citations.** The model answers only from the client's own documents and cites the file it used. If the answer isn't there, it says so.
- **The model requests actions; the code decides.** Tool arguments are validated (required fields, email format, unknown fields dropped) before anything is saved.
- **Safety doesn't depend on the model.** For Birch Care, safeguarding concerns are caught before the LLM is called.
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

Built with VS Code and Claude Code.
