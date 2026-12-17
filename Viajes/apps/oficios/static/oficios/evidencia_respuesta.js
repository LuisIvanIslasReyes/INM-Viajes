/* Evidencias del 09: «¿se recibió respuesta?» y «Número de intentos» van de la mano.
   · «No» → los intentos pasan a 0.
   · «Sí» → si estaban en 0 o vacíos, regresan a 1 (lo que se precarga en una evidencia nueva).
   El usuario puede cambiar los intentos a mano después; solo se ajustan al cambiar la respuesta. */
(function () {
    document.addEventListener('change', function (ev) {
        var select = ev.target;
        if (!select.matches || !select.matches('select[data-respuesta-intentos]')) return;
        var form = select.form;
        if (!form) return;
        var intentos = form.querySelector('input[name$="intentos"]');
        if (!intentos) return;
        if (select.value === 'NO') {
            intentos.value = '0';
        } else if (select.value === 'SI' && (intentos.value === '' || intentos.value === '0')) {
            intentos.value = '1';
        } else {
            return;
        }
        // que el aviso de «Sin guardar» (cambios_sin_guardar.js) se entere del cambio
        intentos.dispatchEvent(new Event('input', { bubbles: true }));
        intentos.dispatchEvent(new Event('change', { bubbles: true }));
    });
})();
