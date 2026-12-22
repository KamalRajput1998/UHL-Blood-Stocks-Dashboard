from datetime import date
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from .models import StockBaseline, StockEntry
from .services import percentage, snapshot_cards, trend_points, TrendPoint

class StockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="tester", password="test-pass-2026")
        call_command("seed_demo", verbosity=0)
        cls.day = date(2026, 12, 21)

    def setUp(self):
        self.client.force_login(self.user)
        self.payload = {
            "date": "2026-12-22", "shift": "AM", "site": "GH",
            "o_pos": 10, "o_neg": 15, "a_pos": 7, "a_neg": 4,
            "b_pos": 8, "b_neg": 1, "units_wasted": 2, "units_saved": 3,
        }

    def test_login_required_and_htmx_redirect(self):
        c = Client()
        for name in ["dashboard", "entry", "trends"]:
            self.assertEqual(c.get(reverse(f"stock:{name}")).status_code, 302)
        self.assertEqual(c.get(reverse("stock:chart", args=["o_neg"])).status_code, 302)
        self.assertIn("HX-Redirect", c.get(reverse("stock:dashboard"), HTTP_HX_REQUEST="true"))
        self.assertContains(c.get(reverse("login")), "Sign in")
        self.assertTrue(c.login(username="tester", password="test-pass-2026"))
        self.assertEqual(c.get(reverse("stock:dashboard")).status_code, 200)

    def test_insert_update_duplicate_and_load(self):
        url = reverse("stock:entry")
        self.assertEqual(self.client.post(url, {**self.payload, "action": "insert"}).status_code, 302)
        row = StockEntry.objects.get(date=self.payload["date"], shift="AM", site="GH")
        self.assertEqual(row.o_neg, 15)
        self.assertEqual(row.modified_by, self.user)
        response = self.client.post(url, {**self.payload, "action": "insert", "o_neg": 99})
        self.assertContains(response, "already exists")
        row.refresh_from_db()
        self.assertEqual(row.o_neg, 15)
        self.assertEqual(self.client.post(url, {**self.payload, "action": "update", "o_neg": 20}).status_code, 302)
        row.refresh_from_db()
        self.assertEqual(row.o_neg, 20)
        response = self.client.get(url, {"date": self.payload["date"], "shift": "AM", "site": "GH"})
        self.assertTrue(response.context["loaded"])
        self.assertEqual(response.context["form"]["o_neg"].value(), 20)
        self.assertEqual(StockEntry.objects.filter(date=self.payload["date"], shift="AM", site="GH").count(), 1)

    def test_missing_update_and_invalid_form(self):
        url = reverse("stock:entry")
        self.assertContains(self.client.post(url, {**self.payload, "action": "update"}), "No matching entry")
        for change in ({"o_neg": -1}, {"b_neg": "1.5"}, {"site": "other"}, {"shift": "XX"}, {"date": "not-a-date"}):
            response = self.client.post(url, {**self.payload, **change, "action": "insert"})
            self.assertTrue(response.context["form"].errors)
        self.assertEqual(StockEntry.objects.count(), 3)

    def test_summary_expected_sample_and_htmx_fragment(self):
        cards = snapshot_cards(self.day, "PM")
        self.assertEqual([x["title"] for x in cards], ["Summary of stock levels", "LRI", "GGH", "LGH"])
        self.assertEqual(cards[0]["o_neg"]["optimum"], 45)
        self.assertEqual(cards[0]["o_neg"]["available"], 62)
        self.assertEqual(cards[0]["o_neg"]["pct"], "+37.78%")
        self.assertEqual(cards[1]["o_neg"]["pct"], "+106.67%")
        self.assertEqual(cards[2]["o_neg"]["pct"], "0.00%")
        self.assertEqual(cards[3]["o_neg"]["pct"], "+7.14%")
        self.assertEqual(cards[0]["b_neg"]["pct"], "0.00%")
        response = self.client.get(reverse("stock:dashboard"), {"date": self.day, "shift": "PM"}, HTTP_HX_REQUEST="true")
        self.assertContains(response, "+37.78%")
        self.assertNotContains(response, "<!doctype html>")

    def test_missing_data_and_zero_baselines(self):
        StockEntry.objects.filter(site="LRI").delete()
        cards = snapshot_cards(self.day, "PM")
        self.assertFalse(cards[0]["complete"])
        self.assertEqual(cards[0]["o_neg"]["available"], 31)
        self.assertEqual(cards[0]["o_neg"]["pct"], "—")
        self.assertIsNone(cards[1]["o_neg"]["available"])
        self.assertEqual(percentage(1, 0), ("N/A", "neutral"))
        self.assertEqual(percentage(0, 0), ("0.00%", "neutral"))
        StockBaseline.objects.filter(site="LGH").delete()
        self.assertIsNone(snapshot_cards(self.day, "PM")[0]["o_neg"]["optimum"])

    def test_trend_aggregate_and_site(self):
        end = date(2026, 12, 22)
        points, baseline = trend_points("all", self.day, end, "o_neg")
        self.assertEqual(points, [TrendPoint(self.day, "PM", 62, 3, 3)])
        self.assertEqual(baseline, 45)
        points, baseline = trend_points("LRI", self.day, end, "o_neg")
        self.assertEqual(points, [TrendPoint(self.day, "PM", 31, 1, 1)])
        self.assertEqual(baseline, 15)
        StockEntry.objects.filter(site="LRI").delete()
        self.assertEqual(trend_points("all", self.day, end, "o_neg")[0], [TrendPoint(self.day, "PM", 31, 2, 3)])

    def test_chart_endpoints_and_filter_validation(self):
        filters = {"site": "all", "start": "2026-12-01", "end": "2026-12-22"}
        self.assertContains(self.client.get(reverse("stock:trends"), filters), "O Neg units")
        for group in ["o_neg", "b_neg"]:
            response = self.client.get(reverse("stock:chart", args=[group]), filters)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "image/png")
            self.assertTrue(response.content.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get(reverse("stock:chart", args=["o_neg"]), {**filters, "site": "other"}).status_code, 400)
        self.assertEqual(self.client.get(reverse("stock:chart", args=["o_neg"]), {**filters, "start": "2027-01-01"}).status_code, 400)

    def test_csrf_and_logout(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.user)
        self.assertEqual(c.post(reverse("stock:entry"), {**self.payload, "action": "insert"}).status_code, 403)
        self.assertEqual(c.get(reverse("logout")).status_code, 405)

    def assert_chart_label_spacing(self, group, filters):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from unittest.mock import patch
        original = FigureCanvasAgg.print_png
        charts = []
        def inspected_png(canvas, *args, **kwargs):
            result = original(canvas, *args, **kwargs)
            ax = canvas.figure.axes[0]
            renderer = canvas.get_renderer()
            labels = [label for label in ax.get_xticklabels() if label.get_visible() and label.get_text()]
            boxes = [label.get_window_extent(renderer) for label in labels]
            for first, second in zip(boxes, boxes[1:]):
                self.assertLess(first.x1 + 5, second.x0, "Overlapping x-axis labels")
            charts.append((ax.get_xlim(), [label.get_text() for label in labels]))
            return result
        with patch.object(FigureCanvasAgg, "print_png", inspected_png):
            response = self.client.get(reverse("stock:chart", args=[group]), filters)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(charts), 1)
        return charts[0]

    def test_chart_axis_with_single_complete_and_incomplete_snapshot(self):
        # The first shift has data from all sites. The following shift has
        # just one report, so its subtotal is a separate partial marker.
        StockEntry.objects.create(**self.payload)
        filters = {"site": "all", "start": "2026-12-21", "end": "2026-12-22"}
        for group in ("o_neg", "b_neg"):
            (left, right), labels = self.assert_chart_label_spacing(group, filters)
            self.assertLess(right - left, 2, "Axis improperly expanded around incomplete data")
            self.assertEqual(labels, ["21/12/2026\nPM", "22/12/2026\nAM"])

    def test_chart_axis_with_clustered_dates(self):
        from datetime import timedelta
        for offset in (1, 2, 3, 4, 90):
            for shift in ("AM", "PM"):
                StockEntry.objects.create(**{**self.payload, "date": self.day + timedelta(days=offset), "shift": shift})
        filters = {"site": "all", "start": "2026-12-21", "end": "2027-04-01"}
        _, labels = self.assert_chart_label_spacing("o_neg", filters)
        self.assertLessEqual(len(labels), 8)
        self.assertEqual(labels[0], "21/12/2026\nPM")
        self.assertEqual(labels[-1], "21/03/2027\nPM")

    def test_all_sites_chart_contains_every_reported_snapshot(self):
        from datetime import datetime, time
        from math import isfinite
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from unittest.mock import patch

        StockEntry.objects.create(**self.payload)
        # Two reported sites in a later shift, including a genuine zero B Neg count.
        later = date(2026, 12, 23)
        StockEntry.objects.create(**{**self.payload, "date": later, "o_neg": 20, "b_neg": 2})
        StockEntry.objects.create(**{**self.payload, "date": later, "site": "LGH", "o_neg": 12, "b_neg": 0})
        filters = {"site": "all", "start": self.day, "end": later}
        for group, expected_units in (("o_neg", [62, 15, 32]), ("b_neg", [0, 1, 2])):
            points, baseline = trend_points("all", self.day, later, group)
            self.assertEqual([p.units for p in points], expected_units)
            self.assertEqual([p.reported_sites for p in points], [3, 1, 2])
            self.assertEqual([p.complete for p in points], [True, False, False])
            rendered_points = []
            styles = []
            original = FigureCanvasAgg.print_png

            def inspected_png(canvas, *args, **kwargs):
                result = original(canvas, *args, **kwargs)
                ax = canvas.figure.axes[0]
                legend_text = [t.get_text() for t in ax.get_legend().get_texts()]
                label = "O Neg" if group == "o_neg" else "B Neg"
                self.assertEqual(legend_text, [f"Reported {label} stock", f"All-sites optimum ({baseline})"])
                for line in ax.lines:
                    if line.get_marker() not in {None, "None", "none", "", " "}:
                        self.assertEqual(line.get_marker(), "o")
                        self.assertEqual(line.get_markersize(), 5)
                        self.assertEqual(line.get_markerfacecolor(), "#2475a3")
                        for x, y in zip(line.get_xdata(), line.get_ydata()):
                            if isfinite(y):
                                rendered_points.append((x, int(y), line.get_marker()))
                    if line.get_linestyle() == ":":
                        styles.append(line)
                return result

            with patch.object(FigureCanvasAgg, "print_png", inspected_png):
                response = self.client.get(reverse("stock:chart", args=[group]), filters)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(sorted(rendered_points), [
                (datetime.combine(self.day, time(16)), expected_units[0], "o"),
                (datetime.combine(date(2026, 12, 22), time(8)), expected_units[1], "o"),
                (datetime.combine(later, time(8)), expected_units[2], "o"),
            ])
            self.assertEqual(len(styles), 2, "Partial snapshots must use dotted connectors")
        self.assertContains(self.client.get(reverse("stock:trends"), filters), "may be a partial subtotal")

    def test_partial_only_and_empty_range(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from unittest.mock import patch

        StockEntry.objects.create(**self.payload)
        original = FigureCanvasAgg.print_png
        captured = []

        def inspected_png(canvas, *args, **kwargs):
            result = original(canvas, *args, **kwargs)
            ax = canvas.figure.axes[0]
            captured.append(([line.get_label() for line in ax.lines],
                             [t.get_text() for t in ax.texts],
                             [t.get_text() for t in ax.get_legend().get_texts()]))
            return result

        with patch.object(FigureCanvasAgg, "print_png", inspected_png):
            for day in ("2026-12-22", "2026-12-24"):
                self.assertEqual(self.client.get(reverse("stock:chart", args=["o_neg"]),
                                                {"site": "all", "start": day, "end": day}).status_code, 200)
        self.assertTrue(any("Partial stock (1/3 sites)" in x for x in captured[0][0]))
        self.assertNotIn("No stock entries in this period", captured[0][1])
        self.assertIn("No stock entries in this period", captured[1][1])
        self.assertEqual(captured[0][2], ["Reported O Neg stock", "All-sites optimum (45)"])
        self.assertEqual(captured[1][2], ["All-sites optimum (45)"])
