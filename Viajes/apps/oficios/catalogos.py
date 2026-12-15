"""
Catálogos pequeños para precargar datos del vuelo en la persona (siempre editables).

- Aerolínea por el prefijo IATA del vuelo: 'HU7925' → 'HAINAN AIRLINES HOLDING CO., LTD'. Está en la base
  de datos (modelo Aerolinea) y se cambia desde el paso 2; los valores iniciales los carga la migración 0019.
- Origen por el aeropuerto de salida del Excel: 'PEK' → 'PEKÍN, CHINA'.
- Vuelo de regreso (solo SR + R): el número siguiente al de arribo, 'HU7925' → 'HU7926'.

Si el código no está, la aerolínea queda vacía y el origen queda con el código.
"""
import re

from .models import Aerolinea

AEROPUERTOS = {
    'PEK': 'PEKÍN, CHINA', 'PKX': 'PEKÍN, CHINA', 'PVG': 'SHANGHÁI, CHINA', 'SHA': 'SHANGHÁI, CHINA',
    'CAN': 'CANTÓN, CHINA', 'SZX': 'SHENZHEN, CHINA', 'CTU': 'CHENGDÚ, CHINA', 'TFU': 'CHENGDÚ, CHINA',
    'HKG': 'HONG KONG, CHINA', 'MEX': 'CIUDAD DE MÉXICO, MÉXICO', 'NLU': 'CIUDAD DE MÉXICO, MÉXICO',
    'TIJ': 'TIJUANA, MÉXICO', 'GDL': 'GUADALAJARA, MÉXICO', 'MTY': 'MONTERREY, MÉXICO',
}

_PREFIJO_RE = re.compile(r'^\s*([A-Z0-9]{2})\s*\d')
_VUELO_RE = re.compile(r'^\s*([A-Z0-9]{2})\s*(\d{1,4})\s*$')


def prefijo_de_vuelo(vuelo):
    """'hu 7925' → 'HU'; '' si no parece un vuelo."""
    prefijo = _PREFIJO_RE.match((vuelo or '').upper())
    return prefijo.group(1) if prefijo else ''


def aerolinea_de_vuelo(vuelo):
    """'HU7925' → 'HAINAN AIRLINES HOLDING CO., LTD'; '' si la clave no está en el catálogo."""
    prefijo = prefijo_de_vuelo(vuelo)
    if not prefijo:
        return ''
    return Aerolinea.objects.filter(prefijo=prefijo).values_list('nombre', flat=True).first() or ''


def guardar_aerolinea_por_omision(vuelo, nombre):
    """Desde el paso 2: lo que se propondrá en adelante para los vuelos con esa clave."""
    prefijo = prefijo_de_vuelo(vuelo)
    if prefijo and nombre:
        Aerolinea.objects.update_or_create(prefijo=prefijo, defaults={'nombre': nombre})


def vuelo_de_regreso(vuelo):
    """'HU7925' → 'HU7926': el regreso es el número siguiente al de arribo (siempre editable).
    '' si el vuelo no se reconoce o no hay número siguiente (9999)."""
    partes = _VUELO_RE.match((vuelo or '').upper())
    if not partes:
        return ''
    prefijo, numero = partes.groups()
    siguiente = int(numero) + 1
    if siguiente > 9999:
        return ''
    return f'{prefijo}{siguiente:0{len(numero)}d}'


def origen_de_aeropuerto(codigo):
    codigo = (codigo or '').strip().upper()
    return AEROPUERTOS.get(codigo, codigo)
