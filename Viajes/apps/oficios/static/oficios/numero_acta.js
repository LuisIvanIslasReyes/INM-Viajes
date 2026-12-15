/* Paso 1 · campos de la persona (oficios/_persona_campos.html).
   · Motivo de rechazo: las opciones solo dicen el supuesto; al elegir uno, su fundamento
     (data-fundamento de la opción) se escribe bajo el menú [data-motivo-fundamento].
   · [data-solo-digitos="N"]: solo dígitos (sin «e», signos ni decimales) y a lo más N.
   · Número de acta: al escribir se actualiza la vista previa [data-acta-vista] con el
     consecutivo relleno a 6 dígitos (450 → ORBC/AIMMTJ/AR000450/2026), como saldrá en el oficio.
   Sin JS el servidor valida igual y la vista previa se ve al guardar. */
(function () {
    var NO_PERMITIDAS = ['e', 'E', '+', '-', '.', ','];

    function rellenar(valor, digitos) {
        var ceros = new Array(digitos + 1).join('0');
        return (ceros + (valor || '')).slice(-digitos);
    }

    function actualizarVista(input) {
        if (!input.hasAttribute('data-acta-prefijo')) return;
        var vista = document.getElementById(input.id + '-vista');
        if (!vista) return;
        var digitos = parseInt(input.getAttribute('data-solo-digitos'), 10) || 6;
        var numero = vista.querySelector('[data-acta-numero]');
        var valor = input.value.replace(/^0+/, '');
        numero.textContent = rellenar(valor, digitos);
        vista.classList.toggle('is-vacio', !valor);
    }

    document.addEventListener('keydown', function (ev) {
        if (ev.target.matches && ev.target.matches('[data-solo-digitos]') && NO_PERMITIDAS.indexOf(ev.key) !== -1) {
            ev.preventDefault();
        }
    });

    document.addEventListener('input', function (ev) {
        var input = ev.target;
        if (!input.matches || !input.matches('[data-solo-digitos]')) return;
        var maximo = parseInt(input.getAttribute('data-solo-digitos'), 10);
        var limpio = input.value.replace(/\D/g, '');
        if (maximo && limpio.length > maximo) limpio = limpio.slice(0, maximo);
        if (limpio !== input.value) input.value = limpio;
        actualizarVista(input);
    });

    function pintarFundamento(select) {
        var aviso = select.closest('.ds-field') && select.closest('.ds-field').querySelector('[data-motivo-fundamento]');
        if (!aviso) return;
        var opcion = select.options[select.selectedIndex];
        var fundamento = opcion ? opcion.getAttribute('data-fundamento') || '' : '';
        aviso.querySelector('span').textContent = fundamento;
        aviso.hidden = !fundamento;
    }

    document.addEventListener('change', function (ev) {
        if (ev.target.matches && ev.target.matches('select[name="motivo_rechazo"]')) pintarFundamento(ev.target);
    });
    // «Descartar cambios» (cambios_sin_guardar.js) restaura el valor sin lanzar change.
    document.addEventListener('click', function (ev) {
        if (!ev.target.closest || !ev.target.closest('[data-mc="descartar"]')) return;
        setTimeout(function () { document.querySelectorAll('select[name="motivo_rechazo"]').forEach(pintarFundamento); }, 0);
    });
})();
