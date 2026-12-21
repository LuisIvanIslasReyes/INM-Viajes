import datetime
import os
import shutil
from unittest import mock, skipUnless

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import (
    Aerolinea, Evidencia, Expediente, MotivoRechazo, OficioInstancia, PersonaExpediente, PlantillaOficio,
)
from ..services import expedientes as servicio
from .utils import Escenario, MediaTemporalMixin, empleado, registro, usuarios

DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


class PermisosTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.aero, cls.general = usuarios()
        cls.e = Escenario(cls.aero)
        cls.oficio = OficioInstancia.objects.create(persona=cls.e.persona, plantilla=cls.e.p02)

    def test_general_y_anonimo_no_entran(self):
        urls = [reverse('oficios:lista'), reverse('oficios:nuevo'), reverse('oficios:detalle', args=[self.e.expediente.pk]),
                reverse('oficios:oficio', args=[self.oficio.pk]), reverse('oficios:plantillas')]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)  # anónimo → login
        self.client.force_login(self.general)
        for url in urls:
            with self.subTest(url=url, rol='general'):
                self.assertRedirects(self.client.get(url), reverse('directorio:listado'), fetch_redirect_response=False)

    def test_acciones_solo_post(self):
        self.client.force_login(self.aero)
        for nombre in ['oficio_imprimir', 'oficio_reabrir', 'oficio_eliminar']:
            with self.subTest(nombre=nombre):
                self.assertEqual(self.client.get(reverse(f'oficios:{nombre}', args=[self.oficio.pk])).status_code, 405)

    def test_menu_muestra_oficios_solo_al_flujo_principal(self):
        self.client.force_login(self.aero)
        self.assertContains(self.client.get(reverse('oficios:lista')), 'href="/oficios/"')
        self.client.force_login(self.general)
        self.assertNotContains(self.client.get(reverse('directorio:listado')), 'href="/oficios/"')


class ExpedienteVistasTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.aero, _ = usuarios()

    def setUp(self):
        self.client.force_login(self.aero)

    def test_buscar_y_crear_desde_el_vuelo(self):
        marcado = registro(self.aero, 'ZHANG WEI PRUEBA', r=True)
        registro(self.aero, 'SIN MARCAS PRUEBA', sr=False)
        resp = self.client.get(reverse('oficios:nuevo'), {'q': 'prueba'})
        self.assertEqual([r.pk for r in resp.context['registros']], [marcado.pk])  # solo SR con R o I por defecto
        resp = self.client.get(reverse('oficios:nuevo'), {'q': 'prueba', 'buscar': '1'})  # sin la casilla
        self.assertEqual(len(resp.context['registros']), 2)

        resp = self.client.post(reverse('oficios:nuevo'), {'registros': [marcado.pk]})
        exp = Expediente.objects.get()
        self.assertRedirects(resp, reverse('oficios:detalle', args=[exp.pk]), fetch_redirect_response=False)
        self.assertEqual(exp.personas.get().nombre, 'ZHANG WEI PRUEBA')

    def test_por_defecto_lista_sr_con_r_o_i_de_hoy(self):
        hoy = timezone.make_aware(datetime.datetime.combine(timezone.localdate(), datetime.time(9, 30)))
        rechazo = registro(self.aero, 'SR Y R', r=True, vuelo_fecha=hoy)
        internacion = registro(self.aero, 'SR E I', pi=True, vuelo_fecha=hoy)
        registro(self.aero, 'SOLO SR', vuelo_fecha=hoy)
        registro(self.aero, 'R SIN SR', sr=False, r=True, vuelo_fecha=hoy)
        registro(self.aero, 'I SIN SR', sr=False, pi=True, vuelo_fecha=hoy)
        registro(self.aero, 'SR Y R DE OTRO DIA', r=True)  # vuelo del 24/11/2026
        resp = self.client.get(reverse('oficios:nuevo'))  # sin escribir nada
        self.assertEqual(resp.context['form']['fecha'].value(), timezone.localdate().isoformat())
        self.assertEqual({r.pk for r in resp.context['registros']}, {rechazo.pk, internacion.pk})
        resp = self.client.get(reverse('oficios:nuevo'), {'buscar': '1'})  # sin criterios no lista nada
        self.assertFalse(resp.context['buscando'])

    def test_sin_elegir_no_crea_salvo_vacio(self):
        self.client.post(reverse('oficios:nuevo'), {})
        self.assertFalse(Expediente.objects.exists())
        self.client.post(reverse('oficios:nuevo'), {'accion': 'vacio'})
        self.assertEqual(Expediente.objects.get().personas.count(), 0)

    def test_agregar_al_existente(self):
        exp = servicio.crear_expediente(self.aero, [])
        r = registro(self.aero, 'NUEVO PRUEBA')
        resp = self.client.post(reverse('oficios:nuevo'), {'expediente': exp.pk, 'registros': [r.pk]})
        self.assertRedirects(resp, reverse('oficios:detalle', args=[exp.pk]), fetch_redirect_response=False)
        self.assertEqual(exp.personas.get().nombre, 'NUEVO PRUEBA')

    def test_encabezado_con_el_nombre_junto_al_folio(self):
        e = Escenario(self.aero)
        url = reverse('oficios:detalle', args=[e.expediente.pk])
        resp = self.client.get(url)
        self.assertContains(resp, f'<title>{e.expediente.folio} · WANG PRUEBA · Oficios')
        self.assertContains(resp, '<span class="ofi-titulo-nombre">WANG PRUEBA</span>', html=False)
        self.assertContains(resp, 'Doc. EG2830939')  # datos para confirmar que es la persona
        self.assertContains(resp, 'Vuelo HU7925')

        PersonaExpediente.objects.create(expediente=e.expediente, nombre='LI PRUEBA', orden=2)
        resp = self.client.get(url)
        self.assertContains(resp, '<span class="ofi-titulo-nombre">WANG PRUEBA y 1 más</span>', html=False)
        self.assertContains(resp, f'href="#persona-{e.persona.pk}"')
        self.assertContains(resp, 'Sin documento')  # LI no trae documento

    def test_firmas(self):
        e = Escenario(self.aero)
        url = reverse('oficios:guardar_firmas', args=[e.expediente.pk])
        otro = empleado(20, 'OTRO', 'FIRMANTE', plaza='REPRESENTANTE LOCAL', firmante_habitual=True)
        self.client.post(url, {'firmante': otro.pk, 'testigo_1': e.testigo_1.pk, 'testigo_2': e.testigo_2.pk,
                               'resultado': 'INTERNACION'})
        e.expediente.refresh_from_db()
        self.assertEqual((e.expediente.firmante, e.expediente.resultado), (otro, 'INTERNACION'))

        resp = self.client.post(url, {'firmante': otro.pk, 'testigo_1': otro.pk, 'testigo_2': '', 'resultado': 'RECHAZO'})
        self.assertContains(resp, 'deben ser personas distintas')
        e.expediente.refresh_from_db()
        self.assertEqual(e.expediente.testigo_1, e.testigo_1)

    def test_firmas_solo_firmantes_habituales(self):
        e = Escenario(self.aero)
        url = reverse('oficios:guardar_firmas', args=[e.expediente.pk])
        comun = empleado(21, 'NO', 'HABITUAL', plaza='AGENTE FEDERAL DE MIGRACIÓN')
        for campo in ('firmante', 'testigo_1', 'testigo_2'):
            with self.subTest(campo=campo):
                datos = {'firmante': e.firmante.pk, 'testigo_1': e.testigo_1.pk, 'testigo_2': e.testigo_2.pk,
                         'resultado': 'RECHAZO', campo: comun.pk}
                resp = self.client.post(url, datos)
                self.assertContains(resp, 'solo se pueden elegir empleados marcados como firmante habitual')
                e.expediente.refresh_from_db()
                self.assertNotIn(comun, (e.expediente.firmante, e.expediente.testigo_1, e.expediente.testigo_2))

    def test_firmas_listan_habituales_al_enfocar(self):
        """Paso 3: firmante y testigos muestran la lista de firmantes habituales al enfocar (data-minimo="0")."""
        e = Escenario(self.aero)
        resp = self.client.get(reverse('oficios:detalle', args=[e.expediente.pk]))
        self.assertContains(resp, 'data-minimo="0"', count=3)
        self.assertContains(resp, 'placeholder="Elige de la lista o busca por nombre o número…"', count=3)

    def test_detalle_pasos_con_su_avance(self):
        e = Escenario(self.aero)
        url = reverse('oficios:detalle', args=[e.expediente.pk])

        def pasos():
            return {p['titulo']: p for p in self.client.get(url).context['pasos']}

        e.persona.sexo = ''
        e.persona.save()
        p = pasos()
        self.assertEqual(len(p), 6)
        self.assertTrue(p['Datos del vuelo']['na'])  # nadie es SR + R todavía
        self.assertFalse(p['Datos del vuelo']['actual'])
        self.assertFalse(p['Datos del extranjero']['listo'])
        self.assertIn('sexo', p['Datos del extranjero']['detalle'])
        self.assertTrue(p['Datos del extranjero']['actual'])
        self.assertIn('resultado', p['Firmante y testigos']['detalle'])  # todavía Pendiente

        e.persona.sexo = 'M'
        e.persona.motivo_rechazo = MotivoRechazo.objects.filter(activo=True).first()  # con rechazo es obligatorio
        e.persona.save()
        e.expediente.resultado = Expediente.Resultado.RECHAZO
        e.expediente.save()
        p = pasos()
        self.assertTrue(p['Datos del extranjero']['listo'])
        # Con SR + R el paso 2 aplica y detiene el flujo hasta tener el vuelo de regreso y la aerolínea.
        self.assertFalse(p['Datos del vuelo']['na'])
        self.assertTrue(p['Datos del vuelo']['actual'])
        self.assertEqual(p['Datos del vuelo']['detalle'],
                         'WANG PRUEBA: falta vuelo de regreso, fecha de salida, hora de salida, aerolínea.')
        self.assertEqual(e.persona.destino, 'PEKIN REPÚBLICA POPULAR DE CHINA')  # por omisión: no cuenta como faltante
        e.persona.vuelo_regreso, e.persona.aerolinea = 'HU7926', 'HAINAN AIRLINES'
        e.persona.save()
        p = pasos()
        self.assertFalse(p['Datos del vuelo']['listo'])
        self.assertEqual(p['Datos del vuelo']['detalle'], 'WANG PRUEBA: falta fecha de salida, hora de salida.')
        e.persona.fecha_salida, e.persona.hora_salida = datetime.date(2026, 11, 18), datetime.time(14, 30)
        e.persona.save()
        p = pasos()
        self.assertTrue(p['Datos del vuelo']['listo'])
        self.assertEqual(p['Datos del vuelo']['detalle'],
                         'Regreso HU7926 a PEKIN REPÚBLICA POPULAR DE CHINA · 18/11/2026 14:30 · HAINAN AIRLINES.')
        self.assertTrue(p['Firmante y testigos']['listo'])
        self.assertTrue(p['Formatos']['actual'])  # aún no hay oficios
        self.assertFalse(p['Evidencias']['na'])  # el 05 y el 09 llevan evidencias aunque aún no se creen
        self.assertFalse(p['Evidencias']['actual'])  # opcional: nunca detiene el flujo
        self.assertEqual([x['titulo'] for x in self.client.get(url).context['pasos']],
                         ['Datos del extranjero', 'Datos del vuelo', 'Firmante y testigos', 'Evidencias', 'Formatos',
                          'Revisar e imprimir'])

        oficio = servicio.crear_borradores(e.persona, [e.p02], self.aero)[0]
        p = pasos()
        self.assertTrue(p['Formatos']['listo'])
        self.assertTrue(p['Revisar e imprimir']['actual'])
        self.assertEqual(p['Revisar e imprimir']['detalle'], '0 de 1 impreso(s).')
        servicio.imprimir(oficio, self.aero)
        resp = self.client.get(url)
        self.assertTrue(all(x['listo'] for x in resp.context['pasos'] if not x.get('opcional')))
        self.assertEqual(resp.context['impresos'], 1)

    def test_con_r_el_motivo_de_rechazo_es_obligatorio_en_el_paso_1(self):
        e = Escenario(self.aero)
        url = reverse('oficios:detalle', args=[e.expediente.pk])
        e.persona.sexo = 'M'
        e.persona.save()
        e.expediente.resultado = Expediente.Resultado.RECHAZO
        e.expediente.save()

        resp = self.client.get(url)
        paso1 = resp.context['pasos'][0]
        self.assertFalse(paso1['listo'])
        self.assertTrue(paso1['actual'])  # el flujo arranca en el paso 1
        self.assertIn('motivo de rechazo', paso1['detalle'])
        self.assertIn('11', resp.context['oficios_motivo'])
        self.assertContains(resp, 'Falta elegirlo.')
        self.assertContains(resp, 'se imprime en el oficio 11')

        e.persona.motivo_rechazo = MotivoRechazo.objects.filter(activo=True).first()
        e.persona.save()
        resp = self.client.get(url)
        self.assertTrue(resp.context['pasos'][0]['listo'])
        self.assertNotContains(resp, 'Falta elegirlo.')

        # Sin resultado de rechazo pero el pasajero viene con R del vuelo: también lo pide.
        e.expediente.resultado = Expediente.Resultado.PENDIENTE
        e.expediente.save()
        con_r = registro(self.aero, 'R DEL VUELO', r=True)
        otra = PersonaExpediente.objects.create(expediente=e.expediente, nombre='R DEL VUELO', registro=con_r, orden=2,
                                                documento='X1', nacionalidad='china', sexo='F',
                                                fecha_nacimiento=datetime.date(1990, 1, 1))
        resp = self.client.get(url)
        self.assertIn('R DEL VUELO: falta motivo de rechazo', resp.context['pasos'][0]['detalle'])
        self.assertFalse(next(p for p in resp.context['personas'] if p.pk == e.persona.pk).falta_motivo)
        self.assertTrue(next(p for p in resp.context['personas'] if p.pk == otra.pk).falta_motivo)

    def test_guardar_regresa_al_mismo_paso(self):
        e = Escenario(self.aero)
        resp = self.client.post(reverse('oficios:crear_borradores', args=[e.persona.pk]), {'plantillas': [e.p02.pk]})
        self.assertRedirects(resp, reverse('oficios:detalle', args=[e.expediente.pk]) + f'#paso-5-p{e.persona.pk}',
                             fetch_redirect_response=False)
        resp = self.client.post(reverse('oficios:guardar_firmas', args=[e.expediente.pk]),
                                {'firmante': e.firmante.pk, 'testigo_1': e.testigo_1.pk, 'testigo_2': e.testigo_1.pk,
                                 'resultado': 'RECHAZO'})
        self.assertEqual(resp.context['paso_inicial'], 3)  # con error se queda en el paso 3

    def test_detalle_muestra_fundamento_y_formatos(self):
        e = Escenario(self.aero)
        resp = self.client.get(reverse('oficios:detalle', args=[e.expediente.pk]))
        self.assertContains(resp, 'Fundamento: Artículo 23, fracciones I, II, III y IV')
        self.assertContains(resp, '02. Constancia de uso de traductor electrónico')
        self.assertNotContains(resp, '{#')  # ningún comentario de plantilla se cuela

    def test_personas_a_mano_editar_y_quitar(self):
        e = Escenario(self.aero)
        resp = self.client.post(reverse('oficios:agregar_persona', args=[e.expediente.pk]), {
            'nueva-nombre': 'CAPTURADA A MANO', 'nueva-idioma': 'fr', 'nueva-fecha_nacimiento': '2001-02-03',
            'nueva-sala_entrevista': '1',
        })
        self.assertEqual(resp.status_code, 302)
        nueva = PersonaExpediente.objects.get(nombre='CAPTURADA A MANO')
        self.assertEqual((nueva.idioma, nueva.orden, nueva.registro), ('fr', 2, None))

        prefijo = f'p{nueva.pk}'
        self.client.post(reverse('oficios:editar_persona', args=[nueva.pk]), {
            f'{prefijo}-nombre': 'CORREGIDA', f'{prefijo}-idioma': 'es', f'{prefijo}-nacionalidad': 'francesa',
            f'{prefijo}-sala_entrevista': '2',
        })
        nueva.refresh_from_db()
        self.assertEqual((nueva.nombre, nueva.nacionalidad), ('CORREGIDA', 'francesa'))

        resp = self.client.post(reverse('oficios:editar_persona', args=[nueva.pk]), {f'{prefijo}-nombre': ''})
        self.assertEqual(resp.status_code, 200)  # sin nombre no guarda

        self.client.post(reverse('oficios:quitar_persona', args=[nueva.pk]))
        self.assertFalse(PersonaExpediente.objects.filter(pk=nueva.pk).exists())

    def test_internacion_sin_motivo_de_rechazo(self):
        """Con Internación (y sin R del vuelo) el paso 1 no pide ni muestra el motivo de rechazo; lo que
        tuviera guardado no se toca. Con Rechazo sí sale (y es obligatorio)."""
        e = Escenario(self.aero)
        motivo = MotivoRechazo.objects.filter(activo=True).first() or MotivoRechazo.objects.create(texto='Prueba')
        PersonaExpediente.objects.filter(pk=e.persona.pk).update(motivo_rechazo=motivo)
        p = f'p{e.persona.pk}'
        detalle = reverse('oficios:detalle', args=[e.expediente.pk])

        Expediente.objects.filter(pk=e.expediente.pk).update(resultado=Expediente.Resultado.INTERNACION)
        resp = self.client.get(detalle)
        self.assertNotContains(resp, f'name="{p}-motivo_rechazo"')
        self.assertNotContains(resp, 'name="nueva-motivo_rechazo"')
        resp = self.client.post(reverse('oficios:editar_persona', args=[e.persona.pk]), {
            f'{p}-nombre': e.persona.nombre, f'{p}-idioma': e.persona.idioma, f'{p}-sala_entrevista': '1',
            f'{p}-motivo_rechazo': '',
        })
        self.assertEqual(resp.status_code, 302)
        e.persona.refresh_from_db()
        self.assertEqual(e.persona.motivo_rechazo, motivo)

        Expediente.objects.filter(pk=e.expediente.pk).update(resultado=Expediente.Resultado.RECHAZO)
        self.assertContains(self.client.get(detalle), f'name="{p}-motivo_rechazo"')

    def test_paso_5_botones_en_el_pie(self):
        """Paso 5 · como los pasos 1 a 3: crear borradores va en el pie (form=), uno por formulario."""
        e = Escenario(self.aero)
        otra = PersonaExpediente.objects.create(expediente=e.expediente, nombre='LI PRUEBA', idioma='es', orden=2)
        html = self.client.get(reverse('oficios:detalle', args=[e.expediente.pk])).content.decode()
        for form_id, persona in [('form-formatos-familia', 'familia'), (f'form-formatos-{e.persona.pk}', e.persona.pk),
                                 (f'form-formatos-{otra.pk}', otra.pk)]:
            with self.subTest(form_id=form_id):
                self.assertIn(f'id="{form_id}"', html)
                self.assertIn(f'form="{form_id}" class="ds-btn ds-btn-primary" data-persona="{persona}"', html)

    def test_guardar_y_continuar_regresa_al_paso_pedido(self):
        """Aviso de cambios sin guardar: «Guardar y continuar» manda ir_a; solo se acepta un paso válido
        y solo tras guardar bien."""
        e = Escenario(self.aero)
        p = f'p{e.persona.pk}'
        url = reverse('oficios:editar_persona', args=[e.persona.pk])
        detalle = reverse('oficios:detalle', args=[e.expediente.pk])
        base = {f'{p}-nombre': e.persona.nombre, f'{p}-idioma': e.persona.idioma, f'{p}-sala_entrevista': '1'}
        for ir_a, ancla in [('paso-3', '#paso-3'), (f'paso-5-p{e.persona.pk}', f'#paso-5-p{e.persona.pk}'),
                            ('paso-5-pfamilia', '#paso-5-pfamilia'), ('', f'#paso-1-p{e.persona.pk}'),
                            ('paso-9', f'#paso-1-p{e.persona.pk}'), ('https://otro.sitio/', f'#paso-1-p{e.persona.pk}'),
                            ('paso-3"><script>', f'#paso-1-p{e.persona.pk}')]:
            with self.subTest(ir_a=ir_a):
                resp = self.client.post(url, {**base, 'ir_a': ir_a})
                self.assertRedirects(resp, detalle + ancla, fetch_redirect_response=False)
        # Con errores no se va: se queda en el paso con lo escrito.
        resp = self.client.post(url, {**base, f'{p}-nombre': '', 'ir_a': 'paso-3'})
        self.assertEqual(resp.status_code, 200)

    def test_sala_y_numero_de_acta(self):
        """La sala es número (por omisión la 1) y el acta se arma con el consecutivo relleno a 6 dígitos."""
        e = Escenario(self.aero)
        anio = e.expediente.fecha.year
        p = f'p{e.persona.pk}'
        url = reverse('oficios:editar_persona', args=[e.persona.pk])
        base = {f'{p}-nombre': e.persona.nombre, f'{p}-idioma': e.persona.idioma, f'{p}-sala_entrevista': '3'}

        for escrito, esperado in [('450', f'ORBC/AIMMTJ/AR000450/{anio}'), ('1224', f'ORBC/AIMMTJ/AR001224/{anio}'),
                                  ('999999', f'ORBC/AIMMTJ/AR999999/{anio}'), ('', '')]:
            with self.subTest(escrito=escrito):
                resp = self.client.post(url, {**base, f'{p}-numero_acta': escrito})
                self.assertEqual(resp.status_code, 302)
                e.persona.refresh_from_db()
                self.assertEqual((e.persona.numero_acta, e.persona.sala_entrevista), (esperado, '3'))

        for malo in [(f'{p}-numero_acta', '1000000'), (f'{p}-numero_acta', 'abc'), (f'{p}-sala_entrevista', '0'),
                     (f'{p}-sala_entrevista', 'sala uno'), (f'{p}-sala_entrevista', '')]:
            with self.subTest(malo=malo):
                self.assertEqual(self.client.post(url, {**base, malo[0]: malo[1]}).status_code, 200)  # no guarda

        # Al volver se ve el consecutivo como número y la vista previa del acta.
        self.client.post(url, {**base, f'{p}-numero_acta': '316'})
        resp = self.client.get(reverse('oficios:detalle', args=[e.expediente.pk]))
        self.assertContains(resp, f'name="{p}-numero_acta" value="316"')
        self.assertContains(resp, f'ORBC/AIMMTJ/AR<mark data-acta-numero>000316</mark>/{anio}')

    def test_sala_se_precarga_en_1(self):
        e = Escenario(self.aero)
        PersonaExpediente.objects.filter(pk=e.persona.pk).update(sala_entrevista='')
        resp = self.client.get(reverse('oficios:detalle', args=[e.expediente.pk]))
        self.assertContains(resp, f'name="p{e.persona.pk}-sala_entrevista" value="1"')
        # Con personas, la captura a mano solo sale a pedido («Capturar persona a mano»).
        self.assertNotContains(resp, 'name="nueva-sala_entrevista"')
        resp = self.client.get(reverse('oficios:detalle', args=[e.expediente.pk]) + '?a_mano=1')
        self.assertContains(resp, 'name="nueva-sala_entrevista" value="1"')
        nueva = PersonaExpediente.objects.create(expediente=e.expediente, nombre='SIN SALA')
        self.assertEqual(nueva.sala_entrevista, '1')

    def test_vuelo_de_regreso_solo_con_sr_r(self):
        """Paso 2 · Datos del vuelo: solo SR + R. Vuelo de regreso (HU7925 → HU7926) y aerolínea
        propuestos y editables; el paso 1 ya no los lleva."""
        self.assertEqual(
            [servicio.vuelo_de_regreso(v) for v in ('HU7925', 'hu 7925', 'CA0099', 'HU9999', '', 'XX')],
            ['HU7926', 'HU7926', 'CA0100', '', '', ''],
        )
        # Desde el vuelo: con R se guarda ya precargado; sin R queda vacío.
        con_r = registro(self.aero, 'CON R PRUEBA', r=True)
        con_i = registro(self.aero, 'CON I PRUEBA', pi=True)
        self.assertEqual(servicio.datos_desde_registro(con_r)['vuelo_regreso'], 'HU7926')
        self.assertEqual(servicio.datos_desde_registro(con_i)['vuelo_regreso'], '')

        e = Escenario(self.aero)
        url = reverse('oficios:detalle', args=[e.expediente.pk])
        p, v = f'p{e.persona.pk}', f'v{e.persona.pk}'
        guardar_vuelo = reverse('oficios:guardar_vuelo', args=[e.persona.pk])

        # El paso 1 ya no lleva ni el regreso ni la aerolínea (sí el arribo, la fecha y el origen).
        resp = self.client.get(url)
        for campo in ('vuelo', 'fecha_arribo', 'origen'):
            self.assertContains(resp, f'name="{p}-{campo}"')
        for prefijo in (p, 'nueva'):
            self.assertNotContains(resp, f'name="{prefijo}-vuelo_regreso"')
            self.assertNotContains(resp, f'name="{prefijo}-aerolinea"')

        # SR + I: el paso 2 no aplica y no se puede guardar.
        e.expediente.resultado = Expediente.Resultado.INTERNACION
        e.expediente.save()
        resp = self.client.get(url)
        self.assertTrue(resp.context['pasos'][1]['na'])
        self.assertFalse(resp.context['aplica_vuelo'])
        self.assertNotContains(resp, f'name="{v}-vuelo_regreso"')
        self.assertContains(resp, 'Siguiente: Firmante y testigos')
        self.assertNotContains(resp, 'Siguiente: Datos del vuelo')
        self.client.post(guardar_vuelo, {f'{v}-vuelo_regreso': 'X1', f'{v}-aerolinea': 'X'})
        e.persona.refresh_from_db()
        self.assertEqual((e.persona.vuelo_regreso, e.persona.aerolinea), ('', ''))

        # SR + R: aun sin nada guardado se propone con el vuelo de arribo, y se puede cambiar.
        e.expediente.resultado = Expediente.Resultado.RECHAZO
        e.expediente.save()
        resp = self.client.get(url)
        self.assertTrue(resp.context['aplica_vuelo'])
        self.assertContains(resp, 'Siguiente: Datos del vuelo')
        self.assertContains(resp, f'name="{v}-vuelo_regreso" value="HU7926"')
        self.assertContains(resp, f'name="{v}-aerolinea" value="HAINAN AIRLINES HOLDING CO., LTD"')
        self.assertContains(resp, f'name="{v}-destino" value="PEKIN REPÚBLICA POPULAR DE CHINA"')  # por omisión
        resp = self.client.post(guardar_vuelo, {f'{v}-vuelo_regreso': ' hu 7930 ', f'{v}-aerolinea': ' hainan  airlines holding co.,  ltd ',
                                                f'{v}-destino': ' shanghái,  china '})
        self.assertRedirects(resp, url + f'#paso-2-p{e.persona.pk}', fetch_redirect_response=False)
        e.persona.refresh_from_db()
        self.assertEqual((e.persona.vuelo_regreso, e.persona.aerolinea, e.persona.destino),
                         ('HU 7930', 'HAINAN AIRLINES HOLDING CO., LTD', 'SHANGHÁI, CHINA'))
        resp = self.client.get(url)
        self.assertContains(resp, f'name="{v}-vuelo_regreso" value="HU 7930"')
        self.assertContains(resp, 'Regreso HU 7930')
        self.assertFalse(resp.context['pasos'][1]['listo'])  # faltan fecha y hora de salida

        # Regreso, destino y aerolínea son obligatorios: con error se queda en el paso 2.
        for falta in ('vuelo_regreso', 'destino', 'aerolinea'):
            with self.subTest(falta=falta):
                datos = {f'{v}-vuelo_regreso': 'HU7926', f'{v}-destino': 'PEKÍN, CHINA', f'{v}-aerolinea': 'HAINAN AIRLINES HOLDING CO., LTD'}
                resp = self.client.post(guardar_vuelo, {**datos, f'{v}-{falta}': ''})
                self.assertEqual((resp.status_code, resp.context['paso_inicial']), (200, 2))

        # Fecha y hora del vuelo de salida: se guardan, se ven y van a los oficios; la salida no antes del arribo.
        self.assertContains(self.client.get(url), f'name="{v}-hora_salida"')
        vuelo = {f'{v}-vuelo_regreso': 'HU 7930', f'{v}-aerolinea': 'HAINAN AIRLINES HOLDING CO., LTD', f'{v}-destino': 'SHANGHÁI, CHINA'}
        e.persona.fecha_arribo = datetime.date(2026, 11, 17)
        e.persona.save()
        resp = self.client.post(guardar_vuelo, {**vuelo, f'{v}-fecha_salida': '2026-11-16', f'{v}-hora_salida': '14:30'})
        self.assertContains(resp, 'La salida no puede ser antes del arribo (17/11/2026).')
        self.client.post(guardar_vuelo, {**vuelo, f'{v}-fecha_salida': '2026-11-18', f'{v}-hora_salida': '14:30'})
        e.persona.refresh_from_db()
        self.assertEqual((e.persona.fecha_salida, e.persona.hora_salida),
                         (datetime.date(2026, 11, 18), datetime.time(14, 30)))
        resp = self.client.get(url)
        self.assertContains(resp, f'name="{v}-fecha_salida" value="2026-11-18"')
        self.assertContains(resp, f'name="{v}-hora_salida" value="14:30"')
        self.assertContains(resp, 'Regreso HU 7930 · 18/11/2026 14:30')
        self.assertTrue(resp.context['pasos'][1]['listo'])

        # Corregir el arribo en el paso 1 no pisa lo escrito a mano en el paso 2...
        base = {f'{p}-nombre': e.persona.nombre, f'{p}-idioma': 'es', f'{p}-sala_entrevista': '1'}
        self.client.post(reverse('oficios:editar_persona', args=[e.persona.pk]), {**base, f'{p}-vuelo': 'CA0099'})
        e.persona.refresh_from_db()
        self.assertEqual(e.persona.vuelo_regreso, 'HU 7930')
        # ...pero lo que seguía propuesto sí lo sigue (regreso y aerolínea).
        e.persona.vuelo_regreso = 'CA0100'
        e.persona.save()
        self.client.post(reverse('oficios:editar_persona', args=[e.persona.pk]), {**base, f'{p}-vuelo': 'CA0200'})
        e.persona.refresh_from_db()
        self.assertEqual(e.persona.vuelo_regreso, 'CA0201')

        # Persona a mano en un expediente de rechazo: el paso 2 ya sale propuesto.
        self.client.post(reverse('oficios:agregar_persona', args=[e.expediente.pk]), {
            'nueva-nombre': 'A MANO R', 'nueva-idioma': 'es', 'nueva-sala_entrevista': '1', 'nueva-vuelo': 'HU7925',
        })
        a_mano = PersonaExpediente.objects.get(nombre='A MANO R')
        self.assertEqual((a_mano.vuelo_regreso, a_mano.aerolinea), ('HU7926', 'HAINAN AIRLINES HOLDING CO., LTD'))

        # En los oficios: {{vuelo_regreso}}.
        oficio = OficioInstancia.objects.create(persona=e.persona, plantilla=e.p11)
        contexto = servicio.contexto_para(oficio)
        self.assertEqual((contexto['vuelo_regreso'], contexto['destino'], contexto['fecha_salida'], contexto['hora_salida']),
                         ('CA0201', 'SHANGHÁI, CHINA', '18 de noviembre de 2026', '14:30'))

    def test_fecha_y_hora_de_salida_sugeridas(self):
        """Paso 2: sin fecha/hora guardadas se sugiere mañana a las 07:20 (nunca antes del arribo);
        lo guardado manda."""
        e = Escenario(self.aero)
        e.expediente.resultado = Expediente.Resultado.RECHAZO
        e.expediente.save()
        url = reverse('oficios:detalle', args=[e.expediente.pk])
        v = f'v{e.persona.pk}'
        hoy = datetime.date(2026, 12, 15)
        with mock.patch('apps.oficios.forms.timezone.localdate', return_value=hoy):
            resp = self.client.get(url)
            self.assertContains(resp, f'name="{v}-fecha_salida" value="2026-12-16"')
            self.assertContains(resp, f'name="{v}-hora_salida" value="07:20"')
            self.assertContains(resp, 'Sugerida: mañana.')
            self.assertFalse(resp.context['pasos'][1]['listo'])  # solo sugerido: no se guarda solo

            # Arribo después de mañana: se sugiere el día del arribo para que pase la validación.
            PersonaExpediente.objects.filter(pk=e.persona.pk).update(fecha_arribo=datetime.date(2026, 12, 20))
            self.assertContains(self.client.get(url), f'name="{v}-fecha_salida" value="2026-12-20"')

            # Lo guardado no se sobrescribe con la sugerencia.
            PersonaExpediente.objects.filter(pk=e.persona.pk).update(
                fecha_salida=datetime.date(2026, 12, 22), hora_salida=datetime.time(14, 30))
            resp = self.client.get(url)
            self.assertContains(resp, f'name="{v}-fecha_salida" value="2026-12-22"')
            self.assertContains(resp, f'name="{v}-hora_salida" value="14:30"')
            self.assertNotContains(resp, 'Sugerida:')

    def test_aerolinea_del_catalogo_en_el_paso_2(self):
        """El paso 2 muestra la aerolínea del catálogo (nombre completo) y, si ahí se cambia, se actualiza
        el catálogo para los siguientes vuelos con esa clave. Lo guardado en otras personas no se toca."""
        HOLDING = 'HAINAN AIRLINES HOLDING CO., LTD'
        self.assertEqual(Aerolinea.objects.get(prefijo='HU').nombre, HOLDING)  # cargada por la migración
        e = Escenario(self.aero)
        e.expediente.resultado = Expediente.Resultado.RECHAZO
        e.expediente.save()
        # Guardada antes con el nombre corto: el paso 2 ya le muestra el completo.
        e.persona.aerolinea = 'HAINAN AIRLINES'
        e.persona.save()
        otra = PersonaExpediente.objects.create(expediente=e.expediente, nombre='OTRA', vuelo='HU7925', orden=2,
                                                aerolinea='HAINAN AIRLINES')
        url = reverse('oficios:detalle', args=[e.expediente.pk])
        v = f'v{e.persona.pk}'
        guardar = reverse('oficios:guardar_vuelo', args=[e.persona.pk])
        datos = {f'{v}-vuelo_regreso': 'HU7926', f'{v}-destino': 'PEKÍN, CHINA'}

        resp = self.client.get(url)
        self.assertContains(resp, f'name="{v}-aerolinea" value="{HOLDING}"')
        self.assertContains(resp, 'Si la cambias, así saldrá también en los siguientes vuelos HU.')
        self.assertNotContains(resp, 'por_omision')

        # Guardar sin cambiarla: la persona queda con el nombre completo y el catálogo igual.
        self.client.post(guardar, {**datos, f'{v}-aerolinea': HOLDING})
        e.persona.refresh_from_db()
        self.assertEqual(e.persona.aerolinea, HOLDING)
        self.assertEqual(Aerolinea.objects.get(prefijo='HU').nombre, HOLDING)

        # Cambiarla: se actualiza el catálogo; la otra persona conserva lo que tenía guardado.
        self.client.post(guardar, {**datos, f'{v}-aerolinea': 'hainan airlines co'})
        self.assertEqual(Aerolinea.objects.get(prefijo='HU').nombre, 'HAINAN AIRLINES CO')
        self.assertEqual(servicio.aerolinea_de_vuelo('HU1234'), 'HAINAN AIRLINES CO')
        otra.refresh_from_db()
        self.assertEqual(otra.aerolinea, 'HAINAN AIRLINES')

        # Clave nueva: se agrega al catálogo.
        e.persona.vuelo = 'ZZ100'
        e.persona.save()
        self.client.post(guardar, {**datos, f'{v}-aerolinea': 'zeta air'})
        self.assertEqual(Aerolinea.objects.get(prefijo='ZZ').nombre, 'ZETA AIR')

        # Sin vuelo de arribo no hay clave: solo se guarda en la persona.
        otra.delete()  # también es HU: su ayuda saldría en la página
        e.persona.vuelo = ''
        e.persona.save()
        self.assertNotContains(self.client.get(url), 'así saldrá también')
        self.client.post(guardar, {**datos, f'{v}-aerolinea': 'otra aerolinea'})
        e.persona.refresh_from_db()
        self.assertEqual(e.persona.aerolinea, 'OTRA AEROLINEA')
        self.assertFalse(Aerolinea.objects.filter(nombre='OTRA AEROLINEA').exists())

    def test_crear_borradores(self):
        e = Escenario(self.aero)
        url = reverse('oficios:crear_borradores', args=[e.persona.pk])
        self.client.post(url, {'plantillas': [e.p02.pk, e.p11.pk]})
        self.assertEqual(sorted(e.persona.oficios.values_list('plantilla__numero', flat=True)), [2, 11])
        e.p02.activo = False
        e.p02.save()
        e.persona.oficios.all().delete()
        self.client.post(url, {'plantillas': [e.p02.pk]})  # inactiva: no se crea
        self.assertFalse(e.persona.oficios.exists())


