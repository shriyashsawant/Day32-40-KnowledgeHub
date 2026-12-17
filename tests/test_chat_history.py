from knowledge_hub.data import chat_history


def test_chat_history_keeps_full_transcript_and_stores_rolling_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_history, "CHAT_DB", tmp_path / "chat.sqlite")
    chat_history.save_session("thread-1", "user-1")
    for number in range(22):
        chat_history.save_message("thread-1", "user", f"message {number}")

    context = chat_history.chat_context("thread-1")
    assert len(context["messages"]) == 20
    assert len(context["unsummarized"]) == 22
    chat_history.save_summary("thread-1", "User discussed messages 0–19.", 20)

    context = chat_history.chat_context("thread-1")
    assert context["summary"] == "User discussed messages 0–19."
    assert len(context["unsummarized"]) == 2
    assert len(chat_history.load_messages("thread-1")) == 22
