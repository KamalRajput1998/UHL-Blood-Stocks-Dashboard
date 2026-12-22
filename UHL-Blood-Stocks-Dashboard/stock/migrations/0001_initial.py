import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='StockBaseline',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('site', models.CharField(choices=[('GH', 'GH (GGH)'), ('LGH', 'LGH'), ('LRI', 'LRI')], max_length=3, unique=True)),
                ('o_neg', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='Optimum O Neg stock')),
                ('b_neg', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='Optimum B Neg stock')),
            ],
            options={
                'ordering': ['site'],
                'constraints': [models.CheckConstraint(condition=models.Q(('site__in', ['GH', 'LGH', 'LRI'])), name='baseline_valid_site')],
            },
        ),
        migrations.CreateModel(
            name='StockEntry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField()),
                ('shift', models.CharField(choices=[('AM', 'AM'), ('PM', 'PM')], max_length=2, verbose_name='AM/PM')),
                ('site', models.CharField(choices=[('GH', 'GH (GGH)'), ('LGH', 'LGH'), ('LRI', 'LRI')], max_length=3)),
                ('o_pos', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='O Pos')),
                ('o_neg', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='O Neg')),
                ('a_pos', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='A Pos')),
                ('a_neg', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='A Neg')),
                ('b_pos', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='B Pos')),
                ('b_neg', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='B Neg')),
                ('units_wasted', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='Number of units wasted')),
                ('units_saved', models.PositiveIntegerField(validators=[django.core.validators.MaxValueValidator(1000000)], verbose_name='Number of units saved')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('modified_by', models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-date', '-shift', 'site'],
                'constraints': [models.UniqueConstraint(fields=('date', 'shift', 'site'), name='unique_site_stock_snapshot'), models.CheckConstraint(condition=models.Q(('shift__in', ['AM', 'PM'])), name='stock_valid_shift'), models.CheckConstraint(condition=models.Q(('site__in', ['GH', 'LGH', 'LRI'])), name='stock_valid_site')],
            },
        ),
    ]
