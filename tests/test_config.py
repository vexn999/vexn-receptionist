def test_loads_both_clients(clients):
    assert set(clients) == {"northstar", "birchcare"}


def test_optional_fields_are_split_out(northstar):
    quote = northstar.get_action("request_quote")
    assert quote.required == ("full_name", "business_name", "business_email", "telephone")
    assert "current_supplier" in quote.optional
    assert not any(f.endswith("_optional") for f in quote.fields)


def test_only_birchcare_has_safeguarding(northstar, birchcare):
    assert birchcare.safeguarding_response and "999" in birchcare.safeguarding_response
    assert northstar.safeguarding_response is None


def test_every_client_can_hand_off_to_a_human(clients):
    for client in clients.values():
        assert client.get_action("handoff_to_human") is not None
