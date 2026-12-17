from django.db import migrations

TAGS = [
    "Nieuwsbrief",
    "Netwerkbijeenkomst",
    "Buurtbijeenkomst",
    "Cursus",
    "Contact PL",
    "Advies",
    "Activatieteam",
    "Planvorming",
    "Subsidie aangevraagd",
    "ALV",
    "Besluitvorming",
    "Uitvoering",
    "Thiemo",
    "Sven",
    "Sytse",
    "Bilal",
    "Sherida",
    "Kristine",
    "Jolanda",
    "Rachid",
    "Wieke",
    "Babette",
]


def seed_tags(apps, schema_editor):
    Tag = apps.get_model("homeownerassociation", "Tag")
    for name in TAGS:
        Tag.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("homeownerassociation", "0026_seed_fases"),
    ]

    operations = [
        migrations.RunPython(seed_tags, migrations.RunPython.noop),
    ]
