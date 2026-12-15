/* Cambios sin guardar en los pasos del expediente (oficios/detalle.html).
   · Formularios con [data-cambios]: al cargar se guarda una foto de sus valores; si cambian, junto a su
     botón de guardar sale «Sin guardar».
   · Al cambiar de paso o de persona (expediente_pasos.js llama a ofiCambios.confirmar) con cambios a la
     vista, pregunta en #modal-cambios: Guardar y continuar (envía con ir_a = el paso destino y el servidor
     regresa ahí) · Descartar cambios · Seguir editando (Esc).
   · Al salir de la página (otro enlace, recargar, otro formulario) con cambios: el aviso del navegador.
   · Un formulario que regresó con errores cuenta como cambiado: lo escrito aún no está guardado; al
     descartarlo se recarga el expediente con lo guardado.
   Sin JS no hay aviso: cada formulario se guarda con su botón, como siempre. */
(function () {
    var formas = Array.prototype.slice.call(document.querySelectorAll('form[data-cambios]'));
    if (!formas.length) return;
    var modal = document.getElementById('modal-cambios');
    var urlDetalle = modal ? modal.getAttribute('data-url') : null;
    var enviando = null;      // el formulario que se está enviando: ese no cuenta al salir
    var saliendo = false;     // descarte con recarga: ya se decidió
    var fotos = new Map();

    function campos(form) {
        return Array.prototype.slice.call(form.querySelectorAll('input, select, textarea')).filter(function (el) {
            return el.type !== 'submit' && el.type !== 'button' && el.name !== 'csrfmiddlewaretoken' && el.name !== 'ir_a';
        });
    }

    function valor(el) {
        if (el.type === 'file') return Array.prototype.map.call(el.files || [], function (f) { return f.name + f.size; }).join('|');
        if (el.type === 'checkbox' || el.type === 'radio') return String(el.checked);
        return el.value;
    }

    // Solo lo que se envía (con name) decide si hay cambios; el texto del buscador sin elegir no cuenta.
    function firma(form) {
        return campos(form).filter(function (el) { return el.name && !el.disabled; })
            .map(function (el) { return el.name + '=' + valor(el); }).join('&');
    }

    function tomarFoto(form) {
        fotos.set(form, {
            firma: firma(form),
            // Solo errores a la vista: los avisos ocultos que esperan a su JS (p. ej. [data-foto-error]
            // de _foto_captura.html) no son un error del servidor.
            conErrores: !!form.querySelector('.ds-error-text:not([hidden]), .ds-alert-danger:not([hidden])'),
            valores: campos(form).map(function (el) { return [el, el.value, el.checked]; }),
            infos: Array.prototype.map.call(form.querySelectorAll('[data-auto-info]'), function (el) { return [el, el.innerHTML]; }),
        });
    }

    function sucio(form) {
        var foto = fotos.get(form);
        return foto.conErrores || firma(form) !== foto.firma;
    }

    function visible(el) {
        return !el.closest('[hidden]');
    }

    // ---- «Sin guardar» junto al primer botón que guarda el formulario (dentro o en el pie con form=)
    function botonesDe(form) {
        var propios = Array.prototype.slice.call(form.querySelectorAll('button[type="submit"], button:not([type])'));
        var externos = form.id ? Array.prototype.slice.call(document.querySelectorAll('button[form="' + form.id + '"]')) : [];
        return externos.concat(propios);
    }

    var avisos = new Map();
    formas.forEach(function (form) {
        tomarFoto(form);
        var boton = botonesDe(form)[0];
        if (!boton) return;
        var aviso = document.createElement('span');
        aviso.className = 'ofi-sin-guardar';
        aviso.setAttribute('role', 'status');
        aviso.innerHTML = '<span class="ofi-sin-guardar-punto" aria-hidden="true"></span>Sin guardar';
        // En el pie, el aviso sigue a la persona elegida igual que su botón (expediente_pasos.js).
        if (boton.hasAttribute('data-persona')) aviso.setAttribute('data-persona', boton.getAttribute('data-persona'));
        boton.parentNode.insertBefore(aviso, boton);
        avisos.set(form, aviso);
    });

    function actualizar(form) {
        var aviso = avisos.get(form);
        if (aviso) aviso.classList.toggle('is-activo', sucio(form));
    }
    formas.forEach(actualizar);

    function formaDe(el) {
        var form = el && el.closest ? el.closest('form[data-cambios]') : null;
        return form && fotos.has(form) ? form : null;
    }
    // auto:cambio lo lanzan los buscadores (autocompletar_empleado.js); drop/paste/click cubren la foto.
    ['input', 'change', 'auto:cambio', 'drop', 'paste', 'click'].forEach(function (tipo) {
        document.addEventListener(tipo, function (ev) {
            var form = formaDe(ev.target);
            if (form) setTimeout(function () { actualizar(form); }, 0);
        }, true);
    });

    // ---- salir de la página
    document.addEventListener('submit', function (ev) { enviando = ev.target; }, true);
    window.addEventListener('pageshow', function () { enviando = null; saliendo = false; });
    window.addEventListener('beforeunload', function (ev) {
        if (saliendo) return;
        var hay = formas.some(function (form) { return form !== enviando && sucio(form); });
        if (hay) { ev.preventDefault(); ev.returnValue = ''; }
    });

    // ---- descartar
    function restaurar(form) {
        var foto = fotos.get(form);
        foto.valores.forEach(function (v) {
            var el = v[0];
            if (el.type === 'file') el.value = '';
            else if (el.type === 'checkbox' || el.type === 'radio') el.checked = v[2];
            else el.value = v[1];
        });
        foto.infos.forEach(function (v) { v[0].innerHTML = v[1]; });
        // La vista previa del número de acta (numero_acta.js) se recalcula con su propio evento.
        form.querySelectorAll('[data-solo-digitos]').forEach(function (el) {
            el.dispatchEvent(new Event('input', { bubbles: true }));
        });
        actualizar(form);
    }

    // Con errores o con una foto elegida no basta restaurar: se recarga el expediente con lo guardado.
    function pideRecargar(form) {
        return fotos.get(form).conErrores || Array.prototype.some.call(form.querySelectorAll('input[type="file"]'), function (el) {
            return el.files && el.files.length;
        });
    }

    function recargar(destino) {
        saliendo = true;
        if (urlDetalle && window.location.pathname !== urlDetalle) {
            window.location.href = urlDetalle + '#' + destino;
        } else {
            history.replaceState(null, '', '#' + destino);
            window.location.reload();
        }
    }

    // ---- el diálogo
    var pendiente = null;

    function dondeDe(form) {
        var panel = form.closest('[data-paso-panel]');
        var titulo = panel && panel.querySelector('.ofi-panel-titulo');
        var bloque = form.closest('.ofi-bloque');
        var persona = bloque && bloque.querySelector('.ofi-bloque-titulo');
        var agregar = form.closest('.ofi-agregar');
        var partes = [titulo ? titulo.textContent.trim() : 'este paso'];
        if (agregar) partes.push('persona nueva');
        else if (persona) partes.push(persona.textContent.trim());
        return partes.join(' · ');
    }

    function abrir(forms, destino, accion) {
        pendiente = { forms: forms, destino: destino, accion: accion };
        var donde = forms.map(dondeDe).filter(function (d, i, todos) { return todos.indexOf(d) === i; });
        modal.querySelector('[data-mc-donde]').textContent = donde.join(' y ');
        // Guardar y continuar envía un solo formulario; con dos a la vez, que se guarden uno por uno.
        var guardar = modal.querySelector('[data-mc="guardar"]');
        guardar.hidden = forms.length > 1;
        modal.showModal();
        (guardar.hidden ? modal.querySelector('[data-mc="seguir"]') : guardar).focus();
    }

    function cerrar() {
        pendiente = null;
        if (modal.open) modal.close();
    }

    if (modal) {
        modal.addEventListener('click', function (ev) {
            var boton = ev.target.closest('[data-mc]');
            if (!boton || !pendiente) return;
            var p = pendiente;
            var accion = boton.getAttribute('data-mc');
            cerrar();
            if (accion === 'guardar') {
                var form = p.forms[0];
                var ir = form.querySelector('input[name="ir_a"]');
                if (!ir) {
                    ir = document.createElement('input');
                    ir.type = 'hidden';
                    ir.name = 'ir_a';
                    form.appendChild(ir);
                }
                ir.value = p.destino;
                // requestSubmit valida (campos obligatorios) y lanza «submit»: si falta algo, se queda aquí.
                if (form.requestSubmit) form.requestSubmit();
                else { enviando = form; form.submit(); }
            } else if (accion === 'descartar') {
                if (p.forms.some(pideRecargar)) { recargar(p.destino); return; }
                p.forms.forEach(restaurar);
                p.accion();
            }
        });
        // Esc o la X: seguir editando.
        modal.addEventListener('cancel', function () { pendiente = null; });
    }

    window.ofiCambios = {
        /* Antes de dejar lo que se ve de `panel` para ir a `destino` (p. ej. 'paso-3' o 'paso-5-p12'):
           sin cambios a la vista corre `accion` de inmediato; con cambios, primero pregunta. */
        confirmar: function (panel, destino, accion) {
            var forms = formas.filter(function (form) { return panel.contains(form) && visible(form) && sucio(form); });
            if (!forms.length) { accion(); return; }
            if (!modal || typeof modal.showModal !== 'function') {
                if (window.confirm('Tienes cambios sin guardar. ¿Descartarlos y continuar?')) {
                    if (forms.some(pideRecargar)) { recargar(destino); return; }
                    forms.forEach(restaurar);
                    accion();
                }
                return;
            }
            abrir(forms, destino, accion);
        },
    };
})();
