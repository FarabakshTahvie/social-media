from itertools import product

from apps.leads.models import Campaign, CoverageCell

NEVER_SEARCHED_DAYS = 365.0


def ensure_cells(campaign: Campaign) -> list[CoverageCell]:
    dims = campaign.dims or {}
    geos = dims.get("geo") or [""]
    kinds = dims.get("kind") or [""]
    sources = dims.get("source") or [""]
    rows = [
        CoverageCell(campaign=campaign, geo=g[:100], kind=k[:100], source=s[:100])
        for g, k, s in product(geos, kinds, sources)
    ]
    CoverageCell.objects.bulk_create(rows, ignore_conflicts=True)
    return list(CoverageCell.objects.filter(campaign=campaign).order_by("id"))


def pick(campaign: Campaign, n: int, now) -> list[CoverageCell]:
    cells = list(CoverageCell.objects.filter(campaign=campaign).order_by("id"))
    if n <= 0 or not cells:
        return []

    def score_cell(c: CoverageCell):
        days = (
            (now - c.last_searched_at).total_seconds() / 86400.0
            if c.last_searched_at
            else NEVER_SEARCHED_DAYS
        )
        return (-days * (1.0 + c.yield_ema), c.id)

    return sorted(cells, key=score_cell)[:n]


def record(
    cells: list[CoverageCell], searches_by_cell: dict[int, int], leads_by_cell: dict[int, int], now
) -> None:
    for c in cells:
        s = searches_by_cell.get(c.id, 0)
        nl = leads_by_cell.get(c.id, 0)
        if not s and not nl:
            continue
        c.last_searched_at = now
        c.searches += s
        c.new_leads += nl
        c.yield_ema = 0.5 * c.yield_ema + 0.5 * nl
        c.save(update_fields=["last_searched_at", "searches", "new_leads", "yield_ema"])