class OficioVistasTests(MediaTemporalMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.aero, _ = usuarios()
        self.client.force_login(self.aero)
        self.e = Escenario(self.aero)
        [self.oficio] = servicio.crear_borradores(self.e.persona, [self.e.p02], self.aero)
        self.url = reverse('oficios:oficio', args=[self.oficio.pk])

    def test_pantalla_del_editor(self):
        resp = self.client.get(self.url)
        self.assertContains(resp, 'oficios/vendor/quill/quill.js')
        self.assertContains(resp, 'id="contenido-inicial"')
        self.assertContains(resp, '{{firmante_fundamento}}')  # panel de variables
        self.assertContains(resp, 'Marcar como impreso')

    def test_guardar(self):
        resp = self.client.post(self.url, {
            'contenido_html': '<p>Texto <strong>nuevo</strong> {{extranjero_nombre}}</p><script>x</script>',
            'fecha_oficio': '2026-11-20', 'testigo_1': '', 'testigo_2': self.e.firmante.pk,
        })
        self.assertRedirects(resp, self.url, fetch_redirect_response=False)
        self.oficio.refresh_from_db()
        self.assertEqual(self.oficio.contenido_html, '<p>Texto <strong>nuevo</strong> {{extranjero_nombre}}</p>')
        self.assertEqual(str(self.oficio.fecha_oficio), '2026-11-20')
        self.assertEqual(self.oficio.testigo_2, self.e.firmante)

    def test_testigo_del_oficio_solo_firmante_habitual(self):
        comun = empleado(21, 'NO', 'HABITUAL', plaza='AGENTE FEDERAL DE MIGRACIÓN')
        resp = self.client.post(self.url, {
            'contenido_html': '<p>Texto</p>', 'fecha_oficio': '2026-11-20', 'testigo_1': comun.pk, 'testigo_2': '',
        })
        self.assertContains(resp, 'solo se pueden elegir empleados marcados como firmante habitual')
        self.oficio.refresh_from_db()
        self.assertIsNone(self.oficio.testigo_1)

    def test_imprimir_reabrir_y_descargas(self):
        resp = self.client.post(reverse('oficios:oficio_imprimir', args=[self.oficio.pk]), follow=True)
        self.assertContains(resp, 'congelado tal como se imprimió')
        self.assertContains(resp, 'Reabrir como borrador')
        self.assertContains(resp, 'data-solo-lectura="1"')

        # Congelado: un POST de guardado no cambia nada.
        self.client.post(self.url, {'contenido_html': '<p>otro</p>', 'fecha_oficio': '2026-11-20'})
        self.oficio.refresh_from_db()
        self.assertNotEqual(self.oficio.contenido_html, '<p>otro</p>')

        resp = self.client.get(reverse('oficios:oficio_docx', args=[self.oficio.pk]))
        self.assertEqual(resp['Content-Type'], DOCX)
        self.assertIn('attachment; filename="VJ-', resp['Content-Disposition'])

        with mock.patch('apps.oficios.views.docx_a_pdf', return_value=b'%PDF-1.7'):
            resp = self.client.get(reverse('oficios:oficio_pdf', args=[self.oficio.pk]), {'inline': '1'})
        self.assertEqual((resp['Content-Type'], resp.content), ('application/pdf', b'%PDF-1.7'))
        self.assertTrue(resp['Content-Disposition'].startswith('inline;'))
        self.assertEqual(resp.headers.get('X-Frame-Options'), 'SAMEORIGIN')

        self.client.post(reverse('oficios:oficio_reabrir', args=[self.oficio.pk]), {'motivo': 'Corregir sala'})
        self.oficio.refresh_from_db()
        self.assertTrue(self.oficio.editable)

    def test_imprimir_con_errores_avisa(self):
        self.e.expediente.firmante = None
        self.e.expediente.save()
        resp = self.client.post(reverse('oficios:oficio_imprimir', args=[self.oficio.pk]), follow=True)
        self.assertContains(resp, 'Falta el firmante del expediente.')
        self.oficio.refresh_from_db()
        self.assertTrue(self.oficio.editable)

    def test_pdf_sin_libreoffice_regresa_al_oficio(self):
        with mock.patch('apps.oficios.views.docx_a_pdf', return_value=None):
            resp = self.client.get(reverse('oficios:oficio_pdf', args=[self.oficio.pk]), follow=True)
        self.assertContains(resp, 'No se pudo generar el PDF')

    @override_settings(X_FRAME_OPTIONS='DENY')
    def test_vista_previa_embebible_con_deny_global(self):
        url = reverse('oficios:oficio_pdf', args=[self.oficio.pk])
        with mock.patch('apps.oficios.views.docx_a_pdf', return_value=b'%PDF-1.7'):
            resp = self.client.get(url, {'inline': '1'})
        self.assertEqual(resp.headers.get('X-Frame-Options'), 'SAMEORIGIN')

    def test_vista_previa_sin_libreoffice_avisa_en_el_iframe(self):
        with mock.patch('apps.oficios.views.docx_a_pdf', return_value=None):
            resp = self.client.get(reverse('oficios:oficio_pdf', args=[self.oficio.pk]), {'inline': '1'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'No se pudo generar la vista previa en PDF')
        self.assertEqual(resp.headers.get('X-Frame-Options'), 'SAMEORIGIN')

    def test_eliminar_solo_borradores(self):
        servicio.imprimir(self.oficio, self.aero)
        self.client.post(reverse('oficios:oficio_eliminar', args=[self.oficio.pk]))
        self.assertTrue(OficioInstancia.objects.filter(pk=self.oficio.pk).exists())
        servicio.reabrir(self.oficio, self.aero, 'x')
        self.client.post(reverse('oficios:oficio_eliminar', args=[self.oficio.pk]))
        self.assertFalse(OficioInstancia.objects.filter(pk=self.oficio.pk).exists())

    def test_no_se_quita_persona_con_impresos(self):
        servicio.imprimir(self.oficio, self.aero)
        resp = self.client.post(reverse('oficios:quitar_persona', args=[self.e.persona.pk]), follow=True)
        self.assertContains(resp, 'ya tiene oficios impresos')
        self.assertTrue(PersonaExpediente.objects.filter(pk=self.e.persona.pk).exists())

    def test_editar_plantilla(self):
        plantilla = PlantillaOficio.objects.get(numero=11)
        url = reverse('oficios:plantilla_editar', args=[plantilla.pk])
        self.assertContains(self.client.get(url), 'Guardar plantilla')
        self.client.post(url, {
            'nombre': plantilla.nombre, 'titulo': 'TÍTULO NUEVO', 'bloque_firmas': 'NOTIFICACION', 'tamano_letra_pt': '10',
            'copias': '3', 'lleva_fecha': 'on', 'activo': 'on', 'contenido_html': '<p onclick="x">Base {{vuelo}}</p>',
        })
        plantilla.refresh_from_db()
        self.assertEqual((plantilla.titulo, plantilla.contenido_html, plantilla.modificado_por),
                         ('TÍTULO NUEVO', '<p>Base {{vuelo}}</p>', self.aero))
        self.assertEqual(plantilla.copias, 3)



class EliminarExpedienteTests(MediaTemporalMixin, TestCase):
    """Borrar desde la lista un expediente creado por error, escribiendo el nombre del extranjero."""

    def setUp(self):
        super().setUp()
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.aero, self.general = usuarios()
        self.client.force_login(self.aero)
        self.e = Escenario(self.aero)
        [self.oficio] = servicio.crear_borradores(self.e.persona, [self.e.p02], self.aero)
        self.evidencia = Evidencia.objects.create(
            persona=self.e.persona, plantilla=self.e.p02, foto=SimpleUploadedFile('f.png', b'png'),
        )
        self.url = reverse('oficios:eliminar', args=[self.e.expediente.pk])

    def test_lista_muestra_el_boton_con_el_nombre_a_confirmar(self):
        resp = self.client.get(reverse('oficios:lista'))
        self.assertContains(resp, f'data-url="{self.url}"')
        self.assertContains(resp, 'data-confirmar="WANG PRUEBA"')
        self.assertContains(resp, 'id="modal-eliminar-expediente"')
        # Toda la fila abre el expediente, no solo el folio.
        detalle = reverse('oficios:detalle', args=[self.e.expediente.pk])
        self.assertContains(resp, f'class="fila-expediente" data-href="{detalle}"')

    def test_solo_post_y_solo_flujo_principal(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.force_login(self.general)
        self.client.post(self.url, {'confirmacion': 'WANG PRUEBA'})
        self.assertTrue(Expediente.objects.filter(pk=self.e.expediente.pk).exists())

    def test_nombre_equivocado_no_borra(self):
        for escrito in ['', 'WANG', 'OTRA PERSONA', self.e.expediente.folio]:
            with self.subTest(escrito=escrito):
                resp = self.client.post(self.url, {'confirmacion': escrito}, follow=True)
                self.assertContains(resp, 'no coincide')
                self.assertTrue(Expediente.objects.filter(pk=self.e.expediente.pk).exists())

    def test_borra_en_cascada_con_las_fotos(self):
        ruta = self.evidencia.foto.path
        self.assertTrue(os.path.exists(ruta))
        resp = self.client.post(self.url, {'confirmacion': '  wang   prueba '}, follow=True)  # sin mayúsculas
        self.assertRedirects(resp, reverse('oficios:lista'))
        self.assertContains(resp, '(WANG PRUEBA) eliminado')  # el folio sale escapado en el JSON de los toasts
        self.assertFalse(Expediente.objects.filter(pk=self.e.expediente.pk).exists())
        self.assertFalse(PersonaExpediente.objects.filter(pk=self.e.persona.pk).exists())
        self.assertFalse(OficioInstancia.objects.filter(pk=self.oficio.pk).exists())
        self.assertFalse(Evidencia.objects.filter(pk=self.evidencia.pk).exists())
        self.assertFalse(os.path.exists(ruta))

    def test_sin_personas_se_confirma_con_el_folio(self):
        vacio = Expediente.objects.create(creado_por=self.aero)
        self.client.post(reverse('oficios:eliminar', args=[vacio.pk]), {'confirmacion': vacio.folio})
        self.assertFalse(Expediente.objects.filter(pk=vacio.pk).exists())

    def test_con_oficios_impresos_no_se_borra(self):
        servicio.imprimir(self.oficio, self.aero)
        resp = self.client.get(reverse('oficios:lista'))
        self.assertNotContains(resp, f'data-url="{self.url}"')  # botón deshabilitado
        resp = self.client.post(self.url, {'confirmacion': 'WANG PRUEBA'}, follow=True)
        self.assertContains(resp, 'tiene oficios impresos')
        self.assertTrue(Expediente.objects.filter(pk=self.e.expediente.pk).exists())


@skipUnless(shutil.which(getattr(settings, 'SOFFICE_BIN', 'soffice')), 'LibreOffice no está instalado')
class PdfRealTests(TestCase):
    """Conversión real con LibreOffice (se salta donde no esté instalado)."""

    def test_pdf_de_un_oficio(self):
        from ..services.docx_oficio import pieza_de, render_docx
        from ..services.pdf import docx_a_pdf
        e = Escenario()
        oficio = OficioInstancia.objects.create(persona=e.persona, plantilla=e.p02, contenido_html=e.p02.contenido_html)
        pdf = docx_a_pdf(render_docx([pieza_de(oficio)]))
        self.assertIsNotNone(pdf)
        self.assertTrue(pdf.startswith(b'%PDF'))


class MotivoRechazoMenuTests(TestCase):
    """El menú del motivo solo dice el supuesto: con la cita legal completa el menú nativo salía
    más ancho que el select y en Firefox sobre Wayland se cerraba con el mismo clic que lo abría."""

    def test_resumen_y_fundamento(self):
        m = MotivoRechazo(texto='Falta de visa válida y vigente (art. 37, fr. I, inc. b), Ley de Migración; '
                                'art. 60, fr. I, Reglamento).')
        self.assertEqual(m.resumen, 'Falta de visa válida y vigente')
        self.assertEqual(m.fundamento, 'art. 37, fr. I, inc. b), Ley de Migración; art. 60, fr. I, Reglamento')
        sin = MotivoRechazo(texto='Otro supuesto')
        self.assertEqual((sin.resumen, sin.fundamento), ('Otro supuesto', ''))

    def test_opciones_cortas_con_fundamento_abajo(self):
        from ..forms import PersonaForm
        m = MotivoRechazo.objects.create(texto='Supuesto de prueba (art. 43, fr. IV, Ley de Migración).', orden=99)
        form = PersonaForm(initial={'motivo_rechazo': m.pk})
        html = str(form['motivo_rechazo'])
        self.assertIn('>Supuesto de prueba</option>', html)
        self.assertIn('data-fundamento="art. 43, fr. IV, Ley de Migración"', html)
        self.assertIn('title="Supuesto de prueba (art. 43, fr. IV, Ley de Migración)."', html)
        self.assertEqual(form.fundamento_motivo(), 'art. 43, fr. IV, Ley de Migración')
        self.assertEqual(PersonaForm().fundamento_motivo(), '')
