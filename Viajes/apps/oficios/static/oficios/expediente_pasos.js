/* Expediente por pasos (oficios/detalle.html).
   · Muestra un solo panel [data-paso-panel] a la vez y, dentro, solo los bloques de la
     persona elegida [data-persona] (o "familia" en el paso 5, Formatos).
   · El estado va en la URL: #paso-5-p12 · #paso-5-pfamilia · #persona-12 (solo persona).
     Al guardar, el servidor redirige a ese mismo #paso; "Atrás" del navegador regresa al paso anterior.
   · El área de trabajo toma el alto de la ventana: los carriles quedan fijos y solo el
     cuerpo del paso hace scroll si lo necesita.
   Sin JS no se oculta nada: los pasos se ven uno tras otro. */
(function () {
    var ws = document.querySelector('[data-ofi-ws]');
    if (!ws) return;

    var paneles = Array.prototype.slice.call(ws.querySelectorAll('[data-paso-panel]'));
    var total = paneles.length;
    var personas = Array.prototype.slice.call(ws.querySelectorAll('.ofi-rail-izq [data-elegir-persona]'))
        .map(function (a) { return a.getAttribute('data-elegir-persona'); });
    var estado = { paso: 1, persona: personas[0] || null };

    ws.classList.add('is-js');

    function leerHash() {
        var h = window.location.hash;
        var m = h.match(/^#paso-(\d+)(?:-p(\d+|familia))?$/);
        if (m) return { paso: +m[1], persona: m[2] || null };
        m = h.match(/^#persona-(\d+)$/);
        if (m) return { paso: null, persona: m[1] };
        return null;
    }

    function escribirHash(push) {
        var h = '#paso-' + estado.paso + (estado.persona && personas.length > 1 ? '-p' + estado.persona : '');
        if (h === window.location.hash) return;
        if (push) history.pushState(null, '', h); else history.replaceState(null, '', h);
    }

    function personaPara(panel, deseada) {
        var bloques = panel.querySelectorAll('[data-persona]');
        if (!bloques.length) return deseada;
        var hay = function (id) { return id && panel.querySelector('[data-persona="' + id + '"]'); };
        if (hay(deseada)) return deseada;
        // En Formatos con familia, "Toda la familia" es lo primero; si no, la primera persona.
        return bloques[0].getAttribute('data-persona');
    }

    function mostrar(paso, persona, opciones) {
        opciones = opciones || {};
        paso = Math.min(Math.max(paso || 1, 1), total);
        var panel = paneles[paso - 1];
        estado.paso = paso;
        estado.persona = personaPara(panel, persona || estado.persona);

        paneles.forEach(function (p) { p.hidden = p !== panel; });
        panel.querySelectorAll('[data-persona]').forEach(function (b) {
            b.hidden = b.getAttribute('data-persona') !== estado.persona;
        });
        panel.querySelectorAll('.ofi-tab').forEach(function (t) {
            t.setAttribute('aria-pressed', String(t.getAttribute('data-elegir-persona') === estado.persona));
        });
        ws.querySelectorAll('.ofi-paso-btn').forEach(function (a) {
            if (+a.getAttribute('data-ir-paso') === paso) a.setAttribute('aria-current', 'step');
            else a.removeAttribute('aria-current');
        });
        ws.querySelectorAll('.ofi-rail-izq [data-elegir-persona]').forEach(function (a) {
            var activa = personas.length > 1 && a.getAttribute('data-elegir-persona') === estado.persona;
            if (activa) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
        });

        var cuerpo = panel.querySelector('.ofi-panel-cuerpo');
        if (cuerpo && opciones.arriba) cuerpo.scrollTop = 0;
        if (opciones.enfocar) {
            var titulo = panel.querySelector('.ofi-panel-titulo');
            if (titulo) titulo.focus({ preventScroll: true });
        }
        if (opciones.hash !== false) escribirHash(!!opciones.push);
    }

    // Paso 1 con el motivo de rechazo pendiente: lo deja a la vista para que se vea dónde llenarlo.
    function enfocarPendiente() {
        if (estado.paso !== 1) return;
        var panel = paneles[0];
        var falta = panel.querySelector('[data-persona="' + estado.persona + '"] .ofi-motivo.is-falta select')
            || panel.querySelector('.ofi-bloque:not([hidden]) .ofi-motivo.is-falta select');
        if (falta) falta.scrollIntoView({ block: 'center' });
    }

    // Antes de dejar el paso (o la persona) que se ve: si hay cambios sin guardar, cambios_sin_guardar.js
    // pregunta primero; si no, sigue de inmediato. El destino va como ancla para «Guardar y continuar».
    function siSePuedeIr(paso, persona, accion) {
        paso = Math.min(Math.max(paso || 1, 1), total);
        var destino = personaPara(paneles[paso - 1], persona || estado.persona);
        if (!window.ofiCambios || (paso === estado.paso && destino === estado.persona)) { accion(); return; }
        var ancla = 'paso-' + paso + (destino && personas.length > 1 ? '-p' + destino : '');
        window.ofiCambios.confirmar(paneles[estado.paso - 1], ancla, accion);
    }

    // ---- clics: pasos, Anterior/Siguiente, persona (carril o pestañas)
    ws.addEventListener('click', function (ev) {
        var ir = ev.target.closest('[data-ir-paso]');
        if (ir) {
            ev.preventDefault();
            var paso = +ir.getAttribute('data-ir-paso'), persona = ir.getAttribute('data-ir-persona');
            siSePuedeIr(paso, persona, function () {
                mostrar(paso, persona, { push: true, arriba: true, enfocar: true });
                enfocarPendiente();
            });
            return;
        }
        var elegir = ev.target.closest('[data-elegir-persona]');
        if (elegir) {
            ev.preventDefault();
            var elegida = elegir.getAttribute('data-elegir-persona');
            siSePuedeIr(estado.paso, elegida, function () {
                mostrar(estado.paso, elegida, { push: true, arriba: true });
            });
        }
    });

    window.addEventListener('popstate', function () {
        var h = leerHash();
        if (h) mostrar(h.paso || estado.paso, h.persona, { hash: false });
    });

    // ---- paso inicial: paso con errores (servidor) > #ancla > lo que sigue por hacer
    var inicial = leerHash();
    var pasoServidor = +ws.getAttribute('data-paso-inicial') || 0;  // solo cuando el servidor regresa con errores
    var personaServidor = ws.getAttribute('data-persona-inicial') || null;
    // Captura a mano (paso 1): al regresar con errores o desde "Capturar persona a mano" (#agregar-a-mano).
    var mano = document.getElementById('agregar-a-mano');
    var aMano = mano && (personaServidor === 'nueva' || window.location.hash === '#agregar-a-mano');
    if (personaServidor === 'nueva') personaServidor = null;
    if (pasoServidor) mostrar(pasoServidor, personaServidor);
    else if (inicial) mostrar(inicial.paso || +ws.getAttribute('data-paso-actual') || 1, inicial.persona);
    else mostrar(+ws.getAttribute('data-paso-actual') || 1, null);
    if (aMano) {
        if (estado.paso !== 1) mostrar(1, null);
        mano.scrollIntoView({ block: 'start' });
        var primero = mano.querySelector('.ds-input, .ds-select');
        if (primero) primero.focus({ preventScroll: true });
    } else {
        enfocarPendiente();
    }

    // ---- alto del área de trabajo = lo que queda de la ventana
    var escritorio = window.matchMedia('(min-width: 1100px)');
    function ajustarAlto() {
        if (!escritorio.matches) { ws.style.removeProperty('--ofi-ws-alto'); return; }
        var arriba = ws.getBoundingClientRect().top + window.scrollY;
        var abajo = parseFloat(getComputedStyle(ws.closest('.ds-container') || document.body).paddingBottom) || 0;
        ws.style.setProperty('--ofi-ws-alto', Math.max(520, window.innerHeight - arriba - abajo) + 'px');
    }
    ajustarAlto();
    window.addEventListener('resize', ajustarAlto);
})();
