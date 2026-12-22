from decimal import Decimal, ROUND_HALF_UP
from dataclasses import dataclass
from datetime import date
from .models import StockBaseline, StockEntry, Site

SITE_ORDER = (Site.LRI, Site.GH, Site.LGH)
SITE_LABELS = {Site.LRI: "LRI", Site.GH: "GGH", Site.LGH: "LGH"}

def baseline_totals(baselines, sites):
    if any(site not in baselines for site in sites):
        return {"b_neg": None, "o_neg": None}
    return {field: sum(getattr(baselines[site], field) for site in sites) for field in ("b_neg", "o_neg")}

def percentage(stock, baseline):
    if stock is None or baseline is None:
        return "—", "neutral"
    if baseline == 0:
        return ("0.00%", "neutral") if stock == 0 else ("N/A", "neutral")
    delta = (Decimal(stock - baseline) * 100 / Decimal(baseline)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return (f"{delta:+.2f}%", "above" if delta > 0 else "below") if delta else ("0.00%", "neutral")

def snapshot_cards(date, shift):
    entries = {e.site: e for e in StockEntry.objects.filter(date=date, shift=shift)}
    baselines = {b.site: b for b in StockBaseline.objects.all()}
    def make_card(title, sites):
        matches = [entries[s] for s in sites if s in entries]
        complete = len(matches) == len(sites)
        optimum = baseline_totals(baselines, sites)
        rows = []
        for field in ("b_neg", "o_neg"):
            available = sum(getattr(e, field) for e in matches) if matches else None
            pct, status = percentage(available if complete else None, optimum[field])
            rows.append({"optimum": optimum[field], "available": available, "pct": pct, "status": status})
        return {
            "title": title, "sites": sites, "complete": complete, "reported": len(matches),
            "expected": len(sites), "b_neg": rows[0], "o_neg": rows[1],
            "saved": sum(e.units_saved for e in matches) if matches else None,
            "wasted": sum(e.units_wasted for e in matches) if matches else None,
            "missing": [SITE_LABELS[s] for s in sites if s not in entries],
        }
    return [make_card("Summary of Stock Levels", SITE_ORDER), *[
        make_card(SITE_LABELS[s], (s,)) for s in SITE_ORDER
    ]]

@dataclass(frozen=True)
class TrendPoint:
    day: date
    shift: str
    units: int
    reported_sites: int
    expected_sites: int

    @property
    def complete(self):
        return self.reported_sites == self.expected_sites


def trend_points(site, start, end, group):
    """Return each recorded AM/PM snapshot with its reported subtotal and coverage."""
    sites = SITE_ORDER if site == "all" else (site,)
    grouped = {}
    for entry in StockEntry.objects.filter(date__range=(start, end), site__in=sites).order_by("date", "shift"):
        grouped.setdefault((entry.date, entry.shift), {})[entry.site] = getattr(entry, group)
    points = [
        TrendPoint(day, shift, sum(values.values()), len(values), len(sites))
        for (day, shift), values in sorted(grouped.items())
    ]
    baselines = {b.site: b for b in StockBaseline.objects.all()}
    return points, baseline_totals(baselines, sites)[group]
