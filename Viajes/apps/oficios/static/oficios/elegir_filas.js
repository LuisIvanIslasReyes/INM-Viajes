/* Tablas .ofi-elegible: un clic en cualquier parte de la fila marca o desmarca su casilla,
   y la fila elegida se resalta con .ds-row-selected (mismo estilo que el resto del sistema).
   La casilla sigue siendo el control real: teclado y lectores de pantalla no cambian.
   Casillas «todos» opcionales: [data-todos] (vacío) marca/desmarca todas las filas;
   [data-todos="grupo"] solo las de [data-grupo="grupo"]. Quedan en indeterminado si el grupo va a medias. */
(function () {
    var FILAS = 'tr[data-elegible] input[type="checkbox"]:not([data-todos])';

    function pintar(check) {
        var fila = check.closest('tr');
        if (fila) fila.classList.toggle('ds-row-selected', check.checked);
    }

    function grupoDe(tabla, todos) {
        var grupo = todos.getAttribute('data-todos');
        return tabla.querySelectorAll(FILAS + (grupo ? '[data-grupo="' + grupo + '"]' : ''));
    }

    function recalcularTodos(tabla) {
        tabla.querySelectorAll('input[data-todos]').forEach(function (todos) {
            var casillas = grupoDe(tabla, todos);
            var marcadas = Array.prototype.filter.call(casillas, function (c) { return c.checked; }).length;
            todos.checked = casillas.length > 0 && marcadas === casillas.length;
            todos.indeterminate = marcadas > 0 && marcadas < casillas.length;
        });
    }

    document.querySelectorAll('table.ofi-elegible').forEach(function (tabla) {
        tabla.addEventListener('click', function (ev) {
            var fila = ev.target.closest('tr[data-elegible]');
            if (!fila) return;
            // La casilla y su <label> ya hacen el cambio por sí solos; los enlaces navegan.
            if (ev.target.closest('input, label, a, button')) return;
            // No cambiar la selección si el usuario estaba seleccionando texto (copiar un documento).
            if (String(window.getSelection ? window.getSelection() : '').trim()) return;
            var check = fila.querySelector('input[type="checkbox"]:not([data-todos])');
            if (!check || check.disabled) return;
            check.checked = !check.checked;
            check.dispatchEvent(new Event('change', { bubbles: true }));
        });
        tabla.addEventListener('change', function (ev) {
            var t = ev.target;
            if (!t.matches('input[type="checkbox"]')) return;
            if (t.hasAttribute('data-todos')) {
                grupoDe(tabla, t).forEach(function (c) {
                    if (c.disabled) return;
                    c.checked = t.checked;
                    pintar(c);
                });
            } else {
                pintar(t);
            }
            recalcularTodos(tabla);
        });
        // Al volver con "Atrás" el navegador restaura las casillas marcadas.
        tabla.querySelectorAll(FILAS).forEach(pintar);
        recalcularTodos(tabla);
    });
})();
