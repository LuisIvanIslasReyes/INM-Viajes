from django.test import SimpleTestCase

from ..actas import consecutivo_de_acta, formatear_acta, numero_relleno


class ActaTests(SimpleTestCase):

    def test_rellena_a_6_digitos(self):
        for numero, esperado in [(0, '000000'), (None, '000000'), (7, '000007'), (300, '000300'),
                                 (450, '000450'), (1000, '001000'), (1224, '001224'), (999999, '999999')]:
            with self.subTest(numero=numero):
                self.assertEqual(numero_relleno(numero), esperado)

    def test_formatear(self):
        self.assertEqual(formatear_acta(450, 2026), 'ORBC/AIMMTJ/AR000450/2026')

    def test_consecutivo_de_lo_guardado(self):
        for texto, esperado in [('ORBC/AIMMTJ/AR000316/2026', 316), ('ORBC/AIMMTJ/AR000316/2026.', 316),
                                ('450', 450), ('', None), (None, None), ('texto libre', None),
                                ('ORBC/AIMMTJ/AR000000/2026', None)]:
            with self.subTest(texto=texto):
                self.assertEqual(consecutivo_de_acta(texto), esperado)
