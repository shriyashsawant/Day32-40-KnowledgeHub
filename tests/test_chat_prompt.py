from knowledge_hub.chat.chat_prompt import system_prompt


def test_chat_prompt_requires_supported_facts_and_disallows_fabricated_sources():
    prompt = system_prompt("claims_officer")
    assert "check each claim-specific fact" in prompt
    assert "Remove or qualify any fact" in prompt
    assert "Do not invent citations" in prompt
    assert "Historical claims are examples only" in prompt
