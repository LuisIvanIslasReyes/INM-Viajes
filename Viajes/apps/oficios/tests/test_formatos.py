"""Marcadores del texto (renglón, tabla, firma, nueva hoja, varios títulos, «…») y los formatos 08–14."""
import datetime
import io
from decimal import Decimal
from importlib import import_module

from docx import Document
from docx.enum.text import WD_TAB_LEADER
from docx.shared import Cm
from django.apps import apps
from django.test import SimpleTestCase, TestCase

from ..models import MotivoRechazo, OficioInstancia, PlantillaOficio, RepresentanteAerolinea
from ..services import expedientes as servicio
from ..services.contexto import CLAVES
from ..services.docx_oficio import pieza_de, render_docx
from ..services.html_docx import EscritorHTML, pendientes
from ..services.variables import variables_usadas
from .utils import Escenario, MediaTemporalMixin, registro, usuarios

ANCHO = Cm(18.41)


def _escribir(html, al_nueva_hoja=None):
    document = Document()
    EscritorHTML(document, ANCHO, al_nueva_hoja=al_nueva_hoja).escribir(html)
    return document


def _abrir(docx_bytes):
    return Document(io.BytesIO(docx_bytes))


class MarcadoresTests(SimpleTestCase):

    def test_renglon_y_linea_al_final(self):
        doc = _escribir('<p>[[ RENGLÓN ]]</p><p>[[ renglon ]]</p><p>Hora: __</p>')
        textos = [p.text for p in doc.paragraphs]
        self.assertEqual(textos, ['\t\u200b', '\t\u200b', 'Hora:\t\u200b'])
        for p in doc.paragraphs:
            [tab] = list(p.paragraph_format.tab_stops)
            self.assertEqual(tab.leader, WD_TAB_LEADER.LINES)

    def test_separador_con_varios_titulos(self):
        [p] = _escribir('<p>[[ CONSTE | SE CIERRA Y SE AUTORIZA LO ACTUADO ]]</p>').paragraphs
        self.assertEqual(p.text, '\t CONSTE \t SE CIERRA Y SE AUTORIZA LO ACTUADO \t\u200b')
        self.assertEqual(len(p.paragraph_format.tab_stops), 3)
        self.assertTrue(all(t.leader == WD_TAB_LEADER.DASHES for t in p.paragraph_format.tab_stops))

    def test_tabla_una_fila_por_parrafo(self):
        doc = _escribir('<p>[[ TABLA ]]</p><p>Nombre: A</p><p>Nacionalidad: b</p><p>[[ /TABLA ]]</p><p>Fin</p>')
        [tabla] = doc.tables
        self.assertEqual([f.cells[0].text for f in tabla.rows], ['Nombre: A', 'Nacionalidad: b'])
        self.assertEqual(tabla.style.name, 'Table Grid')
        self.assertEqual([p.text for p in doc.paragraphs], ['Fin'])

    def test_firma(self):
        [p] = _escribir('<p>[[ FIRMA: NOMBRE Y FIRMA DEL REPRESENTANTE ]]</p>').paragraphs
        self.assertEqual(p.text, 'NOMBRE Y FIRMA DEL REPRESENTANTE')
        self.assertIn('<w:pBdr>', p._p.pPr.xml)
        self.assertTrue(p.runs[0].bold)

    def test_nueva_hoja_llama_al_encabezado_y_se_ignora_sin_el(self):
        llamadas = []
        doc = _escribir('<p>A</p><p>[[ NUEVA HOJA ]]</p><p>B</p>', al_nueva_hoja=lambda: llamadas.append(1))
        self.assertEqual(llamadas, [1])
        self.assertEqual([p.text for p in doc.paragraphs], ['A', 'B'])
        doc = _escribir('<p>[[ RECUADRO ]]</p><p>[[ NUEVA HOJA ]]</p><p>x</p><p>[[ /RECUADRO ]]</p>')
        self.assertEqual(doc.tables[0].rows[0].cells[0].text, 'x')

    def test_pendientes(self):
        self.assertEqual(pendientes('<p>vuelo «VUELO» a <strong>«DESTINO»</strong> y «VUELO»</p>'), ['VUELO', 'DESTINO'])
        self.assertEqual(pendientes(''), [])
        # En ruso y francés «…» también son comillas: con minúsculas no es un campo.
        self.assertEqual(pendientes('<p>marca «Vasco Translator V4 (electronic translator)» y «DESTINO» «123»</p>'),
                         ['DESTINO'])


