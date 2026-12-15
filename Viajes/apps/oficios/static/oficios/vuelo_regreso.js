/* Paso 1 · vuelo de regreso (solo SR + R; oficios/_persona_campos.html).
   El input [data-vuelo-regreso="<id del vuelo de arribo>"] propone el número siguiente al de
   arribo (HU7925 → HU7926) mientras no se haya escrito otro a mano: si se corrige el vuelo de
   arribo, el regreso lo sigue. Misma regla que catalogos.vuelo_de_regreso en el servidor. */
(function () {
    var VUELO = /^\s*([A-Z0-9]{2})\s*(\d{1,4})\s*$/;

    function siguiente(vuelo) {
        var partes = VUELO.exec((vuelo || '').toUpperCase());
        if (!partes) return '';
        var numero = parseInt(partes[2], 10) + 1;
        if (numero > 9999) return '';
        var texto = String(numero);
        while (texto.length < partes[2].length) texto = '0' + texto;
        return partes[1] + texto;
    }

    document.querySelectorAll('[data-vuelo-regreso]').forEach(function (regreso) {
        var arribo = document.getElementById(regreso.getAttribute('data-vuelo-regreso'));
        if (!arribo) return;
        // Propuesto = vacío o igual a lo que se habría propuesto con el vuelo actual.
        var propuesto = !regreso.value || regreso.value === siguiente(arribo.value);
        regreso.addEventListener('input', function () {
            propuesto = !regreso.value;
        });
        arribo.addEventListener('input', function () {
            if (propuesto) regreso.value = siguiente(arribo.value);
        });
    });
})();
