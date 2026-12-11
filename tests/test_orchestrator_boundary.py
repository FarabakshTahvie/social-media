from apps.workflows import builders, orchestrate, prompts

CODE = {"read_slide", "fs_list", "fs_read", "fs_write", "fs_edit", "render_slide", "delegate_edit"}
IMAGE_SEARCH = {
    "find_image",
    "image_search",
    "search_images",
    "asset_download",
    "web_search",
    "read_page",
}


def test_orchestrator_has_eyes_and_hands_but_no_code_and_no_image_search():
    names = {t.name for t in orchestrate.tools()}
    assert {
        "list_slides",
        "slide_card",
        "view_slide",
        "look_slide",
        "contact_sheet",
        "list_assets",
        "set_plan",
        "request_approval",
        "build_slides",
        "instruct_builder",
        "ask_builder",
        "ask_image_agent",
        "blind_qa",
    } <= names
    assert not names & (CODE | IMAGE_SEARCH | {"ask_user"})


def test_builders_cannot_search_for_images():
    assert not {t.name for t in builders.base_tools()} & IMAGE_SEARCH


def test_prompts_make_the_orchestrator_hand_images_over_explicitly():
    p = prompts.ORCHESTRATOR
    for needle in (
        "WHAT BUILDERS KNOW ABOUT IMAGES",
        "NO image search",
        "NEEDS IMAGE",
        "never read or write code",
        "Approval is a click",
    ):
        assert needle in p
    assert "read_slide" not in p
    assert "NEEDS IMAGE" in prompts.BUILDER_THREAD and "NO image search" in prompts.BUILDER_THREAD
