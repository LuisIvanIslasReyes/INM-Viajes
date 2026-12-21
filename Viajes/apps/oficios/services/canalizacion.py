"""
Oficio 03 (Canalización a segunda revisión) impreso directo desde la tabla de registros.

Aplica a todo pasajero con SR (petición del usuario, 15/12/2026): el agente marca SR, elige
quién canaliza (un firmante habitual; opcional: sin él la línea de firma sale sin nombre para
llenarla a mano) y se imprime. No crea expediente ni borrador: los datos salen
del pasajero del vuelo (`datos_desde_registro`) y el texto de la plantilla 03 vigente,
en el idioma del pasajero si hay traducción.
"""
from django.utils import timezone

from ..models import IDIOMA_EN_TEXTO, PlantillaOficio
from .contexto import CLAVES, contexto_oficina, fecha_corta, fecha_larga
from .docx_oficio import Pieza, formato_de, render_docx
from .expedientes import _slug, datos_desde_registro, texto_base
from .variables import sustituir

NUMERO_PLANTILLA = 3


class ErrorCanalizacion(Exception):
    """No se puede imprimir (con mensaje para el usuario)."""


def plantilla_canalizacion():
    plantilla = PlantillaOficio.objects.filter(numero=NUMERO_PLANTILLA, activo=True).first()
    if not plantilla:
        raise ErrorCanalizacion('La plantilla 03 (Canalización a segunda revisión) no existe o está inactiva.')
    return plantilla


def contexto_canalizacion(registro, empleado, fecha=None):
    """Variables del 03 para el pasajero; lo que no aplica sale vacío (nunca la {{variable}} literal).

    `empleado` puede ser None: la firma sale sin nombre sobre la línea.
    """
    datos = datos_desde_registro(registro)
    contexto = dict.fromkeys(CLAVES, '')
    contexto.update(contexto_oficina(fecha or timezone.localdate()))
    contexto.update({
        'extranjero_nombre': datos['nombre'],
        'extranjero_nacionalidad': datos['nacionalidad'],
        'extranjero_fecha_nacimiento': fecha_corta(datos['fecha_nacimiento']),
        'extranjero_documento': datos['documento'],
        'extranjero_idioma': IDIOMA_EN_TEXTO.get(datos['idioma'], ''),
        'vuelo': datos['vuelo'],
        'fecha_arribo': fecha_larga(datos['fecha_arribo']),
        'origen': datos['origen'],
        'aerolinea': datos['aerolinea'],
        'canaliza_nombre': empleado.nombre_completo.upper() if empleado else '',
    })
    return contexto, datos['idioma']


def pieza_canalizacion(registro, empleado, fecha=None):
    if not registro.segunda_revision:
        raise ErrorCanalizacion('El oficio 03 solo se imprime a pasajeros con Segunda Revisión (SR).')
    plantilla = plantilla_canalizacion()
    contexto, idioma = contexto_canalizacion(registro, empleado, fecha)
    idioma, html = texto_base(plantilla, idioma)
    formato = formato_de(plantilla, plantilla.variante(idioma))
    cuerpo, _desconocidas = sustituir(html, contexto)
    return Pieza(
        titulo=formato['titulo'],
        cuerpo_html=cuerpo,
        bloque_firmas=formato['bloque_firmas'],
        lleva_fecha=formato['lleva_fecha'],
        contexto=contexto,
        tamano_pt=formato['tamano_letra_pt'],
        leyenda_persona=formato['leyenda_persona'],
        pie_bajo=formato['pie_bajo'],
        copias=formato['copias'],
    )


def docx_canalizacion(registro, empleado, fecha=None):
    return render_docx([pieza_canalizacion(registro, empleado, fecha)])


def nombre_archivo_canalizacion(registro, extension):
    return f'03_{_slug(registro.nombre_pasajero)}.{extension}'
