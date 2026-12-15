"""Oficio 03 impreso desde la tabla de registros (15/12/2026): agente que canaliza, renglones altos y pie bajo."""
import io
import shutil
from unittest import mock, skipUnless

from django.conf import settings
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from ..models import OficioInstancia, PlantillaOficio
from ..services import canalizacion
from ..services.contexto import contexto_para
from ..services.docx_oficio import (
    MARGEN_INFERIOR_PIE_BAJO_CM,
    MARGENES_CM,
    Pieza,
    pieza_de,
    render_docx,
)
from ..services.html_docx import RENGLON_ALTO_PT, EscritorHTML
from .utils import Escenario, empleado, registro, usuarios

ANCHO = Cm(18.41)
LEYENDA = 'Nombre completo y firma de la autoridad migratoria que canaliza a segunda revisión'


def escribir(html):
    document = Document()
    EscritorHTML(document, ANCHO).escribir(html)
    return document


def textos(document):
    """Todo el texto del cuerpo (párrafos y celdas), en orden."""
    return [''.join(t.text or '' for t in p.iter(qn('w:t'))) for p in document.element.body.iter(qn('w:p'))]


def anclas(header):
    return header._element.findall('.//' + qn('wp:anchor'))


class MarcadoresTests(SimpleTestCase):

    def test_firma_con_nombre_va_sobre_la_linea(self):
        nombre, linea = escribir(f'<p>[[ FIRMA: {LEYENDA} :: JUAN PÉREZ ]]</p>').paragraphs
        self.assertEqual(nombre.text, 'JUAN PÉREZ')
        self.assertTrue(nombre.runs[0].bold)
        self.assertEqual(nombre.paragraph_format.space_before, Pt(26))  # el hueco de la rúbrica, arriba
        self.assertEqual(linea.text, LEYENDA)
        self.assertIsNone(linea.paragraph_format.space_before)
        self.assertIsNotNone(linea._p.find('.//' + qn('w:pBdr')))  # la línea de firma

    def test_firma_sin_nombre_sale_como_antes(self):
        con_vacio = escribir(f'<p>[[ FIRMA: {LEYENDA} :: ]]</p>')
        sin_nombre = escribir(f'<p>[[ FIRMA: {LEYENDA} ]]</p>')
        self.assertEqual(len(con_vacio.paragraphs), 1)
        self.assertEqual(con_vacio.paragraphs[0]._p.xml, sin_nombre.paragraphs[0]._p.xml)

    def test_firma_con_nombre_lado_a_lado(self):
        document = escribir('<p>[[ FIRMA: A :: UNO || B ]]</p>')
        [tabla] = document.tables
        izquierda, derecha = tabla.rows[0].cells
        self.assertEqual([p.text for p in izquierda.paragraphs], ['UNO', 'A'])
        self.assertEqual([p.text for p in derecha.paragraphs], ['B'])

    def test_renglon_alto(self):
        [p] = escribir('<p>[[ RENGLÓN ALTO ]]</p>').paragraphs
        self.assertEqual(p.paragraph_format.line_spacing_rule, WD_LINE_SPACING.EXACTLY)
        self.assertEqual(p.paragraph_format.line_spacing, Pt(RENGLON_ALTO_PT))
        self.assertEqual(p.text, '\t​')  # la línea la dibuja el tabulador con relleno

    def test_renglon_alto_con_etiqueta(self):
        [p] = escribir('<p>[[ RENGLÓN ALTO: Motivo de inconsistencia: ]]</p>').paragraphs
        self.assertEqual(p.runs[0].text, 'Motivo de inconsistencia: ')
        self.assertTrue(p.runs[0].bold)
        self.assertEqual(p.paragraph_format.line_spacing, Pt(RENGLON_ALTO_PT))

    def test_renglon_normal_no_cambia(self):
        [p] = escribir('<p>[[ RENGLÓN ]]</p>').paragraphs
        self.assertIsNone(p.paragraph_format.line_spacing_rule)


class PieBajoTests(TestCase):

    def pieza(self, pie_bajo):
        return Pieza(titulo='T', cuerpo_html='<p>x</p>', bloque_firmas='NINGUNO', lleva_fecha=False, pie_bajo=pie_bajo)

    def test_pie_bajo_parte_la_hoja_y_reduce_el_margen(self):
        document = Document(io.BytesIO(render_docx([self.pieza(True)])))
        [section] = document.sections
        self.assertAlmostEqual(section.bottom_margin, Cm(MARGEN_INFERIOR_PIE_BAJO_CM), delta=635)
        self.assertEqual(len(anclas(section.header)), 2)  # arriba y pie, por separado

    def test_sin_pie_bajo_queda_igual(self):
        document = Document(io.BytesIO(render_docx([self.pieza(False)])))
        [section] = document.sections
        self.assertAlmostEqual(section.bottom_margin, Cm(MARGENES_CM['bottom']), delta=635)
        self.assertEqual(len(anclas(section.header)), 1)

    def test_paquete_mixto_solo_cambia_donde_cambia_el_pie(self):
        piezas = [self.pieza(False), self.pieza(True), self.pieza(True), self.pieza(False)]
        secciones = Document(io.BytesIO(render_docx(piezas))).sections
        self.assertEqual([s.header.is_linked_to_previous for s in secciones][1:], [False, True, False])
        self.assertEqual([len(anclas(secciones[i].header)) for i in (0, 1, 3)], [1, 2, 1])


