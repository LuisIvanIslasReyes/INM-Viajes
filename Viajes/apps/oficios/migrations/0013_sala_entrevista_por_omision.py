"""
La sala de entrevista es un número y siempre se precarga la 1 (pedido del usuario, 14/12/2026).
Las personas que ya existían con la sala vacía o con texto que no es número quedan en la 1.
"""
from django.db import migrations, models


def sala_por_omision(apps, schema_editor):
    PersonaExpediente = apps.get_model('oficios', 'PersonaExpediente')
    for persona in PersonaExpediente.objects.only('pk', 'sala_entrevista'):
        sala = (persona.sala_entrevista or '').strip()
        if not (sala.isdigit() and int(sala) >= 1):
            persona.sala_entrevista = '1'
            persona.save(update_fields=['sala_entrevista'])


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0012_formularios_y_evidencias'),
    ]

    operations = [
        migrations.AlterField(
            model_name='personaexpediente',
            name='sala_entrevista',
            field=models.CharField(blank=True, default='1', help_text='Número de sala; por omisión la 1.', max_length=20),
        ),
        migrations.RunPython(sala_por_omision, migrations.RunPython.noop),
    ]
