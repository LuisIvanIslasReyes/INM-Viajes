"""
Copias por formato (21/12/2026): cuántas veces sale el oficio al imprimirlo o descargarlo.
El 13 sale 2 veces: una se la queda el aeropuerto y otra migración. Los demás, 1.
"""
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models


def adelante(apps, schema_editor):
    apps.get_model('oficios', 'PlantillaOficio').objects.filter(numero=13).update(copias=2)


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0025_plantilla_13_datos_del_vuelo'),
    ]

    operations = [
        migrations.AddField(
            model_name='plantillaoficio',
            name='copias',
            field=models.PositiveSmallIntegerField(
                default=1, validators=[MinValueValidator(1), MaxValueValidator(5)],
                help_text='Cuántas veces sale al imprimirlo o descargarlo (ej. el 13: aeropuerto y migración).',
            ),
        ),
        migrations.RunPython(adelante, migrations.RunPython.noop),
    ]
