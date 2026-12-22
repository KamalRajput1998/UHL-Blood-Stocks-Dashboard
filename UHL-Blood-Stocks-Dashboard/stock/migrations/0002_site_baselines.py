from django.db import migrations

def set_baselines(apps, schema_editor):
    Baseline = apps.get_model("stock", "StockBaseline")
    for site, o_neg in (("LRI", 15), ("GH", 16), ("LGH", 14)):
        Baseline.objects.get_or_create(site=site, defaults={"o_neg": o_neg, "b_neg": 0})

class Migration(migrations.Migration):
    dependencies = [("stock", "0001_initial")]
    operations = [migrations.RunPython(set_baselines, migrations.RunPython.noop)]
