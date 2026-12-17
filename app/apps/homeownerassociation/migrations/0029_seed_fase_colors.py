from django.db import migrations

COLORS = {
    "Fase 0: Geen contact": "red",
    "Fase 1: Verkenning": "orange",
    "Fase 2: Advies": "azure",
    "Fase 3: Plan uitwerken": "lime",
    "Fase 4: Verbouwen": "green",
    "Fase 5: Afgerond": "purple",
}


def seed_fase_colors(apps, schema_editor):
    Fase = apps.get_model("homeownerassociation", "Fase")
    for name, color in COLORS.items():
        Fase.objects.filter(name=name).update(color=color)


class Migration(migrations.Migration):
    dependencies = [
        ("homeownerassociation", "0028_fase_color_and_changes"),
    ]

    operations = [
        migrations.RunPython(seed_fase_colors, migrations.RunPython.noop),
    ]
