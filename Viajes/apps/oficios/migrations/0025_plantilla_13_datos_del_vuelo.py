"""
Oficio 13 (Notificación a la empresa), 21/12/2026:

El acuse pedía a mano lo que ya se captura en el paso 2 «Datos del vuelo», así que el oficio no
se podía imprimir aunque el paso estuviera completo. Los campos «…» pasan a ser variables:
representante (nombre, cargo y TIA), vuelo de regreso, fecha, hora y destino.

Aplica a la plantilla, a sus traducciones y a los **borradores ya creados**, que llevan su propia
copia del texto. Solo se cambia lo que siga sin llenar: lo que alguien ya escribió a mano se
respeta, y los oficios impresos no se tocan. La versión anterior de la plantilla queda en su
historial, y en el de cada borrador se anota el cambio.
"""
import re

from django.db import migrations

CAMPOS = {
    '«NOMBRE DEL REPRESENTANTE»': '{{representante_nombre}}',
    '«CARGO DEL REPRESENTANTE»': '{{representante_cargo}}',
    '«VUELO DE SALIDA»': '{{vuelo_regreso}}',
    '«FECHA DE SALIDA»': '{{fecha_salida}}',
    '«HORA DE SALIDA»': '{{hora_salida}}',
    '«DESTINO»': '{{destino}}',
}
# La línea para el número de la TIA, solo la que va después de «Tarjeta de Identificación Aeroportuaria».
TIA_RE = re.compile(r'(Tarjeta de Identificación Aeroportuaria(?:</strong>)?,(?:\s|&nbsp;)*número(?:\s|&nbsp;)+)_{5,}')
TIA = '{{representante_tia}}'


def _adelante_texto(html):
    for campo, variable in CAMPOS.items():
        html = html.replace(campo, variable)
    return TIA_RE.sub(lambda m: m.group(1) + TIA, html)


def _atras_texto(html):
    for campo, variable in CAMPOS.items():
        html = html.replace(variable, campo)
    return html.replace(TIA, '_' * 20)


def _cambiar_plantilla(apps, cambiar):
    """Cambia el 13 y sus traducciones, con la versión anterior en el historial. Devuelve la plantilla."""
    PlantillaHistorial = apps.get_model('oficios', 'PlantillaHistorial')
    plantilla = apps.get_model('oficios', 'PlantillaOficio').objects.filter(numero=13).first()
    if not plantilla:
        return None
    for idioma, origen in [('es', plantilla), *((v.idioma, v) for v in plantilla.variantes.all())]:
        nuevo = cambiar(origen.contenido_html)
        if nuevo == origen.contenido_html:
            continue
        PlantillaHistorial.objects.create(
            plantilla=plantilla, idioma=idioma, titulo=origen.titulo, contenido_html=origen.contenido_html,
            leyenda_firma_persona=getattr(origen, 'leyenda_firma_persona', ''),
        )
        origen.contenido_html = nuevo
        origen.save(update_fields=['contenido_html'])
    return plantilla


def adelante(apps, schema_editor):
    plantilla = _cambiar_plantilla(apps, _adelante_texto)
    if not plantilla:
        return
    OficioHistorial = apps.get_model('oficios', 'OficioHistorial')
    for borrador in plantilla.instancias.filter(estado='BORRADOR'):
        nuevo = _adelante_texto(borrador.contenido_html)
        if nuevo == borrador.contenido_html:
            continue
        borrador.contenido_html = nuevo
        borrador.save(update_fields=['contenido_html', 'actualizado_en'])
        OficioHistorial.objects.create(
            instancia=borrador, accion='EDITADO',
            detalle='Actualización del sistema: los campos sin llenar toman los datos del vuelo (paso 2).',
        )


def atras(apps, schema_editor):
    # Los borradores se quedan con las variables: existen desde antes y siguen funcionando.
    _cambiar_plantilla(apps, _atras_texto)


class Migration(migrations.Migration):

    dependencies = [
        ('oficios', '0024_representante_apodo'),
    ]

    operations = [
        migrations.RunPython(adelante, atras),
    ]
