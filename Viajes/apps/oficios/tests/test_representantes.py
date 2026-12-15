from django.test import TestCase
from django.urls import reverse

from ..models import Expediente, OficioInstancia, RepresentanteAerolinea
from ..services import expedientes as servicio
from .utils import Escenario, usuarios


class RepresentanteAerolineaModeloTests(TestCase):

    def test_valores_por_omision_y_normalizacion(self):
        r = RepresentanteAerolinea.objects.create(nombre='  juan   pérez lópez ')
        self.assertEqual(r.nombre, 'JUAN PÉREZ LÓPEZ')
        self.assertEqual(r.tia, '2615987')
        self.assertEqual(r.cargo, 'REPRESENTANTE LEGAL')
        self.assertTrue(r.activo)

    def test_activos_primero(self):
        RepresentanteAerolinea.objects.create(nombre='ANA', activo=False)
        RepresentanteAerolinea.objects.create(nombre='BETO')
        self.assertEqual([r.nombre for r in RepresentanteAerolinea.objects.all()], ['BETO', 'ANA'])


class RepresentanteVistasTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.aero, cls.general = usuarios()

    def test_solo_flujo_principal(self):
        r = RepresentanteAerolinea.objects.create(nombre='ANA')
        urls = [reverse('oficios:representantes'), reverse('oficios:representante_editar', args=[r.pk])]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.general)
        for url in urls:
            with self.subTest(url=url, rol='general'):
                self.assertRedirects(self.client.get(url), reverse('directorio:listado'), fetch_redirect_response=False)

    def test_alta_con_valores_por_omision(self):
        self.client.force_login(self.aero)
        resp = self.client.get(reverse('oficios:representantes'))
        self.assertContains(resp, 'value="2615987"')
        self.assertContains(resp, 'value="REPRESENTANTE LEGAL"')
        resp = self.client.post(reverse('oficios:representantes'), {
            'nombre': 'maría gómez', 'tia': '2615987', 'cargo': 'REPRESENTANTE LEGAL', 'activo': 'on',
        })
        self.assertRedirects(resp, reverse('oficios:representantes'))
        r = RepresentanteAerolinea.objects.get()
        self.assertEqual((r.nombre, r.tia, r.cargo, r.activo), ('MARÍA GÓMEZ', '2615987', 'REPRESENTANTE LEGAL', True))
        self.assertContains(self.client.get(reverse('oficios:representantes')), 'MARÍA GÓMEZ')

    def test_alta_sin_nombre_no_guarda(self):
        self.client.force_login(self.aero)
        resp = self.client.post(reverse('oficios:representantes'), {'nombre': '', 'tia': '1', 'cargo': 'X'})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(RepresentanteAerolinea.objects.exists())

    def test_editar_y_desactivar(self):
        r = RepresentanteAerolinea.objects.create(nombre='ANA')
        self.client.force_login(self.aero)
        url = reverse('oficios:representante_editar', args=[r.pk])
        self.assertContains(self.client.get(url), 'ANA')
        resp = self.client.post(url, {'nombre': 'ANA RUIZ', 'tia': '999', 'cargo': 'supervisora'})
        self.assertRedirects(resp, reverse('oficios:representantes'))
        r.refresh_from_db()
        self.assertEqual((r.nombre, r.tia, r.cargo, r.activo), ('ANA RUIZ', '999', 'SUPERVISORA', False))

    def test_activar_y_desactivar_desde_el_listado(self):
        r = RepresentanteAerolinea.objects.create(nombre='ANA')
        url = reverse('oficios:representante_activo', args=[r.pk])
        self.client.force_login(self.aero)
        self.assertEqual(self.client.get(url).status_code, 405)  # solo POST
        self.assertRedirects(self.client.post(url), reverse('oficios:representantes'))
        r.refresh_from_db()
        self.assertFalse(r.activo)
        self.client.post(url)
        r.refresh_from_db()
        self.assertTrue(r.activo)

    def test_eliminar_sin_uso(self):
        r = RepresentanteAerolinea.objects.create(nombre='ANA')
        url = reverse('oficios:representante_eliminar', args=[r.pk])
        self.client.force_login(self.aero)
        self.assertContains(self.client.get(reverse('oficios:representantes')), url)
        self.assertEqual(self.client.get(url).status_code, 405)  # solo POST
        self.assertRedirects(self.client.post(url), reverse('oficios:representantes'))
        self.assertFalse(RepresentanteAerolinea.objects.exists())

    def test_no_se_elimina_si_esta_asignado(self):
        e = Escenario(self.aero)
        r = RepresentanteAerolinea.objects.create(nombre='ANA')
        e.persona.representante = r
        e.persona.save()
        url = reverse('oficios:representante_eliminar', args=[r.pk])
        self.client.force_login(self.aero)
        self.assertNotContains(self.client.get(reverse('oficios:representantes')), url)  # botón deshabilitado
        self.assertContains(self.client.get(reverse('oficios:representante_editar', args=[r.pk])), 'no se puede eliminar')
        resp = self.client.post(url, follow=True)
        self.assertContains(resp, 'márcalo como inactivo')
        self.assertTrue(RepresentanteAerolinea.objects.filter(pk=r.pk).exists())

    def test_acciones_solo_flujo_principal(self):
        r = RepresentanteAerolinea.objects.create(nombre='ANA')
        self.client.force_login(self.general)
        for nombre in ('oficios:representante_activo', 'oficios:representante_eliminar'):
            with self.subTest(url=nombre):
                self.client.post(reverse(nombre, args=[r.pk]))
        r.refresh_from_db()
        self.assertTrue(r.activo)

    def test_boton_en_lista_de_oficios(self):
        self.client.force_login(self.aero)
        self.assertContains(self.client.get(reverse('oficios:lista')), reverse('oficios:representantes'))


