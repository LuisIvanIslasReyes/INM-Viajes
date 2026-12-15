"""
Oficio 03 (Canalización a segunda revisión), 15/12/2026:

- Se imprime directo desde la tabla de registros a quien tenga SR, con el agente que canaliza
  elegido entre los firmantes habituales: su nombre va sobre su línea de firma
  (`[[ FIRMA: … :: {{canaliza_nombre}} ]]`).
- "Motivo de inconsistencia" pasa a 4 renglones más altos (`[[ RENGLÓN ALTO ]]`) para que el
  agente escriba bien. Para que siga cabiendo en una hoja, el 03 lleva el pie de la hoja
  membretada más abajo (`pie_bajo`).

Aplica a la plantilla y a sus traducciones. Solo se reemplaza el texto que siga igual al
original; si alguien ya lo editó en la pantalla de plantillas, ese fragmento se deja como está.
La versión anterior queda en el historial de la plantilla para poder restaurarla.
"""
import re

from django.db import migrations, models

LEYENDA = 'Nombre completo y firma de la autoridad migratoria que canaliza a segunda revisión'

ANTES_FIRMA = f'[[ FIRMA: {LEYENDA} ]]'
DESPUES_FIRMA = f'[[ FIRMA: {LEYENDA} :: {{{{canaliza_nombre}}}} ]]'

# Entre los dos párrafos puede haber o no salto de línea (el editor no los guarda).
ANTES_MOTIVO_RE = re.compile(
    r'<p><strong>Motivo de inconsistencia:</strong>\s*__</p>\s*<p>\[\[ RENGLÓN \]\]</p>'
)
DESPUES_MOTIVO = (
    '<p>[[ RENGLÓN ALTO: Motivo de inconsistencia: ]]</p>\n'
    '<p>[[ RENGLÓN ALTO ]]</p>\n'
    '<p>[[ RENGLÓN ALTO ]]</p>\n'
    '<p>[[ RENGLÓN ALTO ]]</p>'
)
ANTES_MOTIVO = '<p><strong>Motivo de inconsistencia:</strong> __</p>\n<p>[[ RENGLÓN ]]</p>'
DESPUES_MOTIVO_RE = re.compile(re.escape(DESPUES_MOTIVO).replace(r'\n', r'\s*'))


def _adelante_texto(html):
    if html.count(ANTES_FIRMA) == 1:
        html = html.replace(ANTES_FIRMA, DESPUES_FIRMA)
    if len(ANTES_MOTIVO_RE.findall(html)) == 1:
        html = ANTES_MOTIVO_RE.sub(lambda _m: DESPUES_MOTIVO, html)
    return html


def _atras_texto(html):
    if html.count(DESPUES_FIRMA) == 1:
        html = html.replace(DESPUES_FIRMA, ANTES_FIRMA)
    if len(DESPUES_MOTIVO_RE.findall(html)) == 1:
        html = DESPUES_MOTIVO_RE.sub(lambda _m: ANTES_MOTIVO, html)
    return html


def aplicar(apps, cambiar, pie_bajo):
    PlantillaOficio = apps.get_model('oficios', 'PlantillaOficio')
    PlantillaHistorial = apps.get_model('oficios', 'PlantillaHistorial')
    plantilla = PlantillaOficio.objects.filter(numero=3).first()
    if not plantilla:
        return
    plantilla.pie_bajo = pie_bajo
    nuevo = _cambiar_y_guardar_historial(PlantillaHistorial, plantilla, 'es', plantilla, cambiar)
    plantilla.save(update_fields=['pie_bajo', 'contenido_html'] if nuevo else ['pie_bajo'])
    for variante in plantilla.variantes.all():
        if _cambiar_y_guardar_historial(PlantillaHistorial, plantilla, variante.idioma, variante, cambiar):
            variante.save(update_fields=['contenido_html'])


def _cambiar_y_guardar_historial(PlantillaHistorial, plantilla, idioma, origen, cambiar):
    """Cambia `origen.contenido_html`; si cambió, deja la versión anterior en el historial."""
    antes = origen.contenido_html
    if not antes:  # traducción vacía = usa el texto en español
        return False
    despues = cambiar(antes)
    if despues == antes:
        return False
    PlantillaHistorial.objects.create(
        plantilla=plantilla, idioma=idioma, titulo=origen.titulo, contenido_html=antes,
        leyenda_firma_persona=getattr(origen, 'leyenda_firma_persona', ''),
    )
    origen.contenido_html = despues
    return True


def adelante(apps, schema_editor):
    aplicar(apps, _adelante_texto, pie_bajo=True)


def atras(apps, schema_editor):
    aplicar(apps, _atras_texto, pie_bajo=False)


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0022_aeropuerto_nombre_completo'),
    ]

    operations = [
        migrations.AddField(
            model_name='plantillaoficio',
            name='pie_bajo',
            field=models.BooleanField(
                default=False, verbose_name='pie de página más abajo',
                help_text='Baja el pie de la hoja membretada y aprovecha ese espacio para el texto (ej. el 03).',
            ),
        ),
        migrations.RunPython(adelante, atras),
    ]
