from django import forms
from django.utils import timezone

from apps.empleados.models import Empleado

from .actas import DIGITOS_ACTA, MAXIMO_ACTA, PREFIJO_ACTA, consecutivo_de_acta, formatear_acta, numero_relleno
from .models import (
    Evidencia,
    Expediente,
    MotivoRechazo,
    OficioInstancia,
    PersonaExpediente,
    PlantillaOficio,
    PlantillaOficioIdioma,
)


def _con_clases(form):
    """Clases del sistema de diseño en todos los widgets visibles."""
    for campo in form.fields.values():
        widget = campo.widget
        if isinstance(widget, (forms.HiddenInput, forms.CheckboxInput)):
            continue
        clase = 'ds-select' if isinstance(widget, forms.Select) else 'ds-input'
        widget.attrs.setdefault('class', clase)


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
        fields = ['nombre', 'nacionalidad', 'fecha_nacimiento', 'documento', 'sexo', 'idioma',
                  'vuelo', 'fecha_arribo', 'origen', 'aerolinea', 'sala_entrevista', 'numero_acta',
                  'motivo_rechazo']
        widgets = {'fecha_nacimiento': FechaInput(), 'fecha_arribo': FechaInput()}

    def __init__(self, *args, expediente=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['motivo_rechazo'].queryset = MotivoRechazo.objects.filter(activo=True)
        self.fields['motivo_rechazo'].empty_label = '— Sin motivo —'
        if expediente is None and self.instance.expediente_id:
            expediente = self.instance.expediente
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

    def clean_sala_entrevista(self):
        return str(self.cleaned_data['sala_entrevista'])

    def clean_numero_acta(self):
        numero = self.cleaned_data.get('numero_acta')
        return formatear_acta(numero, self.anio_acta) if numero else ''

    def acta_vista(self):
        """Cómo saldrá el acta en el oficio con lo escrito ahora: {prefijo, numero, anio}."""
        valor = str(self['numero_acta'].value() or '').strip()
        numero = int(valor) if valor.isdigit() and int(valor) <= MAXIMO_ACTA else 0
        return {'prefijo': PREFIJO_ACTA, 'numero': numero_relleno(numero), 'anio': self.anio_acta,
                'vacio': not numero}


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
        fields = ['nombre', 'titulo', 'bloque_firmas', 'tamano_letra_pt', 'lleva_fecha', 'activo', 'contenido_html']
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


FOTO_MAXIMA_MB = 15


class EvidenciaForm(forms.ModelForm):
    class Meta:
        model = Evidencia
        fields = ['verificacion_a', 'hora', 'respuesta', 'intentos', 'nota', 'foto', 'orden']
        widgets = {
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
        _con_clases(self)

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if foto and getattr(foto, 'size', 0) > FOTO_MAXIMA_MB * 1024 * 1024:
            raise forms.ValidationError(f'La foto pesa más de {FOTO_MAXIMA_MB} MB.')
        return foto

    def clean_orden(self):
        return self.cleaned_data.get('orden') or 0
