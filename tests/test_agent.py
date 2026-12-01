from app.agent import build_system_prompt
from app.store import InMemoryStore
from tests.conftest import LLMReply, Passage, ToolCall, make_agent

PRICES = Passage("02-services.md", "Prices", "Prices are not published. Request a quote.")


def test_answers_from_knowledge_base_and_reports_cited_source(northstar):
    agent = make_agent(
        replies=[LLMReply("Prices aren't published, but I can get you a quote [02-services.md].")],
        passages=[PRICES],
    )
    result = agent.chat(northstar, "How much is electricity?", [], "conv1")
    assert result.sources == ["02-services.md"]
    assert agent.retriever.queries == [("kb-northstar", "How much is electricity?")]
    assert "Prices are not published" in agent.llm.calls[0][0]["content"]


def test_runs_tool_then_replies_with_reference(northstar):
    store = InMemoryStore()
    agent = make_agent(
        replies=[
            LLMReply(None, [ToolCall("call1", "request_quote", {
                "full_name": "Sam Smith", "business_name": "Smith Bakery",
                "business_email": "sam@smithbakery.co.uk", "telephone": "0191 000 0000"})]),
            LLMReply("Done! Your reference is on its way."),
        ],
        store=store,
    )
    result = agent.chat(northstar, "Yes, that's all correct", [], "conv1")
    assert result.actions[0]["name"] == "request_quote" and result.actions[0]["ok"]
    assert store.records[0]["type"] == "request_quote"
    assert agent.llm.calls[1][-1]["role"] == "tool"
    assert result.handoff is False


def test_safeguarding_bypasses_the_model_and_flags_urgent_handoff(birchcare):
    store = InMemoryStore()
    agent = make_agent(replies=[], store=store)  # FakeLLM fails if called
    result = agent.chat(birchcare, "I think a child is being abused", [], "conv1")
    assert "999" in result.reply
    assert "Designated Safeguarding Lead" in result.reply  # internal: staff procedure
    assert "Stop the conversation" not in result.reply  # bot instructions never reach the user
    assert result.handoff and result.actions[0]["urgent"]
    assert store.records[0]["data"]["urgent"] == "true"
    assert agent.llm.calls == []


def test_stops_after_too_many_tool_rounds(northstar):
    looping = LLMReply(None, [ToolCall("c", "handoff_to_human", {"reason": "x"})])
    agent = make_agent(replies=[looping] * 3)
    result = agent.chat(northstar, "help", [], "conv1")
    assert "01904 935072" in result.reply


def test_system_prompt_includes_client_rules(birchcare):
    prompt = build_system_prompt(birchcare, [])
    assert "Birch Care Group" in prompt
    assert "Never ask for, accept or record" in prompt
    assert "(no matching documents)" in prompt


def test_system_prompt_adds_safeguarding_backstop_for_care_clients(birchcare, northstar):
    assert "urgent" in build_system_prompt(birchcare, []).lower()
    assert "safeguarding" not in build_system_prompt(northstar, []).lower()


def test_model_raised_safeguarding_handoff_gets_the_official_message(birchcare):
    store = InMemoryStore()
    agent = make_agent(
        replies=[
            LLMReply(None, [ToolCall("c1", "handoff_to_human",
                                     {"reason": "URGENT safeguarding: child scared of staff"})]),
            LLMReply("Thanks, the team has been alerted."),
        ],
        store=store,
    )
    result = agent.chat(birchcare, "a kid there is scared of a staff member", [], "conv1")
    assert result.reply == birchcare.safeguarding_response
    assert result.handoff and result.actions[0]["urgent"]
