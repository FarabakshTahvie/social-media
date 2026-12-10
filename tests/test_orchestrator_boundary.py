from apps.workflows import prompts
from apps.workflows.graphs import slides
from apps.workflows.orchestrator_chat import CHAT_TOOLS

CODE = {"read_slide", "fs_list", "fs_read", "fs_write", "fs_edit"}
EYES_AND_HANDS = {
    "list_slides",
    "slide_card",
    "view_slide",
    "look_slide",
    "contact_sheet",
    "find_image",
    "delegate_edit",
}


def test_chat_tools_have_eyes_and_hands_but_no_code_access():
    names = {t.name for t in CHAT_TOOLS}
    assert EYES_AND_HANDS <= names
    assert not names & CODE


def test_review_node_has_the_same_boundary():
    assert {"slide_card", "view_slide", "delegate_edit"} <= slides.REVIEW_TOOLS
    assert not slides.REVIEW_TOOLS & CODE


def test_prompts_state_the_boundary():
    for text in (prompts.ORCHESTRATOR_CHAT, prompts.REVIEW):
        assert "never open slide code" in text
        assert "precise instruction" in text
        assert "read_slide" not in text
    assert "MUST look" in prompts.ORCHESTRATOR_CHAT
    assert "yourself" in prompts.EDITOR
