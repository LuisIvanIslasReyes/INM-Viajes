"""
{{aeropuerto}} con el nombre oficial completo (15/12/2026):
AEROPUERTO INTERNACIONAL DE TIJUANA "GENERAL ABELARDO L. RODRIGUEZ".

Cambia el valor por omisión y el de la fila de Datos de la oficina, solo si seguía con el
nombre corto de la siembra (si alguien ya lo cambió en pantalla, se respeta).
"""
from django.db import migrations, models

CORTO = 'AEROPUERTO INTERNACIONAL DE TIJUANA'
COMPLETO = 'AEROPUERTO INTERNACIONAL DE TIJUANA "GENERAL ABELARDO L. RODRIGUEZ"'


def adelante(apps, schema_editor):
    apps.get_model('oficios', 'DatosOficina').objects.filter(aeropuerto=CORTO).update(aeropuerto=COMPLETO)


def atras(apps, schema_editor):
    apps.get_model('oficios', 'DatosOficina').objects.filter(aeropuerto=COMPLETO).update(aeropuerto=CORTO)


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0021_plantilla_14_vuelo_regreso'),
    ]

    operations = [
        migrations.AlterField(
            model_name='datosoficina',
            name='aeropuerto',
            field=models.CharField(default=COMPLETO, max_length=150),
        ),
        migrations.RunPython(adelante, atras),
    ]
