from datetime import date
from django.core.management.base import BaseCommand
from stock.models import StockEntry

class Command(BaseCommand):
    help = "Add the supplied 21 December 2026 PM example only if records do not already exist."
    def handle(self, *args, **options):
        for site, o_neg in (("LRI", 31), ("GH", 16), ("LGH", 15)):
            _, created = StockEntry.objects.get_or_create(
                date=date(2026, 12, 21), shift="PM", site=site,
                defaults=dict(o_pos=0, o_neg=o_neg, a_pos=0, a_neg=0, b_pos=0, b_neg=0, units_saved=0, units_wasted=0)
            )
            self.stdout.write(f"{site}: {'created fictional example' if created else 'existing record left unchanged'}")