class RepresentanteEnPaso2Tests(TestCase):
    """Paso 2 · Datos del vuelo (SR + R): el representante se elige con un buscador como el de empleados."""

    @classmethod
    def setUpTestData(cls):
        cls.aero, cls.general = usuarios()
        cls.ana = RepresentanteAerolinea.objects.create(nombre='ANA RUIZ', tia='111')
        cls.beto = RepresentanteAerolinea.objects.create(nombre='BETO LUNA', cargo='SUPERVISOR')
        cls.inactivo = RepresentanteAerolinea.objects.create(nombre='CARLOS VIEJO', activo=False)

    def setUp(self):
        self.client.force_login(self.aero)

    def test_buscar_solo_activos_por_nombre_tia_o_cargo(self):
        url = reverse('oficios:buscar_representantes')

        def nombres(q):
            return [r['texto'] for r in self.client.get(url, {'q': q}).json()['resultados']]

        self.assertEqual(nombres(''), ['ANA RUIZ', 'BETO LUNA'])  # sin texto: todos los activos
        self.assertEqual(nombres('ana'), ['ANA RUIZ'])
        self.assertEqual(nombres('111'), ['ANA RUIZ'])
        self.assertEqual(nombres('supervisor'), ['BETO LUNA'])
        self.assertEqual(nombres('carlos'), [])  # inactivo
        primero = self.client.get(url, {'q': 'ana'}).json()['resultados'][0]
        self.assertEqual((primero['id'], primero['detalle']), (self.ana.pk, 'TIA 111 · REPRESENTANTE LEGAL'))

        self.client.force_login(self.general)
        self.assertEqual(self.client.get(url).status_code, 302)  # solo flujo principal

    def test_elegir_en_el_paso_2(self):
        e = Escenario(self.aero)
        e.expediente.resultado = Expediente.Resultado.RECHAZO
        e.expediente.save()
        detalle = reverse('oficios:detalle', args=[e.expediente.pk])
        guardar = reverse('oficios:guardar_vuelo', args=[e.persona.pk])
        v = f'v{e.persona.pk}'
        base = {f'{v}-vuelo_regreso': 'HU7926', f'{v}-aerolinea': 'HAINAN AIRLINES', f'{v}-destino': 'PEKÍN, CHINA'}

        resp = self.client.get(detalle)
        self.assertContains(resp, 'data-auto-buscar')
        self.assertContains(resp, reverse('oficios:buscar_representantes'))
        self.assertContains(resp, f'name="{v}-representante"')

        self.client.post(guardar, {**base, f'{v}-representante': self.ana.pk})
        e.persona.refresh_from_db()
        self.assertEqual(e.persona.representante, self.ana)
        resp = self.client.get(detalle)
        self.assertContains(resp, 'value="ANA RUIZ"')
        self.assertContains(resp, 'TIA 111 · REPRESENTANTE LEGAL')

        # Uno inactivo no se puede elegir...
        resp = self.client.post(guardar, {**base, f'{v}-representante': self.inactivo.pk})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'elige uno activo de la lista')
        # ...pero el que ya tenía se conserva aunque lo marquen inactivo.
        RepresentanteAerolinea.objects.filter(pk=self.ana.pk).update(activo=False)
        resp = self.client.post(guardar, {**base, f'{v}-representante': self.ana.pk})
        self.assertEqual(resp.status_code, 302)

        # En los oficios.
        oficio = OficioInstancia.objects.create(persona=e.persona, plantilla=e.p11)
        contexto = servicio.contexto_para(oficio)
        self.assertEqual((contexto['representante_nombre'], contexto['representante_tia'], contexto['representante_cargo']),
                         ('ANA RUIZ', '111', 'REPRESENTANTE LEGAL'))

        # Borrar el texto lo quita (es opcional).
        self.client.post(guardar, {**base, f'{v}-representante': ''})
        e.persona.refresh_from_db()
        self.assertIsNone(e.persona.representante)
        self.assertEqual(servicio.contexto_para(oficio)['representante_nombre'], '')
