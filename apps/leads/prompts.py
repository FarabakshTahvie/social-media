from apps.leads.contacts import Found

PAGE_CHARS = 20000
MAX_ANCHORS = 40
MAX_FOLLOW = 6

PLANNER = """You write web search queries for a B2B lead-finding job.
You get the company BRIEF (what it sells and to whom), the PROFILE TYPES it wants to find, the CELLS to cover now
(index: geography | project kind | source kind) and the stats of recent queries.
Write at most N queries. Rules:
- Persian by default; English only when the cell's source kind asks for it. At most 12 words per query.
- Concrete: use the geography and the role/project words that real pages use (for example 'پیمانکار تاسیسات مکانیکی شیراز').
- Cover each cell at least once when possible; set `cell` to its index. Vary the wording between queries.
- Never repeat a query listed under ALREADY USED. Prefer the wording style of queries with new_leads > 0; drop styles with results > 0 and new_leads = 0 several times.
- kind='news' only for announcement/news-style cells; otherwise 'web'.
Reply with the JSON only."""

EXTRACTOR = """You read ONE web page for a B2B lead-finding job. You know nothing else; never invent.
Every name, number, address and fact must be on the page.
Return JSON:
- page_status: blocked (captcha/denied/challenge text), login_wall, not_found (404 text), irrelevant (a real page with nothing for this brief), ok otherwise.
- leads: people or companies that match one of the PROFILE TYPES and could buy from the company in the BRIEF. type = one of the listed slugs. relevance 0-100 = how well the lead fits the BRIEF.
  contacts: copy ONLY values listed in CONTACTS FOUND ON PAGE or visible on the page (kinds: phone, email, website, instagram, telegram, linkedin).
  attributes: only the keys listed for that type; values are short strings (a list when several).
  evidence: a short quote (max 200 chars) copied from the page that shows why this lead exists.
- projects: real construction/development projects only (not generic news). stage: planning|design|structure|finishing|done|unknown. announced = a date on the page as YYYY-MM-DD or ''. roles: which of YOUR leads from this page plays which role, by exact lead name.
- follow: indexes of ANCHORS that likely hold more leads or project details (max 6; empty when none).
Return empty lists when nothing is there. If a FOCUS line is present, report only that company/person and ignore all others."""

JUDGE = """Two records may describe the same company or person. Decide only from the facts given.
same=true only when name, city and field/role agree and nothing contradicts. Different branches, different people with similar names, or any doubt = false."""


def _types_block(profile_types) -> str:
    lines = []
    for pt in profile_types:
        fields = ", ".join(f"{f['key']}:{f.get('kind', 'str')}" for f in (pt.fields or []))
        lines.append(f"- {pt.slug} ({pt.name}): {pt.description} | fields: [{fields}]")
    return "\n".join(lines) or "- (none)"


def planner_messages(
    brief: str, profile_types, cells, recent_queries, max_queries: int
) -> list[dict]:
    cell_lines = [
        f"{i}: {c.geo or '-'} | {c.kind or '-'} | {c.source or '-'}" for i, c in enumerate(cells)
    ]
    used_lines = [
        f"{q.query} | results={q.results} | new_pages={q.new_pages} | new_leads={q.new_leads}"
        for q in recent_queries[:40]
    ]
    user = "\n".join(
        [
            f"N={max_queries}",
            f"BRIEF:\n{brief}",
            f"PROFILE TYPES:\n{_types_block(profile_types)}",
            "CELLS:\n" + ("\n".join(cell_lines) or "(none)"),
            "ALREADY USED (last 40):\n" + ("\n".join(used_lines) or "(none)"),
        ]
    )
    return [{"role": "system", "content": PLANNER}, {"role": "user", "content": user}]


def extractor_messages(
    brief: str,
    profile_types,
    page_url: str,
    found: Found,
    anchors: list[tuple[int, str, str]],
    page_text: str,
    *,
    focus: tuple[str, str] | None = None,
) -> list[dict]:
    contacts_lines = []
    if found.phones:
        contacts_lines.append("phones: " + ", ".join(sorted(found.phones)))
    if found.emails:
        contacts_lines.append("emails: " + ", ".join(sorted(found.emails)))
    if found.websites:
        contacts_lines.append("websites: " + ", ".join(sorted(found.websites)))
    for k, vals in found.socials.items():
        if vals:
            contacts_lines.append(f"{k}: " + ", ".join(sorted(vals)))

    anchor_lines = [f"{idx} | {label[:60]} | {path}" for idx, label, path in anchors[:MAX_ANCHORS]]
    parts = [
        f"BRIEF:\n{brief}",
        f"PROFILE TYPES:\n{_types_block(profile_types)}",
        f"PAGE URL: {page_url}",
        "CONTACTS FOUND ON PAGE:\n" + ("\n".join(contacts_lines) or "(none)"),
    ]
    if focus:
        fname, fcity = focus
        parts.append(f"FOCUS: {fname} ({fcity})" if fcity else f"FOCUS: {fname}")
    parts.append("ANCHORS:\n" + ("\n".join(anchor_lines) or "(none)"))
    parts.append(f"PAGE TEXT:\n{(page_text or '')[:PAGE_CHARS]}")
    return [
        {"role": "system", "content": EXTRACTOR},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


def judge_messages(a: dict, b: dict) -> list[dict]:
    user = f"RECORD A:\n{a}\n\nRECORD B:\n{b}"
    return [{"role": "system", "content": JUDGE}, {"role": "user", "content": user}]