class Plantilla03Tests(TestCase):
    """La migración 0023 deja el 03 (y sus traducciones) con el nombre del agente y 4 renglones altos."""

    def test_plantilla_y_traducciones(self):
        p03 = PlantillaOficio.objects.get(numero=3)
        self.assertTrue(p03.pie_bajo)
        textos_03 = [p03.contenido_html] + [v.contenido_html for v in p03.variantes.all() if v.contenido_html]
        self.assertGreaterEqual(len(textos_03), 4)  # español, chino, ruso y francés
        for html in textos_03:
            self.assertIn(f'[[ FIRMA: {LEYENDA} :: {{{{canaliza_nombre}}}} ]]', html)
            self.assertIn('[[ RENGLÓN ALTO: Motivo de inconsistencia: ]]', html)
            self.assertEqual(html.count('[[ RENGLÓN ALTO'), 4)

    def test_en_el_expediente_la_linea_sale_en_blanco(self):
        e = Escenario()
        p03 = PlantillaOficio.objects.get(numero=3)
        oficio = OficioInstancia.objects.create(persona=e.persona, plantilla=p03, contenido_html=p03.contenido_html)
        self.assertEqual(contexto_para(oficio)['canaliza_nombre'], '')
        texto = '\n'.join(textos(Document(io.BytesIO(render_docx([pieza_de(oficio)])))))
        self.assertNotIn('canaliza_nombre', texto)
        self.assertIn(LEYENDA, texto)


class CanalizacionServicioTests(TestCase):

    def setUp(self):
        self.usuario = User.objects.create_user('u', password='x')
        self.agente = empleado(10, 'Carlos Humberto', 'Carrillo Santana', plaza='JEFE DE DEPARTAMENTO',
                               firmante_habitual=True)

    def test_datos_del_pasajero_y_nombre_del_agente(self):
        r = registro(self.usuario, 'BAO/SHURUI', codigo='MEX', pais='México')
        pieza = canalizacion.pieza_canalizacion(r, self.agente)
        self.assertTrue(pieza.pie_bajo)
        self.assertEqual(pieza.contexto['canaliza_nombre'], 'CARLOS HUMBERTO CARRILLO SANTANA')
        texto = '\n'.join(textos(Document(io.BytesIO(render_docx([pieza])))))
        for esperado in ('BAO/SHURUI', 'mexicana', '14/04/1994', 'HU7925', 'CARLOS HUMBERTO CARRILLO SANTANA'):
            self.assertIn(esperado, texto)
        self.assertNotIn('LIC.', texto)  # nombre completo, sin título
        self.assertNotIn('{{', texto)

    def test_sin_agente_la_firma_sale_sin_nombre(self):
        r = registro(self.usuario, 'BAO/SHURUI', codigo='MEX', pais='México')
        pieza = canalizacion.pieza_canalizacion(r, None)
        self.assertEqual(pieza.contexto['canaliza_nombre'], '')
        texto = '\n'.join(textos(Document(io.BytesIO(render_docx([pieza])))))
        self.assertIn(LEYENDA, texto)
        self.assertIn('BAO/SHURUI', texto)
        self.assertNotIn('{{', texto)

    def test_en_el_idioma_del_pasajero(self):
        r = registro(self.usuario, 'WANG/LI', codigo='CHN')
        variante = PlantillaOficio.objects.get(numero=3).variante('zh')
        self.assertEqual(canalizacion.pieza_canalizacion(r, self.agente).titulo, variante.titulo)

    def test_sin_sr_no_se_imprime(self):
        r = registro(self.usuario, 'WANG/LI', sr=False)
        with self.assertRaises(canalizacion.ErrorCanalizacion):
            canalizacion.pieza_canalizacion(r, self.agente)


