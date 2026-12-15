"""
Oficio 14 (Acuerdo de ejecución de acta de rechazo), 15/12/2026:

- Los dos párrafos "Toda vez que no existe una opción de vuelo…" y "La alternativa
  proporcionada…" se cambian por uno solo con el vuelo de regreso y su hora de salida.
- El ÚNICO usa {{destino}} y {{vuelo_regreso}} en lugar de «CONEXIÓN Y DESTINO» y
  «VUELOS DE SALIDA».
- {{aeropuerto}} va sin comillas: el nombre ya trae las suyas ("GENERAL ABELARDO L. RODRIGUEZ", 0022).
- El número de acta ya no se llena solo: queda ORBC/AIMMTJ/AR000_______/2026 para que el
  agente lo escriba a mano (el acuerdo se imprime antes de que exista el número).

Solo se reemplaza el texto que siga igual al original; si alguien ya lo editó en la
pantalla de plantillas, ese fragmento se deja como está. La versión anterior queda en el
historial de la plantilla para poder restaurarla.
"""
from django.db import migrations

J = 'class="ql-align-justify"'
ACTA = '<strong>ORBC/AIMMTJ/AR000_______/2026</strong>'

ANTES_TODA_VEZ = (
    f'<p {J}>Toda vez que no existe una opción de vuelo desde el aeropuerto de arribo que permita materializar el '
    'rechazo dentro de las veinticuatro horas siguientes, la empresa transportista responsable de su ejecución '
    'proporcionó una alternativa que permite efectuar oportunamente la salida de la persona extranjera del '
    'territorio nacional, a efecto de evitar prolongar innecesariamente su permanencia y atender al plazo previsto '
    'en el artículo 79 del Reglamento de la Ley de Migración.</p>'
    f'<p {J}>La alternativa proporcionada tendrá como única finalidad dar continuidad a la ejecución material del '
    'rechazo, sin que ello implique autorización de internación ni modificación alguna de la determinación '
    'previamente adoptada, privilegiando su ejecución oportuna y evitando una permanencia mayor a la estrictamente '
    'necesaria. --</p>'
)
DESPUES_TODA_VEZ = (
    f'<p {J}>Toda vez que en el {{{{aeropuerto}}}} ubicado en {{{{domicilio}}}} en el que se actúa, tiene el '
    'vuelo {{vuelo}} en el que arribó el pasajero de nombre {{extranjero_nombre}} que tiene como itinerario PEKIN '
    'REPÚBLICA POPULAR CHINA-TIJUANA-CDMX (HU7925) y su retorno de CDMX-TIJUANA-PEKIN REPÚBLICA POPULAR CHINA '
    '({{vuelo_regreso}}), que tiene salidas diarias de Tijuana, en un horario de salida de las {{hora_salida}} '
    'horas; es procedente que la empresa transportista en la que arribó el pasajero {{extranjero_nombre}}, efectúe '
    'su retorno en el vuelo {{vuelo_regreso}} al país de origen, siendo la República Popular de China, a efecto de '
    'concluir la Ejecución del Acta de Rechazo y que permita efectuar oportunamente la salida de la persona '
    'extranjera del territorio nacional, a efecto de evitar prolongar innecesariamente su permanencia y atender al '
    'plazo previsto en el artículo 79 del Reglamento de la Ley de Migración.</p>'
)

ANTES_UNICO = (
    'Ejecútese el acta de rechazo No. <strong>{{numero_acta}}</strong>, emitida a la persona extranjera '
    '{{extranjero_nombre}}, de nacionalidad {{extranjero_nacionalidad}}, mediante la ruta {{aeropuerto}} – '
    '«CONEXIÓN Y DESTINO», en los vuelos «VUELOS DE SALIDA» proporcionados por la línea aérea {{aerolinea}},'
)
DESPUES_UNICO = (
    f'Ejecútese el acta de rechazo No. {ACTA}, emitida a la persona extranjera '
    '{{extranjero_nombre}}, de nacionalidad {{extranjero_nacionalidad}}, mediante la ruta {{aeropuerto}} – '
    '{{destino}}, en el vuelo {{vuelo_regreso}} proporcionado por la línea aérea {{aerolinea}},'
)

ANTES_ACTA = 'en cumplimiento a lo ordenado en el acta No. <strong>{{numero_acta}}</strong>,'
DESPUES_ACTA = f'en cumplimiento a lo ordenado en el acta No. {ACTA},'

CAMBIOS = [
    (ANTES_TODA_VEZ, DESPUES_TODA_VEZ),
    (ANTES_UNICO, DESPUES_UNICO),
    (ANTES_ACTA, DESPUES_ACTA),
]


def aplicar(apps, schema_editor, cambios):
    PlantillaOficio = apps.get_model('oficios', 'PlantillaOficio')
    PlantillaHistorial = apps.get_model('oficios', 'PlantillaHistorial')
    plantilla = PlantillaOficio.objects.filter(numero=14).first()
    if not plantilla:
        return
    contenido = plantilla.contenido_html
    for antes, despues in cambios:
        if contenido.count(antes) == 1:
            contenido = contenido.replace(antes, despues)
    if contenido == plantilla.contenido_html:
        return
    PlantillaHistorial.objects.create(
        plantilla=plantilla, idioma='es', titulo=plantilla.titulo, contenido_html=plantilla.contenido_html,
    )
    plantilla.contenido_html = contenido
    plantilla.save(update_fields=['contenido_html'])


def adelante(apps, schema_editor):
    aplicar(apps, schema_editor, CAMBIOS)


def atras(apps, schema_editor):
    aplicar(apps, schema_editor, [(despues, antes) for antes, despues in CAMBIOS])


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0020_destino_por_omision'),
    ]

    operations = [
        migrations.RunPython(adelante, atras),
    ]
