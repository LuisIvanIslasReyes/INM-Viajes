// Lista de oficios:
//  - Toda la fila abre el expediente (no solo el folio).
//  - Confirmación tipada para eliminar un expediente (como «Eliminar carga»): el botón se
//    habilita al escribir el nombre del extranjero; el servidor vuelve a validarlo.
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.fila-expediente[data-href]').forEach(function (fila) {
        fila.addEventListener('click', function (ev) {
            // Botones, enlaces y la columna de acciones hacen lo suyo (p. ej. el bote de basura).
            if (ev.target.closest('a, button, input, .ds-td-actions')) return;
            // Si el usuario está seleccionando texto (copiar un nombre), no navegar.
            if (window.getSelection && String(window.getSelection())) return;
            if (ev.ctrlKey || ev.metaKey) {
                window.open(fila.dataset.href, '_blank');
            } else {
                window.location.href = fila.dataset.href;
            }
        });
        // Clic con la rueda: nueva pestaña, como en un enlace normal.
        fila.addEventListener('auxclick', function (ev) {
            if (ev.button !== 1 || ev.target.closest('a, button, .ds-td-actions')) return;
            window.open(fila.dataset.href, '_blank');
        });
    });

    var dialog = document.getElementById('modal-eliminar-expediente');
    if (!dialog) return;
    var form = document.getElementById('form-eliminar-expediente');
    var input = document.getElementById('mee-input');
    var submit = document.getElementById('mee-submit');
    var esperado = '';

    // Igual que confirmacion_valida() en el servidor: sin mayúsculas ni espacios de más.
    var normalizar = function (s) { return (s || '').trim().split(/\s+/).join(' ').toLowerCase(); };

    document.querySelectorAll('.btn-eliminar-expediente').forEach(function (btn) {
        btn.addEventListener('click', function () {
            esperado = btn.dataset.confirmar;
            document.getElementById('mee-folio').textContent = btn.dataset.folio;
            document.getElementById('mee-personas').textContent = btn.dataset.personas;
            document.getElementById('mee-nombre').textContent = esperado;
            form.action = btn.dataset.url;
            input.value = '';
            submit.disabled = true;
            dialog.showModal();
            input.focus();
        });
    });

    input.addEventListener('input', function () {
        submit.disabled = normalizar(input.value) !== normalizar(esperado);
    });

    dialog.querySelectorAll('[data-cerrar-modal]').forEach(function (btn) {
        btn.addEventListener('click', function () { dialog.close(); });
    });
});
