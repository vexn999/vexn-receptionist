"""On-prem deployment: local search and storage, per-deployment client lists."""

import pytest
from fastapi.testclient import TestClient

from app.config import load_clients
from app.local import SQLiteRetriever, SQLiteStore, index_clients
from app.main import create_app
from tests.conftest import make_agent


def test_clients_are_split_by_deployment():
    assert set(load_clients(deployment="cloud")) == {"northstar"}
    assert set(load_clients(deployment="on-prem")) == {"birchcare"}
    assert set(load_clients()) == {"northstar", "birchcare"}


def test_birchcare_is_an_internal_on_prem_assistant(birchcare, northstar):
    assert birchcare.deployment == "on-prem" and birchcare.internal
    assert northstar.deployment == "cloud" and not northstar.internal


@pytest.fixture
def retriever(tmp_path):
    r = SQLiteRetriever(tmp_path / "search.db")
    index_clients(r, load_clients())
    return r


def test_local_search_finds_the_right_document(retriever, birchcare):
    passages = retriever.search(birchcare.search_index, "medication administration record")
    assert passages and "medication" in passages[0].source


def test_local_search_is_isolated_per_client(retriever, northstar):
    # Birch Care's medication policy must never surface in Northstar's index.
    assert all("medication" not in p.source
               for p in retriever.search(northstar.search_index, "medication"))


def test_local_search_survives_punctuation(retriever, birchcare):
    assert retriever.search(birchcare.search_index, "what's the \"missing\" policy?*") is not None
    assert retriever.search(birchcare.search_index, "?!") == []


def test_local_store_persists_and_partitions_by_client(tmp_path):
    path = tmp_path / "records.db"
    SQLiteStore(path).save("birchcare", "add_task", {"task": "Book Reg 44 visit"}, "c1")
    SQLiteStore(path).save("northstar", "request_quote", {"full_name": "Sam"}, "c2")
    reopened = SQLiteStore(path)
    assert [r["data"]["task"] for r in reopened.list("birchcare")] == ["Book Reg 44 visit"]
    assert [r["type"] for r in reopened.list("northstar")] == ["request_quote"]


def test_factory_builds_local_backends_for_on_prem(monkeypatch, tmp_path):
    from app.factory import build_agent_from_env

    for name in ["AZURE_SEARCH_ENDPOINT", "AZURE_SEARCH_KEY", "COSMOS_ENDPOINT", "COSMOS_KEY"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEPLOYMENT", "on-prem")
    monkeypatch.setenv("LOCAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "openai-compatible")
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen2.5:3b")
    agent = build_agent_from_env(load_env_file=False)
    assert isinstance(agent.retriever, SQLiteRetriever)
    assert isinstance(agent.store, SQLiteStore)
    assert (tmp_path / "records.db").exists()


def test_demo_instance_serves_every_client_using_cloud_backends(monkeypatch):
    api = TestClient(create_app(agent=make_agent(), deployment="demo"))
    ids = {c["client_id"]: c["deployment"] for c in api.get("/clients").json()}
    assert ids == {"northstar": "cloud", "birchcare": "on-prem"}  # UI labels Birch as a demo copy

    from app.factory import build_agent_from_env

    monkeypatch.setenv("DEPLOYMENT", "demo")
    for name in ["AZURE_SEARCH_ENDPOINT", "AZURE_SEARCH_KEY"]:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="AZURE_SEARCH"):  # demo = Azure backends
        build_agent_from_env(load_env_file=False)


def test_factory_rejects_unknown_deployment(monkeypatch):
    from app.factory import build_agent_from_env

    monkeypatch.setenv("DEPLOYMENT", "moon")
    with pytest.raises(RuntimeError, match="DEPLOYMENT"):
        build_agent_from_env(load_env_file=False)


def test_cloud_instance_never_serves_internal_clients():
    api = TestClient(create_app(agent=make_agent(), deployment="cloud", admin_key="k"))
    assert [c["client_id"] for c in api.get("/clients").json()] == ["northstar"]
    assert api.post("/chat/birchcare", json={"message": "hi"}).status_code == 404


def test_info_says_where_data_and_model_live():
    info = {"deployment": "on-prem", "data_location": "This machine",
            "model": "Azure gpt-4.1-mini", "model_note": "stand-in"}
    api = TestClient(create_app(agent=make_agent(), deployment="on-prem", info=info))
    assert api.get("/info").json() == info
    clients = api.get("/clients").json()
    assert clients == [{"client_id": "birchcare", "display_name": "Birch Care Group",
                        "bot_name": "Birch Care Assistant", "internal": True,
                        "deployment": "on-prem"}]


def test_staff_page_is_served():
    api = TestClient(create_app(agent=make_agent()))
    response = api.get("/staff")
    assert response.status_code == 200 and "x-admin-key" in response.text
