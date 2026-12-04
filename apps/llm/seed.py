"""Default providers, models and profiles. Keys are NEVER seeded."""

PROVIDERS = [
    dict(slug="gemini", name="Google AI Studio", kind="gemini", base_url=""),
    dict(
        slug="deepseek",
        name="DeepSeek",
        kind="openai_compat",
        base_url="https://api.deepseek.com",
        echo_reasoning_content=True,
    ),
    dict(
        slug="claude", name="Claude (OpenAI-compatible endpoint)", kind="openai_compat", base_url=""
    ),  # you set this in the panel
]

NO_SAMPLING = ["temperature", "top_p", "top_k"]  # rejected by Gemini 3.5+ models

# Reasoning effort is FREE TEXT on each profile step; these only say how a value becomes API
# params (verified against the vendors' docs on 2026-11-30) and what the UI suggests.
GEMINI_EFFORT = dict(  # thinking_level: minimal | low | medium | high (support varies per model)
    effort_template={"thinking_level": "{effort}"},
    effort_choices=["minimal", "low", "medium", "high"],
)
DEEPSEEK_EFFORT = dict(  # reasoning_effort: low | high | max; "none" switches thinking off
    effort_template={
        "reasoning_effort": "{effort}",
        "extra_body": {"thinking": {"type": "enabled"}},
    },
    effort_overrides={"none": {"extra_body": {"thinking": {"type": "disabled"}}}},
    effort_choices=["none", "low", "high", "max"],  # minimal->low, medium/xhigh->high server-side
)
CLAUDE_EFFORT = dict(  # output_config.effort: low|medium|high|xhigh|max. Through an OpenAI-style
    # endpoint it is usually reasoning_effort, but THAT DEPENDS ON YOUR GATEWAY: edit this template.
    effort_template={"reasoning_effort": "{effort}"},
    effort_choices=["low", "medium", "high", "xhigh", "max"],
)

MODELS = [
    dict(
        slug="gemini-3-5-flash-lite",
        provider="gemini",
        display_name="Gemini 3.5 Flash-Lite",
        model_id="gemini-3.5-flash-lite",
        supports_vision=True,
        blocked_params=NO_SAMPLING,
        **GEMINI_EFFORT,
    ),
    dict(
        slug="gemini-3-1-flash-lite",
        provider="gemini",
        display_name="Gemini 3.1 Flash-Lite",
        model_id="gemini-3.1-flash-lite",
        supports_vision=True,
        **GEMINI_EFFORT,
    ),
    dict(
        slug="gemini-3-6-flash",
        provider="gemini",
        display_name="Gemini 3.6 Flash",
        model_id="gemini-3.6-flash",
        supports_vision=True,
        blocked_params=NO_SAMPLING,
        **GEMINI_EFFORT,
    ),
    dict(
        slug="deepseek-flash",
        provider="deepseek",
        display_name="DeepSeek V4.1 Flash",
        model_id="deepseek-flash",
        **DEEPSEEK_EFFORT,
    ),  # older docs: deepseek-v4-flash — verify with your key
    dict(
        slug="claude-sonnet-5-5",
        provider="claude",
        display_name="Claude Sonnet 5.5",
        model_id="claude-sonnet-5-5",
        supports_vision=True,
        **CLAUDE_EFFORT,
    ),
    dict(
        slug="claude-haiku-5-5",
        provider="claude",
        display_name="Claude Haiku 5.5",
        model_id="claude-haiku-5-5",
        supports_vision=True,
        **CLAUDE_EFFORT,
    ),
]

# profile slug -> (name, key_strategy, [model slug | (model slug, effort)] in fallback order)
# Efforts are left empty on purpose (= the model's own default) so nothing breaks on an endpoint that
# rejects the parameter. Suggested once verified: cleaner/transcript low, builder medium, orchestrator high.
PROFILES = {
    "chat": ("Playground chat", "smart", ["gemini-3-5-flash-lite", "deepseek-flash"]),
    "transcript": ("Transcript", "smart", ["gemini-3-5-flash-lite"]),
    "web_cleaner": (
        "Web content filter",
        "smart",
        ["gemini-3-5-flash-lite", "gemini-3-1-flash-lite", "deepseek-flash"],
    ),
    "search_agent": ("Search agent", "smart", ["claude-haiku-5-5", "deepseek-flash"]),
    "orchestrator": ("Orchestrator", "ordered", ["claude-sonnet-5-5", "gemini-3-6-flash"]),
    "builder": ("Slide builder", "ordered", ["claude-haiku-5-5", "deepseek-flash"]),
    "skill_author": (
        "Skill author (template from good slides)",
        "ordered",
        ["claude-sonnet-5-5", "gemini-3-6-flash"],
    ),
    "image_query": (
        "Image query expansion",
        "smart",
        ["gemini-3-5-flash-lite", "deepseek-flash"],
    ),
    "vision": ("Vision (look tool)", "smart", ["gemini-3-5-flash-lite", "gemini-3-1-flash-lite"]),
}