class FormatosTests(MediaTemporalMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.aero, _ = usuarios()
        self.e = Escenario(self.aero)
        self.e.persona.motivo_rechazo = MotivoRechazo.objects.first()
        self.e.persona.numero_acta = 'ORBC/AIMMTJ/AR000316/2026'
        self.e.persona.fecha_arribo = datetime.date(2026, 11, 17)
        self.e.persona.origen = 'PEKÍN, CHINA'
        self.e.persona.aerolinea = 'HAINAN AIRLINES'
        self.e.persona.save()

    def _oficio(self, numero):
        plantilla = PlantillaOficio.objects.get(numero=numero)
        [oficio] = servicio.crear_borradores(self.e.persona, [plantilla], self.aero)
        return oficio

    def _documento(self, oficio):
        return _abrir(render_docx([pieza_de(oficio)]))

    def test_todas_las_plantillas_usan_variables_existentes(self):
        for plantilla in PlantillaOficio.objects.all():
            with self.subTest(plantilla=plantilla.clave):
                self.assertLessEqual(set(variables_usadas(plantilla.contenido_html)), CLAVES)

    def test_08_y_12_constancias(self):
        doc = self._documento(self._oficio(8))
        textos = [p.text for p in doc.paragraphs]
        self.assertEqual(textos[5], 'CONSTANCIA DE LLAMADA PERSONAL')
        self.assertTrue(textos[6].startswith('En Tijuana, Baja California, siendo el día'))  # sin línea de fecha
        self.assertIn('Nombre de la persona con quien se comunicó', '\n'.join(textos))

        doc = self._documento(self._oficio(12))
        cuerpo = '\n'.join(p.text for p in doc.paragraphs)
        self.assertIn('firmar el acta de rechazo número ORBC/AIMMTJ/AR000316/2026', cuerpo)
        self.assertIn('\t CONSTE \t SE CIERRA Y SE AUTORIZA LO ACTUADO \t', cuerpo)
        self.assertEqual(len(doc.tables[0].rows), 2)  # constancia: autoridad/persona y testigos

    def test_09_tabla_recuadro_y_firmas_sin_testigos(self):
        oficio = self._oficio(9)
        doc = self._documento(oficio)
        datos, evidencia, firmas = doc.tables
        self.assertEqual(len(datos.rows), 4)
        self.assertEqual(datos.rows[1].cells[0].text, 'Nombre: WANG PRUEBA')
        # Sin evidencias capturadas: un bloque en blanco para llenar a mano.
        self.assertIn('Verificación realizada a:', evidencia.rows[0].cells[0].text)
        self.assertIn('(Fotografía del registro de llamadas', evidencia.rows[0].cells[0].text)
        self.assertEqual(len(firmas.rows), 1)
        self.assertIn('LA PERSONA EXTRANJERA', firmas.rows[0].cells[1].text)
        # No lleva testigos: imprime aunque el expediente no los tenga.
        self.e.expediente.testigo_1 = self.e.expediente.testigo_2 = None
        self.e.expediente.save()
        self.assertEqual(servicio.revisar(OficioInstancia.objects.get(pk=oficio.pk))[0], [])

    def test_13_dos_hojas_acuse_y_campos_por_llenar(self):
        oficio = self._oficio(13)
        doc = self._documento(oficio)
        cuerpo = '\n'.join(p.text for p in doc.paragraphs)
        self.assertIn('Fecha de arribo: 17 de noviembre de 2026.', cuerpo)
        self.assertIn('Origen: PEKÍN, CHINA', cuerpo)
        self.assertIn('se notifica a la aerolínea HAINAN AIRLINES', cuerpo)
        # La segunda hoja repite el encabezado institucional, con salto de página.
        # La 1.ª hoja (acuse) sale 2 veces (aeropuerto y migración); la de alimentación, 1.
        encabezados = [p for p in doc.paragraphs if p.text == 'SECRETARÍA DE GOBERNACIÓN']
        self.assertEqual([bool(p.paragraph_format.page_break_before) for p in encabezados], [False, False, True])
        self.assertEqual(len(doc.sections), 2)
        self.assertEqual(cuerpo.count('ACUSE DE NOTIFICACIÓN Y PROGRAMACIÓN DE SALIDA'), 2)
        self.assertEqual(cuerpo.count('NOMBRE Y FIRMA DEL REPRESENTANTE DE LA EMPRESA TRANSPORTISTA'), 2)
        self.assertEqual(cuerpo.count('REQUERIMIENTOS DE ALIMENTACIÓN DURANTE LA EJECUCIÓN'), 1)
        # Las dos hojas del acuse son idénticas.
        textos = [p.text for p in doc.paragraphs if p.text]
        fin = textos.index('SECRETARÍA DE GOBERNACIÓN', 1)
        self.assertEqual(textos[:fin], textos[fin:2 * fin])
        [firmas] = doc.tables  # la tabla de firmas es de la última hoja: no se repite
        self.assertIn('NOMBRE Y FIRMA DEL REPRESENTANTE DE LA EMPRESA TRANSPORTISTA', firmas.rows[0].cells[0].text)
        # Sin los datos del paso 2 no se puede imprimir, y dice cuáles faltan.
        [error], _ = servicio.revisar(oficio)
        self.assertIn('paso 2', error)
        self.assertIn('Representante de la aerolínea: nombre', error)
        self.assertIn('Hora del vuelo de salida', error)

    def _llenar_paso_2(self):
        persona = self.e.persona
        persona.vuelo_regreso, persona.destino = 'HU7926', 'PEKIN REPÚBLICA POPULAR DE CHINA'
        persona.fecha_salida, persona.hora_salida = datetime.date(2026, 12, 22), datetime.time(7, 20)
        persona.representante = RepresentanteAerolinea.objects.create(
            nombre='REPRESENTANTE PRUEBA', apodo='DANIEL', tia='1234567', cargo='REPRESENTANTE LEGAL')
        persona.save()

    def test_13_se_llena_con_los_datos_del_vuelo(self):
        self._llenar_paso_2()
        oficio = self._oficio(13)
        self.assertEqual(servicio.revisar(oficio)[0], [])
        cuerpo = '\n'.join(p.text for p in self._documento(oficio).paragraphs)
        self.assertIn('por conducto de REPRESENTANTE PRUEBA, quien se desempeña con el cargo de REPRESENTANTE LEGAL en',
                      cuerpo)
        self.assertIn('Tarjeta de Identificación Aeroportuaria, número 1234567 recibiendo', cuerpo)
        self.assertIn('será el número HU7926 del día 22 de diciembre de 2026, a las 07:20 horas, con destino a '
                      'PEKIN REPÚBLICA POPULAR DE CHINA.', cuerpo)
        self.assertNotIn('«', cuerpo)
        servicio.imprimir(oficio, self.aero)
        self.assertFalse(oficio.editable)

    def test_copias_en_el_paquete_y_al_congelar(self):
        self._llenar_paso_2()
        self.assertEqual(list(PlantillaOficio.objects.filter(copias__gt=1).values_list('numero', flat=True)), [13])
        o11, o13, o14 = (self._oficio(n) for n in (11, 13, 14))
        doc = _abrir(servicio.render_paquete([o14, o13, o11]))
        self.assertEqual(len(doc.sections), 4)  # 11, 13, 13 y 14
        cuerpo = '\n'.join(p.text for p in doc.paragraphs)
        self.assertEqual(cuerpo.count('ACUSE DE NOTIFICACIÓN Y PROGRAMACIÓN DE SALIDA'), 2)
        self.assertEqual(cuerpo.count('REQUERIMIENTOS DE ALIMENTACIÓN DURANTE LA EJECUCIÓN'), 1)
        # Un formato sin [[ NUEVA HOJA ]] se repite completo, con sus firmas.
        PlantillaOficio.objects.filter(numero=11).update(copias=3)
        doc = _abrir(servicio.render_paquete([OficioInstancia.objects.get(pk=o11.pk)]))
        self.assertEqual((len(doc.sections), len(doc.tables)), (3, 6))  # 2 por copia: recuadro y firmas
        # El impreso conserva sus copias aunque después cambie la plantilla.
        servicio.imprimir(o13, self.aero)
        PlantillaOficio.objects.filter(numero=13).update(copias=1)
        o13 = OficioInstancia.objects.get(pk=o13.pk)
        self.assertEqual(len(_abrir(servicio.docx_de(o13)).sections), 2)
        self.assertEqual(len(_abrir(servicio.render_paquete([o13])).sections), 2)

    def test_0025_corrige_borradores_y_respeta_lo_escrito_e_impreso(self):
        migracion = import_module('apps.oficios.migrations.0025_plantilla_13_datos_del_vuelo')
        self._llenar_paso_2()
        nuevo = PlantillaOficio.objects.get(numero=13).contenido_html
        migracion.atras(apps, None)
        viejo = PlantillaOficio.objects.get(numero=13).contenido_html
        self.assertIn('«NOMBRE DEL REPRESENTANTE»', viejo)
        self.assertIn('número ____________________ recibiendo', viejo)

        oficio = self._oficio(13)  # borrador creado con el texto viejo, con un campo ya escrito a mano
        oficio.contenido_html = viejo.replace('«DESTINO»', 'SHANGHÁI')
        oficio.save()
        self.assertIn('Falta llenar', servicio.revisar(oficio)[0][0])
        migracion.adelante(apps, None)
        oficio.refresh_from_db()
        self.assertEqual(PlantillaOficio.objects.get(numero=13).contenido_html, nuevo)
        self.assertEqual(oficio.contenido_html, nuevo.replace('{{destino}}', 'SHANGHÁI'))
        self.assertEqual(servicio.revisar(oficio)[0], [])
        self.assertIn('Actualización del sistema', oficio.historial.first().detalle)
        # Otra vez no cambia nada ni repite el historial.
        entradas = oficio.historial.count()
        migracion.adelante(apps, None)
        self.assertEqual(oficio.historial.count(), entradas)

        # Un impreso no se toca.
        OficioInstancia.objects.filter(pk=oficio.pk).update(contenido_html=viejo, estado='IMPRESO')
        migracion.adelante(apps, None)
        oficio.refresh_from_db()
        self.assertEqual(oficio.contenido_html, viejo)

    def test_14_firmas_de_tres_filas(self):
        doc = self._documento(self._oficio(14))
        [firmas] = doc.tables
        self.assertEqual(len(firmas.rows), 3)
        self.assertIn('LA AUTORIDAD MIGRATORIA', firmas.rows[0].cells[0].text)
        # Fila de en medio combinada: una sola firma centrada.
        medio = firmas.rows[1]
        self.assertEqual(medio.cells[0]._tc, medio.cells[1]._tc)
        self.assertIn('NOMBRE Y FIRMA DEL REPRESENTANTE DE LA AEROLÍNEA', medio.cells[0].text)
        self.assertIn('TESTIGO DE ASISTENCIA', firmas.rows[2].cells[1].text)
        cuerpo = '\n'.join(p.text for p in doc.paragraphs)
        self.assertIn('\t ACUERDA \t', cuerpo)
        # El nombre del aeropuerto ya trae comillas: la plantilla no le pone otras.
        self.assertIn('Toda vez que en el AEROPUERTO INTERNACIONAL DE TIJUANA "GENERAL ABELARDO L. RODRIGUEZ" '
                      'ubicado en', cuerpo)
        # El número de acta lo escribe el agente a mano: va en blanco, no el de la persona.
        self.assertEqual(cuerpo.count('acta No. ORBC/AIMMTJ/AR000_______/2026,'), 1)
        self.assertIn('acta de rechazo No. ORBC/AIMMTJ/AR000_______/2026,', cuerpo)
        self.assertNotIn('AR000316', cuerpo)
        self.assertIn('mediante la ruta AEROPUERTO INTERNACIONAL DE TIJUANA "GENERAL ABELARDO L. RODRIGUEZ" – PEKIN REPÚBLICA POPULAR DE CHINA',
                      cuerpo)

    def test_14_cumplase_y_cierre_van_en_la_hoja_de_las_firmas(self):
        # Legalmente una hoja no puede llevar solo firmas.
        doc = self._documento(self._oficio(14))
        parrafos = [p for p in doc.paragraphs if p.text.strip()]
        cumplase, cierre = parrafos[-2], parrafos[-1]
        self.assertIn('CÚMPLASE', cumplase.text)
        self.assertTrue(cierre.text.startswith('Así lo acuerda y firma'))
        for parrafo in (cumplase, cierre):
            self.assertTrue(parrafo.paragraph_format.keep_with_next)
            self.assertTrue(parrafo.paragraph_format.keep_together)
        # Lo de antes del CÚMPLASE sí puede quedar en la hoja anterior.
        self.assertFalse(parrafos[-3].paragraph_format.keep_with_next)
        # La tabla de firmas no se reparte: todas las filas menos la última van con la siguiente.
        [firmas] = doc.tables
        for fila in firmas.rows[:-1]:
            self.assertTrue(all(p.paragraph_format.keep_with_next for c in fila.cells for p in c.paragraphs))
        self.assertFalse(any(p.paragraph_format.keep_with_next
                             for c in firmas.rows[-1].cells for p in c.paragraphs))

    def test_precarga_arribo_origen_y_aerolinea(self):
        r = registro(self.aero, 'ARRIBO PRUEBA')
        datos = servicio.datos_desde_registro(r)
        self.assertEqual((datos['fecha_arribo'], datos['origen'], datos['aerolinea']),
                         (datetime.date(2026, 11, 24), 'PEKÍN, CHINA', 'HAINAN AIRLINES HOLDING CO., LTD'))


class TamanoLetraTests(MediaTemporalMixin, TestCase):

    def test_cada_plantilla_con_el_tamano_de_su_word_y_congelado(self):
        tamanos = dict(PlantillaOficio.objects.values_list('numero', 'tamano_letra_pt'))
        self.assertEqual({n: float(t) for n, t in tamanos.items()},
                         {2: 9.5, 3: 7.0, 4: 8.0, Decimal('4.1'): 8.0, 5: 9.5, 7: 9.5, 8: 9.5, 9: 9.0, 11: 10.0,
                          12: 9.0, 13: 9.0, 14: 9.0})
        aero, _ = usuarios()
        e = Escenario(aero)
        [o02, o11] = servicio.crear_borradores(e.persona, [e.p02, e.p11], aero)
        doc = _abrir(render_docx([pieza_de(o02), pieza_de(o11)]))
        tamanos_02 = {r.font.size.pt for p in doc.paragraphs[:12] for r in p.runs if r.text.strip()}
        self.assertEqual(tamanos_02, {9.5})
        ultimo = [r for p in doc.paragraphs for r in p.runs if r.text.strip()][-1]
        self.assertEqual(ultimo.font.size.pt, 10.0)  # el 11, en la segunda sección
        servicio.imprimir(o02, aero)
        e.p02.tamano_letra_pt = 11
        e.p02.save()
        self.assertEqual(pieza_de(OficioInstancia.objects.get(pk=o02.pk)).tamano_pt, 9.5)
