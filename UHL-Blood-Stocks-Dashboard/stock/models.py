from django.conf import settings
from django.db import models
from django.core.validators import MaxValueValidator

class Site(models.TextChoices):
    GH = "GH", "GH (GGH)"
    LGH = "LGH", "LGH"
    LRI = "LRI", "LRI"

class Shift(models.TextChoices):
    AM = "AM", "AM"
    PM = "PM", "PM"

NUMERIC_LIMIT = 1_000_000
def units_field(label):
    return models.PositiveIntegerField(label, validators=[MaxValueValidator(NUMERIC_LIMIT)])

class StockEntry(models.Model):
    date = models.DateField()
    shift = models.CharField("AM/PM", choices=Shift.choices, max_length=2)
    site = models.CharField(choices=Site.choices, max_length=3)
    o_pos = units_field("O Pos")
    o_neg = units_field("O Neg")
    a_pos = units_field("A Pos")
    a_neg = units_field("A Neg")
    b_pos = units_field("B Pos")
    b_neg = units_field("B Neg")
    units_wasted = units_field("Number of units wasted")
    units_saved = units_field("Number of units saved")
    modified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["date", "shift", "site"], name="unique_site_stock_snapshot"),
            models.CheckConstraint(condition=models.Q(shift__in=Shift.values), name="stock_valid_shift"),
            models.CheckConstraint(condition=models.Q(site__in=Site.values), name="stock_valid_site"),
        ]
        ordering = ["-date", "-shift", "site"]

    def __str__(self):
        return f"{self.date:%d/%m/%Y} · {self.shift} · {self.site}"

class StockBaseline(models.Model):
    site = models.CharField(choices=Site.choices, max_length=3, unique=True)
    o_neg = units_field("Optimum O Neg stock")
    b_neg = units_field("Optimum B Neg stock")

    class Meta:
        ordering = ["site"]
        constraints = [models.CheckConstraint(condition=models.Q(site__in=Site.values), name="baseline_valid_site")]

    def __str__(self):
        return self.get_site_display()
