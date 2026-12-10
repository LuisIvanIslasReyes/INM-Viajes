/* Botón [data-imprimir-pdf] (paso 5 del expediente): imprime los oficios elegidos sin descargar nada.
   Pide al servidor el PDF de los elegidos (accion=imprimir_pdf, por fetch), lo carga en un
   <iframe> fuera de pantalla y llama a su print(): el agente ve directo el cuadro de impresión.
   Sin JS el botón envía el formulario y el PDF se abre en otra pestaña (inline) para imprimirlo. */
(function () {
    var boton = document.querySelector('[data-imprimir-pdf]');
    if (!boton || !window.fetch || !window.URL || !URL.createObjectURL) return;
    var form = boton.form;
    var contenido = boton.innerHTML;
    var marco = null, urlPdf = null;

    function ocupado(si) {
        boton.disabled = si;
        boton.setAttribute('aria-busy', si ? 'true' : 'false');
        boton.innerHTML = si ? '<span class="ds-btn-spinner" aria-hidden="true"></span> Preparando…' : contenido;
    }

    function aviso(texto, tipo) {
        if (window.dsToast) window.dsToast(texto, tipo || 'danger', { duration: 8000 });
        else window.alert(texto);
    }

    function abrirEnPestana() {
        // Último recurso si el navegador no deja imprimir desde el iframe.
        if (!window.open(urlPdf, '_blank')) {
            aviso('El navegador no dejó abrir la impresión. Usa «Descargar PDF» e imprímelo desde ahí.');
        }
    }

    function imprimir(blob) {
        if (marco) marco.remove();
        if (urlPdf) URL.revokeObjectURL(urlPdf);
        urlPdf = URL.createObjectURL(blob);
        marco = document.createElement('iframe');
        marco.title = 'Oficios para imprimir';
        marco.tabIndex = -1;
        marco.setAttribute('aria-hidden', 'true');
        // Fuera de pantalla pero con tamaño real: con display:none o 0×0 Chrome no carga el visor de PDF.
        marco.style.cssText = 'position:fixed; left:-10000px; top:0; width:800px; height:600px; border:0; opacity:0; pointer-events:none;';
        marco.addEventListener('load', function () {
            ocupado(false);
            try {
                marco.contentWindow.focus();
                marco.contentWindow.print();
            } catch (e) {
                abrirEnPestana();
            }
        }, { once: true });
        marco.src = urlPdf;
        document.body.appendChild(marco);
    }

    boton.addEventListener('click', function (ev) {
        ev.preventDefault();
        if (boton.disabled) return;
        if (!form.querySelector('input[name="oficios"]:checked')) {
            aviso('Elige al menos un oficio.', 'warning');
            return;
        }
        var datos = new FormData(form);
        datos.append('accion', boton.value);
        ocupado(true);
        fetch(form.action, {
            method: 'POST',
            body: datos,
            credentials: 'same-origin',
            headers: { 'X-Requested-With': 'XMLHttpRequest' }
        }).then(function (resp) {
            var tipo = resp.headers.get('Content-Type') || '';
            if (resp.ok && tipo.indexOf('application/pdf') === 0) return resp.blob().then(imprimir);
            // La vista manda texto plano con el motivo; cualquier otra cosa (p. ej. sesión vencida) es genérica.
            var texto = tipo.indexOf('text/plain') === 0 ? resp.text() : Promise.resolve('');
            return texto.then(function (t) {
                var error = new Error(t);
                error.delServidor = true;
                throw error;
            });
        }).catch(function (err) {
            // Errores de red ("Failed to fetch") no se muestran tal cual: van con el aviso genérico.
            ocupado(false);
            aviso((err && err.delServidor && err.message) || 'No se pudo preparar la impresión. Intenta de nuevo.');
        });
    });
})();
