from datetime import time, timedelta

from django import forms
from django.db.models import Q
from django.utils import timezone

from apps.empleados.models import Empleado

from .actas import DIGITOS_ACTA, MAXIMO_ACTA, PREFIJO_ACTA, consecutivo_de_acta, formatear_acta, numero_relleno
from .catalogos import aerolinea_de_vuelo, guardar_aerolinea_por_omision, prefijo_de_vuelo, vuelo_de_regreso
from .models import (
    Evidencia,
    Expediente,
    MotivoRechazo,
    OficioInstancia,
    PersonaExpediente,
    PlantillaOficio,
    PlantillaOficioIdioma,
    RepresentanteAerolinea,
)
from .services.expedientes import es_sr_r


def _con_clases(form):
    """Clases del sistema de diseño en todos los widgets visibles."""
    for campo in form.fields.values():
        widget = campo.widget
        if isinstance(widget, (forms.HiddenInput, forms.CheckboxInput)):
            continue
        clase = 'ds-select' if isinstance(widget, forms.Select) else 'ds-input'
        widget.attrs.setdefault('class', clase)


HORA_SALIDA_POR_OMISION = time(7, 20)


class FechaInput(forms.DateInput):
    input_type = 'date'

    def __init__(self, **kwargs):
        super().__init__(format='%Y-%m-%d', **kwargs)


def _empleado_field(etiqueta):
    """Firmante o testigo: solo empleados activos marcados como firmante habitual."""
    return forms.ModelChoiceField(
        queryset=Empleado.objects.filter(activo=True, firmante_habitual=True), required=False,
        widget=forms.HiddenInput, label=etiqueta,
        error_messages={
            'invalid_choice': f'{etiqueta}: solo se pueden elegir empleados marcados como firmante habitual.',
        },
    )


