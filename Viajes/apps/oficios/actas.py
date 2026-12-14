"""
Número de acta de la persona (sale en los oficios como ORBC/AIMMTJ/AR000316/2026).

El usuario solo escribe el consecutivo (hasta la centena de millar: 1 a 999999); el resto se
arma aquí: se rellena con ceros a 6 dígitos y se completa con el prefijo y el año del expediente.
  450  → ORBC/AIMMTJ/AR000450/2026
  1224 → ORBC/AIMMTJ/AR001224/2026
En la base se guarda el texto completo, que es lo que imprimen los oficios.
"""
import re

PREFIJO_ACTA = 'ORBC/AIMMTJ/AR'
DIGITOS_ACTA = 6
MAXIMO_ACTA = 10 ** DIGITOS_ACTA - 1  # 999999

# El consecutivo es el último grupo de dígitos antes del /año: «ORBC/AIMMTJ/AR000316/2026.» → 316.
_CONSECUTIVO_RE = re.compile(r'(\d+)/\d{4}\.?\s*$')


def numero_relleno(numero):
    """450 → '000450'. Sin número: '000000'."""
    return f'{int(numero or 0):0{DIGITOS_ACTA}d}'


def formatear_acta(numero, anio):
    """El acta como se imprime: 450, 2026 → 'ORBC/AIMMTJ/AR000450/2026'."""
    return f'{PREFIJO_ACTA}{numero_relleno(numero)}/{anio}'


def consecutivo_de_acta(texto):
    """El número que escribió el usuario a partir del acta guardada (o None si no se reconoce)."""
    texto = (texto or '').strip()
    if texto.isdigit():
        numero = int(texto)
    else:
        m = _CONSECUTIVO_RE.search(texto)
        if not m:
            return None
        numero = int(m.group(1))
    return numero if 1 <= numero <= MAXIMO_ACTA else None
