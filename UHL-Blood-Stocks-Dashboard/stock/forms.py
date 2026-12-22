from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Site, Shift, NUMERIC_LIMIT

UNIT_FIELDS = ("o_pos", "o_neg", "a_pos", "a_neg", "b_pos", "b_neg", "units_wasted", "units_saved")

class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "username", "autofocus": True, "placeholder": "Enter your username"}))
    password = forms.CharField(strip=False, widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "current-password", "placeholder": "Enter your password"}))

class StockEntryForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    shift = forms.ChoiceField(label="AM/PM", choices=[("", "Select AM or PM"), *Shift.choices])
    site = forms.ChoiceField(choices=[("", "Select site"), *[(x, x) for x in Site.values]])
    o_pos = forms.IntegerField(label="O Pos", min_value=0, max_value=NUMERIC_LIMIT)
    o_neg = forms.IntegerField(label="O Neg", min_value=0, max_value=NUMERIC_LIMIT)
    a_pos = forms.IntegerField(label="A Pos", min_value=0, max_value=NUMERIC_LIMIT)
    a_neg = forms.IntegerField(label="A Neg", min_value=0, max_value=NUMERIC_LIMIT)
    b_pos = forms.IntegerField(label="B Pos", min_value=0, max_value=NUMERIC_LIMIT)
    b_neg = forms.IntegerField(label="B Neg", min_value=0, max_value=NUMERIC_LIMIT)
    units_wasted = forms.IntegerField(label="Number of units wasted", min_value=0, max_value=NUMERIC_LIMIT)
    units_saved = forms.IntegerField(label="Number of units saved", min_value=0, max_value=NUMERIC_LIMIT)

    def __init__(self, *args, instance=None, **kwargs):
        if instance is not None:
            kwargs["initial"] = {name: getattr(instance, name) for name in ("date", "shift", "site", *UNIT_FIELDS)}
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            if isinstance(field.widget, forms.NumberInput):
                field.widget.attrs.update({"min": 0, "step": 1, "placeholder": "0", "inputmode": "numeric"})

class SnapshotFilter(forms.Form):
    date = forms.DateField(widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}))
    shift = forms.ChoiceField(label="AM/PM", choices=Shift.choices, widget=forms.Select(attrs={"class": "form-select"}))

class TrendFilter(forms.Form):
    site = forms.ChoiceField(choices=[("all", "All sites"), ("LRI", "LRI"), ("GH", "GGH (GH)"), ("LGH", "LGH")], widget=forms.Select(attrs={"class": "form-select"}))
    start = forms.DateField(label="From", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}))
    end = forms.DateField(label="To", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}))

    def clean(self):
        data = super().clean()
        start, end = data.get("start"), data.get("end")
        if start and end and (start > end or (end - start).days > 366):
            raise forms.ValidationError("Choose a valid date range of no more than 367 calendar days.")
        return data
