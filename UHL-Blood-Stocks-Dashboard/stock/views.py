from datetime import timedelta, datetime, time
from functools import wraps
from io import BytesIO
from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.views import redirect_to_login
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from .forms import StockEntryForm, SnapshotFilter, TrendFilter
from .models import StockEntry, Shift
from .services import snapshot_cards, trend_points

def authenticated(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated and request.headers.get("HX-Request") == "true":
            response = HttpResponse(status=200)
            response["HX-Redirect"] = redirect_to_login(reverse("stock:dashboard")).url
            return response
        return login_required(view)(request, *args, **kwargs)
    return wrapper

def latest_snapshot():
    latest = StockEntry.objects.first()
    if latest:
        return {"date": latest.date, "shift": latest.shift}
    now = timezone.localtime()
    return {"date": now.date(), "shift": Shift.AM if now.hour < 12 else Shift.PM}

@never_cache
@authenticated
@require_GET
def dashboard(request):
    initial = latest_snapshot()
    filters = SnapshotFilter(request.GET or None, initial=initial)
    selection = filters.cleaned_data if filters.is_bound and filters.is_valid() else (initial if not filters.is_bound else None)
    context = {"filters": filters, "selection": selection, "cards": snapshot_cards(**selection) if selection else []}
    template = "stock/_summary.html" if request.headers.get("HX-Request") == "true" else "stock/dashboard.html"
    return render(request, template, context)


@never_cache
@authenticated
@permission_required(
    ("stock.add_stockentry", "stock.change_stockentry"),
    raise_exception=True
)
@require_http_methods(["GET", "POST"])
def entry(request):
    loaded = None
    if request.method == "POST":
        form = StockEntryForm(request.POST)
        action = request.POST.get("action")
        if action not in {"insert", "update"}:
            form.add_error(None, "Choose Insert or Update.")
        elif form.is_valid():
            data = form.cleaned_data
            key = {name: data[name] for name in ("date", "shift", "site")}
            values = {name: value for name, value in data.items() if name not in key}
            values["modified_by"] = request.user
            try:
                with transaction.atomic():
                    if action == "insert":
                        StockEntry.objects.create(**key, **values)
                    else:
                        record = StockEntry.objects.select_for_update().filter(**key).first()
                        if not record:
                            form.add_error(None, "No matching entry exists for this date, shift and site. Use Insert to create it.")
                        else:
                            for name, value in values.items():
                                setattr(record, name, value)
                            record.save()
            except IntegrityError:
                form.add_error(None, "A record already exists for this date, shift and site. Load the record and use Update.")
            if not form.errors:
                messages.success(request, f"Stock record {'inserted' if action == 'insert' else 'updated'} successfully.")
                return redirect(f"{reverse('stock:entry')}?{urlencode(key)}")
    else:
        initial = latest_snapshot()
        form = StockEntryForm(initial=initial)
        lookup = SnapshotFilter(request.GET)
        if request.GET.get("site") and lookup.is_valid():
            key = {**lookup.cleaned_data, "site": request.GET["site"]}
            loaded = StockEntry.objects.filter(**key).first()
            form = StockEntryForm(instance=loaded) if loaded else StockEntryForm(initial=key)
            if not loaded:
                messages.info(request, "No matching record found. Enter figures and choose Insert.")
    return render(request, "stock/entry.html", {"form": form, "recent": StockEntry.objects.all()[:12], "loaded": loaded})

def trend_filter(request):
    end = latest_snapshot()["date"]
    return TrendFilter(request.GET or None, initial={"site": "all", "start": end - timedelta(days=29), "end": end})

@never_cache
@authenticated
@require_GET
def trends(request):
    form = trend_filter(request)
    data = form.cleaned_data if form.is_bound and form.is_valid() else (form.initial if not form.is_bound else None)
    return render(request, "stock/trends.html", {"form": form, "query": urlencode(data) if data else None})

@never_cache
@authenticated
@require_GET
def chart(request, group):
    if group not in {"o_neg", "b_neg"}:
        return HttpResponseBadRequest("Unknown blood group.")
    form = trend_filter(request)
    if form.is_bound and not form.is_valid():
        return HttpResponseBadRequest("Invalid trend filter.")
    data = form.cleaned_data if form.is_bound else form.initial
    points, baseline = trend_points(group=group, **data)
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter, date2num
    from matplotlib.ticker import MaxNLocator
    from matplotlib.lines import Line2D
    import math
    fig = Figure(figsize=(11, 3.65), dpi=140, layout="constrained", facecolor="white")
    ax = fig.subplots()
    label = "O Neg" if group == "o_neg" else "B Neg"
    x = [datetime.combine(point.day, time(8 if point.shift == "AM" else 16)) for point in points]
    if points:
        all_sites = data["site"] == "all"
        # Show reported stock for every recorded snapshot. Dotted lines
        # identify comparisons involving at least one partial report.
        complete_values = [point.units if point.complete else math.nan for point in points]
        if any(point.complete for point in points):
            complete_label = f"{label} stock (all sites reported)" if all_sites else f"{label} stock"
            ax.plot(x, complete_values, color="#2475a3", marker="o", markersize=5,
                    linewidth=2.3, zorder=4, clip_on=False, label=complete_label)

        # Dotted connectors indicate at least one partial snapshot. Solid
        # lines are reserved for successive complete stock totals.
        if all_sites:
            for i in range(1, len(points)):
                if not (points[i-1].complete and points[i].complete):
                    ax.plot(x[i-1:i+1], [points[i-1].units, points[i].units],
                            color="#809fb4", linewidth=1.6, linestyle=":", zorder=2)
            coverages = sorted({p.reported_sites for p in points if not p.complete}, reverse=True)
            for count in coverages:
                indexes = [i for i, point in enumerate(points)
                           if not point.complete and point.reported_sites == count]
                expected = points[indexes[0]].expected_sites
                ax.plot([x[i] for i in indexes], [points[i].units for i in indexes],
                        linestyle="none", marker="o", markersize=5,
                        color="#2475a3", zorder=5,
                        clip_on=False, label=f"Partial stock ({count}/{expected} sites)")

        # Include every recorded timestamp in the x-axis limits and keep
        # labels spaced in real chronological time, even for partial data.
        positions = date2num(x)
        span = positions[-1] - positions[0]
        padding = max(2 / 24, span * .05) if len(x) > 1 else 10 / 24
        # Keep real time spacing, showing at most eight well-spaced labels.
        # The first and last snapshots are always labelled; only labels
        # are skipped when dates are clustered, never the plotted values.
        selected = [0]
        if len(x) > 1:
            min_gap = span / 7
            for i in range(1, len(x) - 1):
                if (positions[i] - positions[selected[-1]] >= min_gap
                        and positions[-1] - positions[i] >= min_gap):
                    selected.append(i)
            selected.append(len(x) - 1)
        ax.set_xticks(
            [positions[i] for i in selected],
            [f"{points[i].day:%d/%m/%Y}\n{points[i].shift}" for i in selected],
        )
        ax.set_xlim(positions[0] - padding, positions[-1] + padding)
        ax.tick_params(axis="x", labelsize=9, pad=7)
    else:
        ax.set_xlim(datetime.combine(data["start"], time.min), datetime.combine(data["end"], time.max))
        locator = AutoDateLocator(minticks=3, maxticks=8)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(ConciseDateFormatter(locator))
    baseline_line = None
    if baseline is not None:
        baseline_label = "All-sites optimum" if data["site"] == "all" else "Optimum stock"
        baseline_line = ax.axhline(baseline, color="#d27b2c", linestyle="--", linewidth=2, zorder=3,
                                   label=f"{baseline_label} ({baseline})")
    if not points:
        ax.text(.5, .52, "No stock entries in this period", transform=ax.transAxes,
                ha="center", va="center", color="#64748b", fontsize=11, bbox={"facecolor": "white", "edgecolor": "none"})
    ax.set_ylabel("Units", color="#475569")
    ceiling = max([baseline or 0, 1, *[point.units for point in points]])
    ax.set_ylim(0, max(2, ceiling * 1.15))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=3))
    ax.grid(axis="y", color="#e3e8ec", linewidth=.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#d1d8dd")
    ax.tick_params(axis="both", colors="#52606d", length=0)
    # Combine complete and partial observations under one legend label.
    # Every stock point uses the same circle; dotted/solid connectors remain.
    legend_handles = []
    if points:
        stock_label = f"Reported {label} stock" if data["site"] == "all" else f"{label} stock"
        legend_handles.append(Line2D([0], [0], color="#2475a3", marker="o",
                                     linewidth=2.3, markersize=5, label=stock_label))
    if baseline_line is not None:
        legend_handles.append(baseline_line)
    if legend_handles:
        ax.legend(handles=legend_handles, loc="lower left", bbox_to_anchor=(0, 1.01),
                  frameon=False, ncols=2, fontsize=9)
    buffer = BytesIO()
    FigureCanvasAgg(fig).print_png(buffer)
    return HttpResponse(buffer.getvalue(), content_type="image/png")
