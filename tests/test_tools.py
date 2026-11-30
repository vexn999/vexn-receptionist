from app.tools import build_tool_schemas, execute_tool

VALID_QUOTE = {
    "full_name": "Sam Smith",
    "business_name": "Smith Bakery",
    "business_email": "sam@smithbakery.co.uk",
    "telephone": "0191 000 0000",
}


def test_schemas_mark_required_fields(northstar):
    schemas = {t["function"]["name"]: t["function"] for t in build_tool_schemas(northstar)}
    params = schemas["request_quote"]["parameters"]
    assert params["required"] == list(VALID_QUOTE)
    assert params["additionalProperties"] is False


def test_saves_valid_request(northstar, store):
    result = execute_tool(northstar, store, "request_quote", VALID_QUOTE, "conv1")
    assert result["ok"] and len(result["reference"]) == 8
    assert store.list("northstar")[0]["data"]["business_name"] == "Smith Bakery"


def test_rejects_missing_fields_and_saves_nothing(northstar, store):
    result = execute_tool(northstar, store, "request_quote", {"full_name": "Sam"}, "conv1")
    assert not result["ok"] and "telephone" in result["missing"]
    assert store.records == []


def test_rejects_bad_email(northstar, store):
    args = {**VALID_QUOTE, "business_email": "not-an-email"}
    result = execute_tool(northstar, store, "request_quote", args, "conv1")
    assert result == {"ok": False, "error": "Invalid email address", "field": "business_email"}


def test_drops_fields_not_in_config(northstar, store):
    args = {**VALID_QUOTE, "card_number": "4111111111111111"}
    execute_tool(northstar, store, "request_quote", args, "conv1")
    assert "card_number" not in store.records[0]["data"]


def test_unknown_or_other_clients_action_is_refused(birchcare, store):
    result = execute_tool(birchcare, store, "request_quote", VALID_QUOTE, "conv1")
    assert not result["ok"]
    assert store.records == []
