from django.db import migrations

FASES = [
    "Fase 0: Geen contact",
    "Fase 1: Verkenning",
    "Fase 2: Advies",
    "Fase 3: Plan uitwerken",
    "Fase 4: Verbouwen",
    "Fase 5: Afgerond",
]


def seed_fases(apps, schema_editor):
    Fase = apps.get_model("homeownerassociation", "Fase")
    for position, name in enumerate(FASES):
        Fase.objects.get_or_create(name=name, defaults={"position": position})


class Migration(migrations.Migration):
    dependencies = [
        ("homeownerassociation", "0025_fase_tag"),
    ]

    operations = [
        migrations.RunPython(seed_fases, migrations.RunPython.noop),
    ]