class BusquedaRegistrosForm(forms.Form):
    q = forms.CharField(label='Nombre o documento', required=False)
    vuelo = forms.CharField(label='Vuelo', required=False)
    fecha = forms.DateField(label='Fecha del vuelo', required=False, widget=FechaInput())
    solo_marcados = forms.BooleanField(label='Solo SR con R o I', required=False, initial=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _con_clases(self)


class FirmasForm(forms.ModelForm):
    firmante = _empleado_field('Firmante')
    testigo_1 = _empleado_field('Testigo 1')
    testigo_2 = _empleado_field('Testigo 2')

    class Meta:
        model = Expediente
        fields = ['resultado', 'firmante', 'testigo_1', 'testigo_2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _con_clases(self)

    def clean(self):
        datos = super().clean()
        personas = [datos.get('firmante'), datos.get('testigo_1'), datos.get('testigo_2')]
        elegidos = [p.pk for p in personas if p]
        if len(elegidos) != len(set(elegidos)):
            raise forms.ValidationError('El firmante y los testigos deben ser personas distintas.')
        return datos


def _solo_digitos(maximo_digitos):
    """Input numérico entero: teclado numérico en móvil y, con JS, sin «e», signos ni decimales."""
    return forms.NumberInput(attrs={
        'step': 1, 'inputmode': 'numeric', 'data-solo-digitos': maximo_digitos,
    })


class MotivoSelect(forms.Select):
    """Menú del motivo de rechazo: cada opción dice solo el supuesto («Falta de visa válida y vigente»);
    el texto completo va en title y el fundamento en data-fundamento (numero_acta.js lo pinta abajo).
    Con el texto completo el menú nativo salía más ancho que el select y en Firefox sobre Wayland
    se reacomodaba bajo el puntero: el mismo clic que lo abría lo cerraba."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        motivo = getattr(value, 'instance', None)
        if motivo is not None:
            opcion['attrs']['title'] = motivo.texto
            opcion['attrs']['data-fundamento'] = motivo.fundamento
        return opcion


class PersonaForm(forms.ModelForm):
    # Para todos los expedientes (SR + I y R). En el modelo siguen siendo texto: la sala se guarda
    # como «1» y el acta completa (ORBC/AIMMTJ/AR000450/2026), que es lo que imprimen los oficios.
    sala_entrevista = forms.IntegerField(
        label='Sala de entrevista', min_value=1, max_value=999, initial=1, widget=_solo_digitos(3),
    )
    numero_acta = forms.IntegerField(
        label='Número de acta', required=False, min_value=1, max_value=MAXIMO_ACTA,
        widget=_solo_digitos(DIGITOS_ACTA),
        error_messages={'max_value': f'El número de acta llega hasta {MAXIMO_ACTA} ({DIGITOS_ACTA} dígitos).'},
    )

    class Meta:
        model = PersonaExpediente
        # El vuelo de regreso y la aerolínea van aparte, en el paso 2 (VueloForm, solo SR + R).
        fields = ['nombre', 'nacionalidad', 'fecha_nacimiento', 'documento', 'sexo', 'idioma',
                  'vuelo', 'fecha_arribo', 'origen', 'sala_entrevista', 'numero_acta', 'motivo_rechazo']
        widgets = {'fecha_nacimiento': FechaInput(), 'fecha_arribo': FechaInput(),
                   'motivo_rechazo': MotivoSelect()}
        labels = {'vuelo': 'Vuelo de arribo'}

    def __init__(self, *args, expediente=None, **kwargs):
        super().__init__(*args, **kwargs)
        motivo = self.fields['motivo_rechazo']
        motivo.queryset = MotivoRechazo.objects.filter(activo=True)
        motivo.empty_label = '— Sin motivo —'
        motivo.label_from_instance = lambda m: m.resumen
        if expediente is None and self.instance.expediente_id:
            expediente = self.instance.expediente
        # Internación: no hay motivo de rechazo que capturar (salvo que el pasajero traiga R del vuelo:
        # ahí sigue siendo obligatorio). Sin el campo, lo que ya tuviera guardado no se toca.
        if (expediente and expediente.resultado == Expediente.Resultado.INTERNACION
                and not es_sr_r(expediente, self.instance if self.instance.pk else None)):
            del self.fields['motivo_rechazo']
        # El año del acta es el del expediente (el de hoy para una persona aún sin expediente).
        self.anio_acta = (expediente.fecha if expediente else timezone.localdate()).year
        # Lo guardado es texto: se muestra como número (sala vacía o no numérica → 1).
        sala = str(self.initial.get('sala_entrevista') or '').strip()
        self.initial['sala_entrevista'] = int(sala) if sala.isdigit() and int(sala) >= 1 else 1
        self.initial['numero_acta'] = consecutivo_de_acta(self.initial.get('numero_acta'))
        acta = self.fields['numero_acta'].widget.attrs
        acta.update({'data-acta-prefijo': PREFIJO_ACTA, 'data-acta-anio': self.anio_acta,
                     'aria-describedby': f'{self["numero_acta"].auto_id}-vista'})
        _con_clases(self)

    # Paso 1: dos grupos lado a lado (2 columnas cada uno) para que todo quepa sin scroll en 1366×768.
    GRUPOS = (
        ('Persona', ('nombre', 'nacionalidad', 'fecha_nacimiento', 'documento', 'sexo', 'idioma')),
        ('Llegada y entrevista', ('vuelo', 'fecha_arribo', 'origen', 'sala_entrevista', 'numero_acta')),
    )

    @property
    def grupos(self):
        return [(titulo, [self[n] for n in nombres if n in self.fields]) for titulo, nombres in self.GRUPOS]

    def clean_sala_entrevista(self):
        return str(self.cleaned_data['sala_entrevista'])

    def clean_numero_acta(self):
        numero = self.cleaned_data.get('numero_acta')
        return formatear_acta(numero, self.anio_acta) if numero else ''

    def fundamento_motivo(self):
        """Fundamento legal del motivo elegido ahora ('' sin motivo): va bajo el menú."""
        if 'motivo_rechazo' not in self.fields:
            return ''
        pk = str(self['motivo_rechazo'].value() or '')
        if not pk.isdigit():
            return ''
        motivo = self.fields['motivo_rechazo'].queryset.filter(pk=pk).first()
        return motivo.fundamento if motivo else ''

    def acta_vista(self):
        """Cómo saldrá el acta en el oficio con lo escrito ahora: {prefijo, numero, anio}."""
        valor = str(self['numero_acta'].value() or '').strip()
        numero = int(valor) if valor.isdigit() and int(valor) <= MAXIMO_ACTA else 0
        return {'prefijo': PREFIJO_ACTA, 'numero': numero_relleno(numero), 'anio': self.anio_acta,
                'vacio': not numero}


def _mayusculas(texto):
    return ' '.join((texto or '').split()).upper()


class VueloForm(forms.ModelForm):
    """Paso 2 · Datos del vuelo: solo para SR + R (el extranjero regresa en avión).
    Lo vacío se propone con el vuelo de arribo del paso 1 (HU7925 → HU7926 y HAINAN AIRLINES HOLDING CO., LTD);
    siempre se puede cambiar. El representante se elige con el buscador
    (oficios/_representante_auto.html → input oculto).

    Aerolínea: sale el nombre del catálogo para la clave del vuelo de arribo (HU7925 → HU) y, si se
    cambia aquí, se actualiza el catálogo para los siguientes vuelos con esa clave. Sin casilla:
    petición del usuario (14/12/2026). Lo guardado en otras personas no se toca."""

    representante = forms.ModelChoiceField(
        queryset=RepresentanteAerolinea.objects.none(), required=False, widget=forms.HiddenInput,
        label='Representante de la aerolínea',
        error_messages={'invalid_choice': 'Representante: elige uno activo de la lista.'},
    )

    class Meta:
        model = PersonaExpediente
        fields = ['vuelo_regreso', 'destino', 'fecha_salida', 'hora_salida', 'aerolinea', 'representante']
        labels = {'aerolinea': 'Aerolínea', 'fecha_salida': 'Fecha vuelo salida', 'hora_salida': 'Hora vuelo salida'}
        widgets = {'fecha_salida': FechaInput(), 'hora_salida': forms.TimeInput(format='%H:%M', attrs={'type': 'time'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo activos; el que ya tenía se conserva aunque después se haya marcado inactivo.
        self.fields['representante'].queryset = RepresentanteAerolinea.objects.filter(
            Q(activo=True) | Q(pk=self.instance.representante_id))
        arribo = self.instance.vuelo
        if not self.initial.get('vuelo_regreso'):
            self.initial['vuelo_regreso'] = vuelo_de_regreso(arribo)
        # Sin fecha/hora guardadas se sugiere mañana a las 7:20 (petición del usuario, 15/12/2026);
        # nunca antes del arribo, que no pasaría la validación. Solo se guarda al «Guardar datos del vuelo».
        if not self.initial.get('fecha_salida'):
            manana = timezone.localdate() + timedelta(days=1)
            fecha_arribo = self.instance.fecha_arribo
            self.initial['fecha_salida'] = max(manana, fecha_arribo) if fecha_arribo else manana
            self.fields['fecha_salida'].help_text = 'Sugerida: mañana.'
        if not self.initial.get('hora_salida'):
            self.initial['hora_salida'] = HORA_SALIDA_POR_OMISION
            self.fields['hora_salida'].help_text = 'Sugerida: 07:20.'
        # Con clave en el catálogo manda el catálogo (el nombre completo); sin clave, lo de la persona.
        self.prefijo = prefijo_de_vuelo(arribo)
        catalogo = aerolinea_de_vuelo(arribo)
        if catalogo:
            self.initial['aerolinea'] = catalogo
        if self.prefijo:
            self.fields['aerolinea'].help_text = f'Si la cambias, así saldrá también en los siguientes vuelos {self.prefijo}.'
        for nombre, ejemplo in (('vuelo_regreso', 'Ej. HU7926'), ('destino', 'Ej. PEKIN REPÚBLICA POPULAR DE CHINA'),
                                ('aerolinea', 'Ej. HAINAN AIRLINES HOLDING CO., LTD')):
            campo = self.fields[nombre]
            campo.required = True
            # Sin corrector: claves y nombres propios en mayúsculas salen subrayados como error.
            campo.widget.attrs.update({'placeholder': ejemplo, 'autocapitalize': 'characters', 'spellcheck': 'false'})
        # «Cámbialo si es otro.» (del modelo) ya lo dice la descripción del paso: fuera, para que quepa sin scroll.
        self.fields['vuelo_regreso'].help_text = self.fields['destino'].help_text = ''
        _con_clases(self)

    def save(self, commit=True):
        persona = super().save(commit)
        if commit and self.prefijo and persona.aerolinea != aerolinea_de_vuelo(persona.vuelo):
            guardar_aerolinea_por_omision(persona.vuelo, persona.aerolinea)
        return persona

    def clean_vuelo_regreso(self):
        return _mayusculas(self.cleaned_data.get('vuelo_regreso'))

    def clean_aerolinea(self):
        return _mayusculas(self.cleaned_data.get('aerolinea'))

    def clean_destino(self):
        return _mayusculas(self.cleaned_data.get('destino'))

    def clean_fecha_salida(self):
        salida = self.cleaned_data.get('fecha_salida')
        arribo = self.instance.fecha_arribo
        if salida and arribo and salida < arribo:
            raise forms.ValidationError(f'La salida no puede ser antes del arribo ({arribo:%d/%m/%Y}).')
        return salida


class OficioForm(forms.ModelForm):
    testigo_1 = _empleado_field('Testigo 1 de este oficio')
    testigo_2 = _empleado_field('Testigo 2 de este oficio')

    class Meta:
        model = OficioInstancia
        fields = ['contenido_html', 'fecha_oficio', 'testigo_1', 'testigo_2']
        widgets = {'contenido_html': forms.HiddenInput, 'fecha_oficio': FechaInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contenido_html'].required = False
        _con_clases(self)


class PlantillaForm(forms.ModelForm):
    class Meta:
        model = PlantillaOficio
        fields = ['nombre', 'titulo', 'bloque_firmas', 'tamano_letra_pt', 'lleva_fecha', 'pie_bajo', 'copias', 'activo',
                  'contenido_html']
        widgets = {'contenido_html': forms.HiddenInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contenido_html'].required = False
        _con_clases(self)


class VarianteForm(forms.ModelForm):
    class Meta:
        model = PlantillaOficioIdioma
        fields = ['titulo', 'leyenda_firma_persona', 'activo', 'contenido_html']
        widgets = {'contenido_html': forms.HiddenInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contenido_html'].required = False
        _con_clases(self)


class RepresentanteForm(forms.ModelForm):
    class Meta:
        model = RepresentanteAerolinea
        fields = ['nombre', 'apodo', 'tia', 'cargo', 'activo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _con_clases(self)


FOTO_MAXIMA_MB = 15


class EvidenciaForm(forms.ModelForm):
    class Meta:
        model = Evidencia
        fields = ['verificacion_a', 'hora', 'respuesta', 'intentos', 'nota', 'foto', 'orden']
        widgets = {
            'verificacion_a': forms.TextInput(attrs={'placeholder': 'Persona, Hotel que el extranjero contactó'}),
            'hora': forms.TimeInput(attrs={'type': 'time'}),
            'nota': forms.Textarea(attrs={'rows': 2}),
            'foto': forms.ClearableFileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'}),
        }

    def __init__(self, *args, tipo='', **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['orden'].required = False
        if tipo != 'VERIFICACION':  # el 05 solo lleva foto y observaciones
            for campo in ('verificacion_a', 'hora', 'respuesta', 'intentos'):
                del self.fields[campo]
        else:
            if not self.instance.pk:  # evidencia nueva del 09: lo usual es que sí respondieran al primer intento
                self.fields['respuesta'].initial = Evidencia.Respuesta.SI
                self.fields['intentos'].initial = 1
            # evidencia_respuesta.js: «No» pone los intentos en 0 y «Sí» los regresa a 1
            self.fields['respuesta'].widget.attrs['data-respuesta-intentos'] = ''
        _con_clases(self)

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if foto and getattr(foto, 'size', 0) > FOTO_MAXIMA_MB * 1024 * 1024:
            raise forms.ValidationError(f'La foto pesa más de {FOTO_MAXIMA_MB} MB.')
        return foto

    def clean_orden(self):
        return self.cleaned_data.get('orden') or 0
