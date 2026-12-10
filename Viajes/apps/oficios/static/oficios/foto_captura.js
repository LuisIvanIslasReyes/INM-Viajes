/* Oficios — campo de foto con 4 entradas: pegar (Ctrl+V), seleccionar archivo, arrastrar y tomar en el momento.
 * Marcado: oficios/_foto_captura.html. El archivo siempre termina en el <input type="file"> real del form
 * (vía DataTransfer), así que el POST es el mismo de siempre.
 *
 * Tomar foto:
 *   - Celular/tablet (puntero "coarse"): input nativo con capture="environment" → abre la app de cámara.
 *   - Computadora: ventana con la webcam (getUserMedia). El navegador solo la permite en HTTPS o localhost;
 *     si no está disponible, el botón se deshabilita y dice por qué.
 * Pegar: va a la zona del form donde está el foco; si no, a la última zona usada; si no, a la única visible. */
(function () {
    'use strict';

    const TIPOS = ['image/jpeg', 'image/png', 'image/webp'];
    const EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp' };
    const esTactil = window.matchMedia('(pointer: coarse)').matches;
    const hayWebcam = window.isSecureContext && !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

    const zonas = [];
    let ultimaZona = null;

    function marcaTiempo() {
        const d = new Date(), p = (n) => String(n).padStart(2, '0');
        return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
    }

    function tamano(bytes) {
        return bytes >= 1024 * 1024 ? (bytes / 1024 / 1024).toFixed(1) + ' MB' : Math.max(1, Math.round(bytes / 1024)) + ' KB';
    }

    function primeraImagen(lista) {
        for (const f of lista || []) { if (f && f.type && f.type.startsWith('image/')) return f; }
        return (lista && lista[0]) || null;
    }

    function iniciar(raiz) {
        const $ = (sel) => raiz.querySelector(sel);
        const $$ = (sel) => raiz.querySelectorAll(sel);
        const input = $('[data-foto-input]');
        const nativa = $('[data-foto-nativa]');
        const clear = $('[data-foto-clear]');
        const zona = $('[data-foto-zona]');
        const vacia = $('[data-foto-vacia]');
        const lista = $('[data-foto-lista]');
        const preview = $('[data-foto-preview]');
        const nombre = $('[data-foto-nombre]');
        const detalle = $('[data-foto-detalle]');
        const error = $('[data-foto-error]');
        const maxBytes = (parseFloat(raiz.dataset.maxMb) || 15) * 1024 * 1024;
        const form = raiz.closest('form');
        const fotoGuardada = preview.getAttribute('src') || '';
        let urlObjeto = null;

        // Con JS: se oculta el input nativo (y la casilla de "quitar") y se muestra la zona.
        input.classList.add('ds-sr-only');
        input.tabIndex = -1;
        raiz.querySelectorAll('.ofi-foto-clear').forEach((el) => { el.hidden = true; });
        zona.hidden = false;

        function mostrarError(msg) {
            error.textContent = msg || '';
            error.hidden = !msg;
        }

        function pintar(archivo) {
            if (urlObjeto) { URL.revokeObjectURL(urlObjeto); urlObjeto = null; }
            if (archivo) {
                urlObjeto = URL.createObjectURL(archivo);
                preview.src = urlObjeto;
                nombre.textContent = archivo.name;
                detalle.textContent = tamano(archivo.size) + ' · se sube al guardar.';
            } else if (fotoGuardada && !(clear && clear.checked)) {
                preview.src = fotoGuardada;
                nombre.textContent = 'Foto guardada';
                detalle.textContent = 'Pega, arrastra o elige otra para reemplazarla.';
            }
            const conFoto = !!archivo || (!!fotoGuardada && !(clear && clear.checked));
            vacia.hidden = conFoto;
            lista.hidden = !conFoto;
            if (!conFoto) preview.removeAttribute('src');
        }

        function poner(archivo, origen) {
            mostrarError('');
            if (!archivo) return;
            if (!TIPOS.includes(archivo.type)) {
                mostrarError(`Ese archivo no es una foto JPG, PNG o WEBP${archivo.type ? ' (' + archivo.type + ')' : ''}.`);
                return;
            }
            if (archivo.size > maxBytes) {
                mostrarError(`La foto pesa ${tamano(archivo.size)}; el máximo es ${tamano(maxBytes)}.`);
                return;
            }
            // Las imágenes pegadas llegan como "image.png": se les da un nombre con fecha.
            if (origen === 'pegada' || origen === 'camara') {
                archivo = new File([archivo], `${origen}-${marcaTiempo()}.${EXT[archivo.type]}`, { type: archivo.type });
            }
            const dt = new DataTransfer();
            dt.items.add(archivo);
            input.files = dt.files;
            if (clear) clear.checked = false;  // subir y "quitar" a la vez es error en ClearableFileInput
            pintar(archivo);
        }

        function quitar() {
            mostrarError('');
            input.value = '';
            if (fotoGuardada && clear) {
                // Si había un archivo nuevo, "Quitar" lo descarta y vuelve a la guardada; si ya estaba la guardada, la marca para borrar.
                if (urlObjeto) { pintar(null); return; }
                clear.checked = true;
            }
            pintar(null);
            zona.focus();
        }

        // 2. Seleccionar archivo
        input.addEventListener('change', () => {
            if (input.files.length) poner(input.files[0], 'archivo');
        });
        $$('[data-foto-elegir]').forEach((b) => b.addEventListener('click', (e) => { e.stopPropagation(); input.click(); }));
        zona.addEventListener('click', (e) => {
            // En la zona vacía, un clic en cualquier parte (que no sea un botón) abre el selector, como cualquier dropzone.
            if (!vacia.hidden && (e.target === zona || vacia.contains(e.target)) && !e.target.closest('button')) input.click();
        });
        zona.addEventListener('keydown', (e) => {
            if (e.target === zona && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); input.click(); }
        });
        $$('[data-foto-quitar]').forEach((b) => b.addEventListener('click', (e) => { e.stopPropagation(); quitar(); }));

        // 3. Arrastrar
        let profundidad = 0;
        zona.addEventListener('dragenter', (e) => { e.preventDefault(); profundidad++; zona.classList.add('ds-dropzone-over'); });
        zona.addEventListener('dragover', (e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; });
        zona.addEventListener('dragleave', () => { if (--profundidad <= 0) { profundidad = 0; zona.classList.remove('ds-dropzone-over'); } });
        zona.addEventListener('drop', (e) => {
            e.preventDefault();
            profundidad = 0;
            zona.classList.remove('ds-dropzone-over');
            ultimaZona = api;
            const archivo = primeraImagen(e.dataTransfer.files);
            if (archivo) poner(archivo, 'archivo');
            else mostrarError('Suelta un archivo de imagen (desde una página web, guárdala primero o cópiala y pégala).');
        });

        // 4. Tomar foto
        if (!esTactil && !hayWebcam) {
            // Sin HTTPS el navegador no presta la webcam: se avisa en vez de mostrar un botón que no funciona.
            const ayuda = $('[data-foto-ayuda]');
            if (ayuda) ayuda.textContent += ' · Para tomarla en el momento usa el celular (la webcam de la computadora requiere HTTPS).';
        }
        $$('[data-foto-tomar]').forEach((b) => {
            if (!esTactil && !hayWebcam) { b.hidden = true; return; }
            b.addEventListener('click', (e) => {
                e.stopPropagation();
                ultimaZona = api;
                if (esTactil) { nativa.value = ''; nativa.click(); }
                else abrirWebcam((archivo) => poner(archivo, 'camara'));
            });
        });
        nativa.addEventListener('change', () => { if (nativa.files.length) poner(nativa.files[0], 'camara'); });

        // 1. Pegar: se recuerda la última zona con la que se interactuó.
        if (form) {
            form.addEventListener('focusin', () => { ultimaZona = api; });
            form.addEventListener('pointerdown', () => { ultimaZona = api; });
        }

        const api = { raiz, form, poner, visible: () => raiz.offsetParent !== null };
        return api;
    }

    function zonaParaPegar() {
        const activo = document.activeElement;
        const porFoco = activo && zonas.find((z) => z.form ? z.form.contains(activo) : z.raiz.contains(activo));
        if (porFoco) return porFoco;
        if (ultimaZona && ultimaZona.visible()) return ultimaZona;
        const visibles = zonas.filter((z) => z.visible());
        return visibles.length === 1 ? visibles[0] : null;
    }

    document.addEventListener('paste', (e) => {
        const datos = e.clipboardData;
        if (!datos || !zonas.length) return;
        let archivo = primeraImagen(datos.files);
        if (!archivo) {
            for (const item of datos.items || []) {
                if (item.kind === 'file' && item.type.startsWith('image/')) { archivo = item.getAsFile(); break; }
            }
        }
        if (!archivo) return;  // texto normal: que se pegue donde esté el cursor
        const zona = zonaParaPegar();
        if (!zona) return;
        e.preventDefault();
        zona.poner(archivo, 'pegada');
        zona.raiz.querySelector('[data-foto-zona]').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });

    /* ---------- Webcam (computadora) ---------- */
    let dialogo = null;

    function construirDialogo() {
        const d = document.createElement('dialog');
        d.className = 'ds-modal ds-modal-lg';
        d.setAttribute('aria-labelledby', 'ofi-webcam-t');
        d.innerHTML = `
            <div class="ds-modal-box">
                <header class="ds-modal-header">
                    <h2 class="ds-h2" id="ofi-webcam-t">Tomar foto</h2>
                    <button type="button" class="ds-btn ds-btn-icon ds-btn-ghost" aria-label="Cerrar" data-w-cerrar>✕</button>
                </header>
                <div class="ds-modal-body" style="display:flex; flex-direction:column; gap:var(--ds-sp-3);">
                    <div class="ofi-webcam-marco">
                        <video playsinline muted data-w-video></video>
                        <img alt="Foto tomada" data-w-foto hidden>
                    </div>
                    <p class="ds-small" style="margin:0;" data-w-estado role="status">Encendiendo la cámara…</p>
                    <div class="ds-field" data-w-camaras-campo hidden>
                        <label class="ds-label" for="ofi-webcam-sel">Cámara</label>
                        <select class="ds-select" id="ofi-webcam-sel" data-w-camaras></select>
                    </div>
                </div>
                <footer class="ds-modal-footer">
                    <button type="button" class="ds-btn ds-btn-ghost" data-w-cerrar>Cancelar</button>
                    <button type="button" class="ds-btn ds-btn-secondary" data-w-repetir hidden>Repetir</button>
                    <button type="button" class="ds-btn ds-btn-primary" data-w-disparar disabled>Tomar foto</button>
                    <button type="button" class="ds-btn ds-btn-primary" data-w-usar hidden>Usar esta foto</button>
                </footer>
            </div>`;
        document.body.appendChild(d);
        return d;
    }

    function abrirWebcam(alUsar) {
        dialogo = dialogo || construirDialogo();
        const d = dialogo;
        const q = (s) => d.querySelector(s);
        const video = q('[data-w-video]'), foto = q('[data-w-foto]'), estado = q('[data-w-estado]');
        const disparar = q('[data-w-disparar]'), repetir = q('[data-w-repetir]'), usar = q('[data-w-usar]');
        const selCampo = q('[data-w-camaras-campo]'), sel = q('[data-w-camaras]');
        let flujo = null, blob = null, urlFoto = null, cerrado = false;
        const ctrl = new AbortController();
        const on = (el, ev, fn) => el.addEventListener(ev, fn, { signal: ctrl.signal });

        function apagar() {
            if (flujo) { flujo.getTracks().forEach((t) => t.stop()); flujo = null; }
            video.srcObject = null;
        }

        function modoVivo() {
            if (urlFoto) { URL.revokeObjectURL(urlFoto); urlFoto = null; }
            blob = null;
            foto.hidden = true; video.hidden = false;
            repetir.hidden = true; usar.hidden = true; disparar.hidden = false;
        }

        async function encender(deviceId) {
            apagar();
            modoVivo();
            disparar.disabled = true;
            estado.textContent = 'Encendiendo la cámara…';
            try {
                const nuevo = await navigator.mediaDevices.getUserMedia({
                    video: deviceId ? { deviceId: { exact: deviceId } } : { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } },
                    audio: false,
                });
                // Si cerraron la ventana mientras el navegador pedía permiso, se apaga de inmediato.
                if (cerrado) { nuevo.getTracks().forEach((t) => t.stop()); return; }
                flujo = nuevo;
                video.srcObject = flujo;
                await video.play();
                disparar.disabled = false;
                estado.textContent = 'Encuadra el documento o la evidencia y presiona «Tomar foto».';
                disparar.focus();
                const camaras = (await navigator.mediaDevices.enumerateDevices()).filter((x) => x.kind === 'videoinput');
                selCampo.hidden = camaras.length < 2;
                if (camaras.length > 1) {
                    const actual = flujo.getVideoTracks()[0].getSettings().deviceId;
                    sel.innerHTML = '';
                    camaras.forEach((c, i) => sel.add(new Option(c.label || `Cámara ${i + 1}`, c.deviceId, false, c.deviceId === actual)));
                }
            } catch (err) {
                if (cerrado) return;
                const motivo = {
                    NotAllowedError: 'El navegador no dio permiso para usar la cámara. Permítelo en el candado de la barra de direcciones.',
                    NotFoundError: 'No se encontró ninguna cámara conectada.',
                    NotReadableError: 'La cámara está ocupada por otro programa (Teams, Zoom…). Ciérralo e intenta de nuevo.',
                }[err && err.name];
                estado.textContent = motivo || 'No se pudo encender la cámara.';
            }
        }

        on(disparar, 'click', () => {
            const w = video.videoWidth, h = video.videoHeight;
            if (!w || !h) return;
            const canvas = document.createElement('canvas');
            canvas.width = w; canvas.height = h;
            canvas.getContext('2d').drawImage(video, 0, 0, w, h);
            canvas.toBlob((b) => {
                if (!b) { estado.textContent = 'No se pudo tomar la foto; intenta de nuevo.'; return; }
                blob = b;
                urlFoto = URL.createObjectURL(b);
                foto.src = urlFoto;
                foto.hidden = false; video.hidden = true;
                disparar.hidden = true; repetir.hidden = false; usar.hidden = false;
                estado.textContent = '¿Se ve bien? Úsala o repítela.';
                usar.focus();
            }, 'image/jpeg', 0.9);
        });
        on(repetir, 'click', () => { modoVivo(); estado.textContent = 'Encuadra y presiona «Tomar foto».'; disparar.focus(); });
        on(usar, 'click', () => {
            if (blob) alUsar(new File([blob], 'camara.jpg', { type: 'image/jpeg' }));
            d.close();
        });
        on(sel, 'change', () => encender(sel.value));
        d.querySelectorAll('[data-w-cerrar]').forEach((b) => on(b, 'click', () => d.close()));
        on(d, 'close', () => {
            cerrado = true;
            apagar();
            if (urlFoto) URL.revokeObjectURL(urlFoto);
            ctrl.abort();
        });

        d.showModal();
        encender();
    }

    function arrancar() {
        document.querySelectorAll('[data-foto-captura]').forEach((el) => zonas.push(iniciar(el)));
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', arrancar);
    else arrancar();
})();
