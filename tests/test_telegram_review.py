from lead_triage.telegram_review import can_review, format_proposal_card, parse_proposal_id


def test_review_requires_allowlisted_user_in_own_private_chat():
    managers = frozenset({42})
    assert can_review(managers, 42, 42, "private")
    assert not can_review(managers, 42, -42, "group")
    assert not can_review(managers, 42, 73, "private")
    assert not can_review(managers, 73, 73, "private")
    assert not can_review(frozenset(), 42, 42, "private")


def test_exact_proposal_id():
    assert parse_proposal_id("a-1_b") == "a-1_b"
    for bad in (None, "", "a/b", "a?b", "a b", "a\n", "а", "a" * 129):
        assert parse_proposal_id(bad) is None


def test_card_size_and_raw_lead_omission():
    proposal = {
        "id": "test",
        "action": "create",
        "status": "pending",
        "reason": "😀" * 500,
        "draft": "😀" * 3000,
        "lead": {"contact": "must-not-appear"},
    }
    card = format_proposal_card(proposal)
    assert "must-not-appear" not in card
    assert "test" in card and "pending" in card
    assert len(card.encode("utf-16-le")) // 2 <= 4096