class CanalizacionVistaTests(TestCase):

    def setUp(self):
        self.aeropuerto, self.general = usuarios()
        self.client.force_login(self.aeropuerto)
        self.agente = empleado(10, 'CARLOS', 'CARRILLO', firmante_habitual=True)
        self.registro = registro(self.aeropuerto, 'WANG/LI', codigo='MEX', pais='México')

    def url(self, registro=None, agente=None):
        destino = reverse('oficios:canalizacion_sr', args=[(registro or self.registro).pk])
        return f'{destino}?empleado={(agente or self.agente).pk}'

    @mock.patch('apps.oficios.views.docx_a_pdf', return_value=b'%PDF-1.4 prueba')
    def test_pdf_para_imprimir(self, docx_a_pdf):
        resp = self.client.get(self.url())
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertIn('inline; filename="03_WANG_LI.pdf"', resp['Content-Disposition'])
        texto = '\n'.join(textos(Document(io.BytesIO(docx_a_pdf.call_args.args[0]))))
        self.assertIn('CARLOS CARRILLO', texto)

    @mock.patch('apps.oficios.views.docx_a_pdf', return_value=None)
    def test_sin_libreoffice_entrega_el_word(self, _docx_a_pdf):
        resp = self.client.get(self.url())
        self.assertEqual(resp.status_code, 200)
        self.assertIn('wordprocessingml', resp['Content-Type'])
        self.assertIn('attachment; filename="03_WANG_LI.docx"', resp['Content-Disposition'])

    def test_sin_sr(self):
        sin_sr = registro(self.aeropuerto, 'LI/WEI', sr=False)
        resp = self.client.get(self.url(registro=sin_sr))
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Segunda Revisión', resp.content.decode())

    def test_solo_firmantes_habituales_activos(self):
        for agente in (empleado(11, 'NO', 'HABITUAL'), empleado(12, 'DE', 'BAJA', firmante_habitual=True, activo=False)):
            resp = self.client.get(self.url(agente=agente))
            self.assertEqual(resp.status_code, 400)
            self.assertIn('sin agente', resp.content.decode())
        destino = reverse('oficios:canalizacion_sr', args=[self.registro.pk])
        self.assertEqual(self.client.get(destino + '?empleado=abc').status_code, 400)

    @mock.patch('apps.oficios.views.docx_a_pdf', return_value=b'%PDF-1.4 prueba')
    def test_sin_agente_imprime_la_firma_sin_nombre(self, docx_a_pdf):
        destino = reverse('oficios:canalizacion_sr', args=[self.registro.pk])
        for consulta in ('', '?empleado='):
            resp = self.client.get(destino + consulta)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp['Content-Type'], 'application/pdf')
            texto = textos(Document(io.BytesIO(docx_a_pdf.call_args.args[0])))
            self.assertNotIn('CARLOS CARRILLO', '\n'.join(texto))
            self.assertNotIn('{{canaliza_nombre}}', '\n'.join(texto))

    def test_registro_inexistente(self):
        resp = self.client.get(reverse('oficios:canalizacion_sr', args=[999999]) + f'?empleado={self.agente.pk}')
        self.assertEqual(resp.status_code, 404)

    def test_usuario_general_no_entra(self):
        self.client.force_login(self.general)
        resp = self.client.get(self.url())
        self.assertRedirects(resp, reverse('directorio:listado'), fetch_redirect_response=False)


class BotonEnLaTablaTests(TestCase):

    def setUp(self):
        self.aeropuerto, _general = usuarios()
        self.client.force_login(self.aeropuerto)

    def boton(self, html, registro_):
        inicio = html.index(f'data-registro="{registro_.pk}"')
        return html[html.rindex('<button', 0, inicio):html.index('>', inicio)]

    def test_activo_solo_con_sr(self):
        con_sr = registro(self.aeropuerto, 'CON/SR')
        sin_sr = registro(self.aeropuerto, 'SIN/SR', sr=False)
        html = self.client.get(reverse('admin_list')).content.decode()
        self.assertIn('id="modalOficio03"', html)
        self.assertIn(reverse('oficios:canalizacion_sr', args=[0]), html)
        self.assertNotIn('disabled', self.boton(html, con_sr))
        self.assertIn('ds-btn-primary', self.boton(html, con_sr))
        self.assertIn('disabled', self.boton(html, sin_sr))
        self.assertIn('Requiere SR activo', self.boton(html, sin_sr))
        self.assertNotIn('onclick="openAccionesModal', html)  # el botón anterior ya no está


@skipUnless(shutil.which(getattr(settings, 'SOFFICE_BIN', 'soffice')), 'LibreOffice no está instalado')
class Oficio03UnaHojaTests(TestCase):
    """Con los 4 renglones altos, el 03 cabe en una sola hoja en todos sus idiomas (el ruso es el más largo)."""

    def test_una_hoja(self):
        from pypdf import PdfReader

        from ..services.pdf import docx_a_pdf
        usuario = User.objects.create_user('u', password='x')
        agente = empleado(10, 'MARÍA GUADALUPE DEL CARMEN', 'HERNÁNDEZ DE LA FUENTE', firmante_habitual=True)
        for codigo in ('MEX', 'CHN', 'RUS', 'FRA'):
            with self.subTest(codigo=codigo):
                r = registro(usuario, 'ZHANGWEIGUOXIAOMING/ALEXANDRAMARIAKONSTANTINOVNA', codigo=codigo)
                pdf = docx_a_pdf(canalizacion.docx_canalizacion(r, agente))
                self.assertIsNotNone(pdf)
                self.assertEqual(len(PdfReader(io.BytesIO(pdf)).pages), 1)
