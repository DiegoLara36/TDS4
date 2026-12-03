/**
 * Dinámica de Hospital (TDS4) — Lógica de Interfaz, Perillas SVG, Chart.js y AJAX (PySD + MySQL)
 */

(function () {
    "use strict";

    // =========================================================================
    // 1. Estado Global de la Aplicación
    // =========================================================================
    const rawDataEl = document.getElementById("initial-app-data");
    const initialPayload = rawDataEl ? JSON.parse(rawDataEl.textContent) : {};

    const state = {
        perillasConfig: (initialPayload.configPerillas && initialPayload.configPerillas.perillas) || [],
        controlTemporal: (initialPayload.configPerillas && initialPayload.configPerillas.control_temporal) || {
            tiempo_inicial: 0,
            tiempo_final: 90,
            paso_tiempo: 1,
        },
        estadoBd: (initialPayload.configPerillas && initialPayload.configPerillas.estado_bd) || {
            conectado: false,
            total_simulaciones: 0,
        },
        valoresPerillas: {},
        simulacionActual: initialPayload.simulacionInicial || null,
        simulacionesGuardadas: initialPayload.simulacionesGuardadas || [],
        semillaActual: 3,
        usarSemillaFija: true,
        variableAuxActiva: "tiempo_espera",
        mostrarCapacidadDeseada: true,
        debounceTimer: null,
        abortController: null,
    };

    const COLORES_PERILLAS = ["#06b6d4", "#10b981", "#f59e0b"];

    const METADATOS_AUXILIARES = {
        tiempo_espera: {
            titulo: "Tiempo de espera",
            unidad: "horas",
            color: "#f59e0b",
            relleno: "rgba(245, 158, 11, 0.16)",
            ecuacion: "Ecuación: (Acumulación de pacientes / Tasa de finalización de atención) × 24 — Ley de Little",
        },
        deficit_atencion: {
            titulo: "Déficit de atención (Déficit de capacidad)",
            unidad: "módulos",
            color: "#f43f5e",
            relleno: "rgba(244, 63, 94, 0.15)",
            ecuacion: "Ecuación: Capacidad deseada de atención − Capacidad de servicio",
        },
        capacidad_deseada_atencion: {
            titulo: "Capacidad deseada de atención",
            unidad: "módulos",
            color: "#38bdf8",
            relleno: "rgba(56, 189, 248, 0.15)",
            ecuacion: "Ecuación: Acumulación de pacientes / Tiempo objetivo de atención",
        },
        llegada_random: {
            titulo: "Llegada Random (Demanda estocástica con balking)",
            unidad: "pacientes/día",
            color: "#a78bfa",
            relleno: "rgba(167, 139, 250, 0.15)",
            ecuacion: "Ecuación: IF(Acumulación > 7, UNIFORM(4, 29), UNIFORM(12, 29))",
        },
        tasa_maxima_finalizacion: {
            titulo: "Tasa máxima de finalización",
            unidad: "pacientes/día",
            color: "#2dd4bf",
            relleno: "rgba(45, 212, 191, 0.15)",
            ecuacion: "Ecuación: Acumulación de pacientes / Tiempo mínimo de atención",
        },
        tasa_llegada_pacientes: {
            titulo: "Tasa de llegada de pacientes (Flujo de entrada)",
            unidad: "pacientes/día",
            color: "#818cf8",
            relleno: "rgba(129, 140, 248, 0.15)",
            ecuacion: "Flujo de entrada: Llegada Random",
        },
        tasa_finalizacion_atencion: {
            titulo: "Tasa de finalización de atención (Flujo de salida)",
            unidad: "pacientes/día",
            color: "#10b981",
            relleno: "rgba(16, 185, 129, 0.16)",
            ecuacion: "Flujo de salida: min(Tasa máxima de finalización, Capacidad de servicio)",
        },
        tasa_contratacion: {
            titulo: "Tasa de contratación (Flujo RR.HH.)",
            unidad: "módulos/día",
            color: "#06b6d4",
            relleno: "rgba(6, 182, 212, 0.16)",
            ecuacion: "Flujo de entrada RR.HH.: Déficit de capacidad / Tiempo para ajustar la fuerza laboral",
        },
        tasa_salida: {
            titulo: "Tasa de Salida (Reducción de capacidad)",
            unidad: "módulos/día",
            color: "#fb7185",
            relleno: "rgba(251, 113, 133, 0.15)",
            ecuacion: "Flujo de salida RR.HH.: IF(Déficit < 0, −Déficit / Tiempo ajuste, 0)",
        },
    };

    let chartAcumulacion = null;
    let chartCapacidad = null;
    let chartAuxiliar = null;

    // Geometría de arco para las perillas circulares SVG (270 grados: de 135° a 405°)
    const DIAL_RADIUS = 46;
    const DIAL_CIRCUMFERENCE = 2 * Math.PI * DIAL_RADIUS;
    const DIAL_ARC_LENGTH = DIAL_CIRCUMFERENCE * 0.75; // 270°

    // =========================================================================
    // 2. Navegación SPA en Barra Lateral
    // =========================================================================
    function inicializarNavegacion() {
        const botonesNav = document.querySelectorAll(".nav-btn[data-target]");
        const secciones = document.querySelectorAll(".section-view");

        function activarSeccion(targetId) {
            botonesNav.forEach((b) => {
                b.classList.toggle("active", b.dataset.target === targetId);
            });
            secciones.forEach((sec) => {
                sec.classList.toggle("active", sec.id === targetId);
            });

            if (targetId === "sec-graficos") {
                requestAnimationFrame(() => {
                    if (chartAcumulacion) chartAcumulacion.resize();
                    if (chartCapacidad) chartCapacidad.resize();
                    if (chartAuxiliar) chartAuxiliar.resize();
                });
            }
            window.scrollTo({ top: 0, behavior: "smooth" });
        }

        botonesNav.forEach((btn) => {
            btn.addEventListener("click", () => activarSeccion(btn.dataset.target));
        });

        document.querySelectorAll("[data-jump]").forEach((btn) => {
            btn.addEventListener("click", () => activarSeccion(btn.dataset.jump));
        });
    }

    // =========================================================================
    // 3. Filtro y Buscador de Tarjetas en Sección 2 (Variables)
    // =========================================================================
    function inicializarFiltroVariables() {
        const pills = document.querySelectorAll("[data-var-filter]");
        const inputBuscar = document.getElementById("input-buscar-variable");
        const bloquesCategoria = document.querySelectorAll("[data-category-section]");
        let filtroCat = "all";

        function aplicarFiltro() {
            const termino = ((inputBuscar && inputBuscar.value) || "").trim().toLowerCase();

            bloquesCategoria.forEach((bloque) => {
                const catBloque = bloque.dataset.categorySection;
                const tarjetas = bloque.querySelectorAll(".var-card");
                let visiblesEnBloque = 0;

                tarjetas.forEach((card) => {
                    const coincideCat = filtroCat === "all" || catBloque === filtroCat;
                    const coincideTexto = !termino || card.textContent.toLowerCase().includes(termino);
                    const mostrar = coincideCat && coincideTexto;
                    card.style.display = mostrar ? "flex" : "none";
                    if (mostrar) visiblesEnBloque += 1;
                });

                bloque.style.display = visiblesEnBloque > 0 ? "block" : "none";
            });
        }

        pills.forEach((pill) => {
            pill.addEventListener("click", () => {
                pills.forEach((p) => p.classList.remove("active"));
                pill.classList.add("active");
                filtroCat = pill.dataset.varFilter;
                aplicarFiltro();
            });
        });

        if (inputBuscar) {
            inputBuscar.addEventListener("input", aplicarFiltro);
        }
    }

    // =========================================================================
    // 4. Visores Interactivos de Diagramas (Zoom, Contraste y Modal)
    // =========================================================================
    function inicializarVisoresDiagramas() {
        document.querySelectorAll("[data-zoom-target]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const img = document.getElementById(btn.dataset.zoomTarget);
                if (!img) return;
                let escala = parseFloat(img.dataset.scale || "1");
                const accion = btn.dataset.zoomAction;
                if (accion === "in") escala = Math.min(2.6, +(escala + 0.2).toFixed(2));
                else if (accion === "out") escala = Math.max(0.6, +(escala - 0.2).toFixed(2));
                else escala = 1;

                img.dataset.scale = String(escala);
                img.style.transform = `scale(${escala})`;
            });
        });

        document.querySelectorAll("[data-contrast-target]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const vp = document.getElementById(btn.dataset.contrastTarget);
                if (vp) vp.classList.toggle("dark-invert");
            });
        });

        const modalDiagrama = document.getElementById("modal-diagrama");
        const imgModal = document.getElementById("img-modal-ampliada");
        const tituloModal = document.getElementById("titulo-modal-diagrama");

        function abrirModalImagen(src, titulo) {
            if (!modalDiagrama || !imgModal) return;
            imgModal.src = src;
            if (tituloModal) tituloModal.textContent = titulo || "Vista Ampliada del Diagrama";
            modalDiagrama.classList.add("open");
        }

        document.querySelectorAll("[data-modal-img]").forEach((btn) => {
            btn.addEventListener("click", () => {
                abrirModalImagen(btn.dataset.modalImg, btn.dataset.modalTitle);
            });
        });

        ["img-forrester", "img-causal"].forEach((id) => {
            const img = document.getElementById(id);
            if (img) {
                img.addEventListener("click", () => {
                    abrirModalImagen(img.src, img.alt);
                });
            }
        });

        document.querySelectorAll("[data-close-modal]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const m = document.getElementById(btn.dataset.closeModal);
                if (m) m.classList.remove("open");
            });
        });

        document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
            backdrop.addEventListener("click", (ev) => {
                if (ev.target === backdrop) backdrop.classList.remove("open");
            });
        });

        document.addEventListener("keydown", (ev) => {
            if (ev.key === "Escape") {
                document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
            }
        });
    }

    // =========================================================================
    // 5. Construcción e Interacción de las 3 Perillas (SVG Dial + Slider)
    // =========================================================================
    function renderizarPerillas() {
        const contenedor = document.getElementById("contenedor-perillas");
        if (!contenedor) return;
        contenedor.innerHTML = "";

        state.perillasConfig.forEach((perilla, idx) => {
            const clave = perilla.nombre_variable_pysd;
            const color = COLORES_PERILLAS[idx % COLORES_PERILLAS.length];
            const valInicial =
                state.simulacionActual &&
                state.simulacionActual.parametros_usados &&
                state.simulacionActual.parametros_usados[clave] !== undefined
                    ? Number(state.simulacionActual.parametros_usados[clave])
                    : Number(perilla.valor_defecto);

            state.valoresPerillas[clave] = valInicial;

            const card = document.createElement("div");
            card.className = "knob-card";
            card.innerHTML = `
                <div class="knob-label">${perilla.nombre_mostrar}</div>
                <div class="knob-sub">${perilla.subtitulo || ""}</div>
                <div class="dial-wrapper" data-dial-key="${clave}" title="Arrastre verticalmente o use la barra deslizante">
                    <svg class="dial-svg" viewBox="0 0 120 120">
                        <circle
                            class="dial-track"
                            cx="60" cy="60" r="${DIAL_RADIUS}"
                            stroke-dasharray="${DIAL_ARC_LENGTH} ${DIAL_CIRCUMFERENCE}"
                            transform="rotate(135 60 60)"
                        ></circle>
                        <circle
                            class="dial-progress"
                            id="dial-arc-${clave}"
                            cx="60" cy="60" r="${DIAL_RADIUS}"
                            stroke="${color}"
                            stroke-dasharray="${DIAL_ARC_LENGTH} ${DIAL_CIRCUMFERENCE}"
                            stroke-dashoffset="${DIAL_ARC_LENGTH}"
                            transform="rotate(135 60 60)"
                        ></circle>
                    </svg>
                    <div class="dial-center-readout">
                        <span class="dial-number" id="dial-val-${clave}">${formatearValorPerilla(valInicial, perilla.decimales)}</span>
                        <span class="dial-unit">${perilla.unidad}</span>
                    </div>
                </div>
                <input
                    type="range"
                    class="knob-slider"
                    id="slider-${clave}"
                    min="${perilla.valor_minimo}"
                    max="${perilla.valor_maximo}"
                    step="${perilla.paso_slider}"
                    value="${valInicial}"
                    style="accent-color:${color};"
                    aria-label="${perilla.nombre_mostrar}"
                />
                <div class="knob-limits">
                    <span>Mín: ${perilla.valor_minimo}</span>
                    <span>Def: ${perilla.valor_defecto}</span>
                    <span>Máx: ${perilla.valor_maximo}</span>
                </div>
            `;
            contenedor.appendChild(card);

            actualizarVisualPerilla(clave, valInicial, false);

            const slider = card.querySelector(`#slider-${clave}`);
            slider.addEventListener("input", (e) => {
                const nuevoVal = parseFloat(e.target.value);
                actualizarVisualPerilla(clave, nuevoVal, false);
                programarSimulacionEnVivo();
            });

            // Soporte de arrastre directo sobre el dial circular SVG
            const dialEl = card.querySelector(".dial-wrapper");
            habilitarArrastreDial(dialEl, perilla);
        });
    }

    function habilitarArrastreDial(dialEl, perilla) {
        let arrastrando = false;
        let inicioY = 0;
        let valorInicio = 0;
        const clave = perilla.nombre_variable_pysd;
        const rango = Number(perilla.valor_maximo) - Number(perilla.valor_minimo);

        dialEl.style.cursor = "ns-resize";

        dialEl.addEventListener("pointerdown", (ev) => {
            arrastrando = true;
            inicioY = ev.clientY;
            valorInicio = Number(state.valoresPerillas[clave]);
            dialEl.setPointerCapture(ev.pointerId);
        });

        dialEl.addEventListener("pointermove", (ev) => {
            if (!arrastrando) return;
            const deltaY = inicioY - ev.clientY;
            const paso = Number(perilla.paso_slider) || 0.01;
            const bruto = valorInicio + (deltaY / 130) * rango;
            const cuantizado = Math.round(bruto / paso) * paso;
            const acotado = Math.max(
                Number(perilla.valor_minimo),
                Math.min(Number(perilla.valor_maximo), cuantizado)
            );
            actualizarVisualPerilla(clave, acotado, true);
            programarSimulacionEnVivo();
        });

        const finalizar = () => {
            arrastrando = false;
        };
        dialEl.addEventListener("pointerup", finalizar);
        dialEl.addEventListener("pointercancel", finalizar);
    }

    function formatearValorPerilla(valor, decimales) {
        const dec = typeof decimales === "number" ? decimales : 2;
        return Number(valor).toFixed(dec);
    }

    function actualizarVisualPerilla(clave, valor, actualizarSlider) {
        const meta = state.perillasConfig.find((p) => p.nombre_variable_pysd === clave);
        if (!meta) return;

        const min = Number(meta.valor_minimo);
        const max = Number(meta.valor_maximo);
        const limpio = Math.max(min, Math.min(max, Number(valor)));
        state.valoresPerillas[clave] = limpio;

        const proporción = max > min ? (limpio - min) / (max - min) : 0;
        const dashOffset = DIAL_ARC_LENGTH * (1 - proporción);

        const arco = document.getElementById(`dial-arc-${clave}`);
        if (arco) {
            arco.style.strokeDashoffset = String(dashOffset);
        }

        const textoVal = document.getElementById(`dial-val-${clave}`);
        if (textoVal) {
            textoVal.textContent = formatearValorPerilla(limpio, meta.decimales);
        }

        if (actualizarSlider) {
            const slider = document.getElementById(`slider-${clave}`);
            if (slider) slider.value = String(limpio);
        }
    }

    // =========================================================================
    // 6. Ejecución AJAX en Vivo contra Flask + PySD (/api/simular)
    // =========================================================================
    function programarSimulacionEnVivo() {
        if (state.debounceTimer) clearTimeout(state.debounceTimer);
        state.debounceTimer = setTimeout(() => {
            ejecutarSimulacionRemota();
        }, 110);
    }

    async function ejecutarSimulacionRemota() {
        if (state.abortController) {
            state.abortController.abort();
        }
        state.abortController = new AbortController();

        const payload = {
            ...state.valoresPerillas,
            usar_semilla: state.usarSemillaFija,
            semilla: state.semillaActual,
        };

        try {
            const resp = await fetch("/api/simular", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
                signal: state.abortController.signal,
            });
            const data = await resp.json();
            if (!resp.ok || !data.ok) {
                throw new Error(data.error || "Error al recalcular el modelo PySD.");
            }
            aplicarResultadoSimulacion(data, false);
        } catch (err) {
            if (err.name === "AbortError") return;
            mostrarToast(err.message || "Error de conexión con el servidor Flask.", "error");
        }
    }

    // =========================================================================
    // 7. Renderizado de KPIs y Gráficos Interactivos (Chart.js + Respaldo 2D)
    // =========================================================================
    function aplicarResultadoSimulacion(datosSim, sincronizarSliders) {
        if (!datosSim || !datosSim.series) return;
        state.simulacionActual = datosSim;

        const badgeOrigen = document.getElementById("badge-modo-simulacion");
        if (badgeOrigen && datosSim.origen) {
            badgeOrigen.textContent = `Origen actual: ${datosSim.origen}`;
        }

        if (sincronizarSliders && datosSim.parametros_usados) {
            state.perillasConfig.forEach((p) => {
                const clave = p.nombre_variable_pysd;
                if (datosSim.parametros_usados[clave] !== undefined) {
                    actualizarVisualPerilla(clave, datosSim.parametros_usados[clave], true);
                }
            });
        }

        actualizarTarjetasKpi(datosSim.kpis);
        renderizarGraficosPrincipales(datosSim.series);
        renderizarGraficoAuxiliar(datosSim.series);
    }

    function actualizarTarjetasKpi(kpis) {
        if (!kpis) return;
        const setTxt = (id, txt) => {
            const el = document.getElementById(id);
            if (el) el.textContent = txt;
        };

        setTxt("kpi-cola-max", `${kpis.cola_maxima.toFixed(1)} pac.`);
        setTxt(
            "kpi-cola-sub",
            `Día pico: d${kpis.dia_pico_cola} · Prom: ${kpis.cola_promedio.toFixed(1)} · Final: ${kpis.cola_final.toFixed(1)}`
        );

        setTxt("kpi-capacidad-fin", `${kpis.capacidad_final.toFixed(2)} mód.`);
        setTxt(
            "kpi-capacidad-sub",
            `Inicial: ${kpis.capacidad_inicial.toFixed(1)} · Pico máx: ${kpis.capacidad_maxima.toFixed(2)} mód.`
        );

        setTxt("kpi-espera-prom", `${kpis.espera_promedio_horas.toFixed(1)} h`);
        setTxt(
            "kpi-espera-sub",
            `Pico: ${kpis.espera_maxima_horas.toFixed(1)} h (d${kpis.dia_pico_espera}) · Final: ${kpis.espera_final_horas.toFixed(1)} h`
        );

        setTxt("kpi-dias-balking", `${kpis.dias_balking} días`);
        setTxt("kpi-deficit-sub", `Déficit máx RR.HH.: ${kpis.deficit_maximo.toFixed(2)} módulos`);
    }

    function opcionesBaseChart(unidadY) {
        return {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: "index",
                intersect: false,
            },
            animation: {
                duration: 240,
            },
            plugins: {
                legend: {
                    labels: {
                        color: "#cbd5e1",
                        font: { family: "Inter, sans-serif", size: 12 },
                        boxWidth: 14,
                        usePointStyle: true,
                    },
                },
                tooltip: {
                    backgroundColor: "rgba(15, 23, 42, 0.95)",
                    titleColor: "#f8fafc",
                    bodyColor: "#e2e8f0",
                    borderColor: "#334155",
                    borderWidth: 1,
                    padding: 10,
                    callbacks: {
                        title: (items) => (items.length ? `Día ${items[0].label}` : ""),
                    },
                },
            },
            scales: {
                x: {
                    title: {
                        display: true,
                        text: "Horizonte de Simulación (Días)",
                        color: "#94a3b8",
                        font: { size: 11, weight: "600" },
                    },
                    ticks: { color: "#64748b", maxTicksLimit: 10 },
                    grid: { color: "rgba(31, 41, 55, 0.6)" },
                },
                y: {
                    title: {
                        display: true,
                        text: unidadY,
                        color: "#94a3b8",
                        font: { size: 11, weight: "600" },
                    },
                    ticks: { color: "#94a3b8" },
                    grid: { color: "rgba(31, 41, 55, 0.75)" },
                },
            },
        };
    }

    function renderizarGraficosPrincipales(series) {
        const labels = series.tiempo || [];
        const cola = series.acumulacion_pacientes || [];
        const umbralBalking = labels.map(() => 7);
        const capServicio = series.capacidad_servicio || [];
        const capDeseada = series.capacidad_deseada_atencion || [];

        const canvasAcum = document.getElementById("chart-acumulacion");
        const canvasCap = document.getElementById("chart-capacidad");

        if (typeof window.Chart === "undefined") {
            dibujarCanvasRespaldo(canvasAcum, labels, cola, "#06b6d4", "Pacientes");
            dibujarCanvasRespaldo(canvasCap, labels, capServicio, "#10b981", "Módulos");
            return;
        }

        // 1. Gráfico Stock: Acumulación de pacientes
        if (!chartAcumulacion && canvasAcum) {
            chartAcumulacion = new Chart(canvasAcum, {
                type: "line",
                data: {
                    labels,
                    datasets: [
                        {
                            label: "Acumulación de pacientes",
                            data: cola,
                            borderColor: "#06b6d4",
                            backgroundColor: "rgba(6, 182, 212, 0.16)",
                            borderWidth: 2.5,
                            pointRadius: 0,
                            pointHoverRadius: 4,
                            fill: true,
                            tension: 0.25,
                        },
                        {
                            label: "Umbral congestión / Balking (7 pac.)",
                            data: umbralBalking,
                            borderColor: "#f59e0b",
                            borderDash: [6, 5],
                            borderWidth: 1.6,
                            pointRadius: 0,
                            fill: false,
                        },
                    ],
                },
                options: opcionesBaseChart("Pacientes en cola"),
            });
        } else if (chartAcumulacion) {
            chartAcumulacion.data.labels = labels;
            chartAcumulacion.data.datasets[0].data = cola;
            chartAcumulacion.data.datasets[1].data = umbralBalking;
            chartAcumulacion.update("none");
        }

        // 2. Gráfico Stock: Capacidad de servicio
        const datasetsCap = [
            {
                label: "Capacidad de servicio activa",
                data: capServicio,
                borderColor: "#10b981",
                backgroundColor: "rgba(16, 185, 129, 0.16)",
                borderWidth: 2.5,
                pointRadius: 0,
                pointHoverRadius: 4,
                fill: true,
                tension: 0.25,
            },
        ];

        if (state.mostrarCapacidadDeseada) {
            datasetsCap.push({
                label: "Capacidad deseada de atención",
                data: capDeseada,
                borderColor: "#94a3b8",
                borderDash: [5, 4],
                borderWidth: 1.6,
                pointRadius: 0,
                fill: false,
                tension: 0.22,
            });
        }

        if (!chartCapacidad && canvasCap) {
            chartCapacidad = new Chart(canvasCap, {
                type: "line",
                data: {
                    labels,
                    datasets: datasetsCap,
                },
                options: opcionesBaseChart("Módulos / Equipos operativos"),
            });
        } else if (chartCapacidad) {
            chartCapacidad.data.labels = labels;
            chartCapacidad.data.datasets = datasetsCap;
            chartCapacidad.update("none");
        }
    }

    function renderizarGraficoAuxiliar(series) {
        const clave = state.variableAuxActiva;
        const meta = METADATOS_AUXILIARES[clave] || METADATOS_AUXILIARES.tiempo_espera;
        const labels = series.tiempo || [];
        const datos = series[clave] || [];

        // Actualizar subtítulo de ecuación y estadísticas rápidas
        const descEl = document.getElementById("aux-descripcion-activa");
        if (descEl) descEl.textContent = meta.ecuacion;

        if (datos.length > 0) {
            const min = Math.min(...datos);
            const max = Math.max(...datos);
            const avg = datos.reduce((a, b) => a + b, 0) / datos.length;
            const fin = datos[datos.length - 1];

            document.getElementById("aux-stat-min").textContent = `${min.toFixed(2)} ${meta.unidad}`;
            document.getElementById("aux-stat-avg").textContent = `${avg.toFixed(2)} ${meta.unidad}`;
            document.getElementById("aux-stat-max").textContent = `${max.toFixed(2)} ${meta.unidad}`;
            document.getElementById("aux-stat-end").textContent = `${fin.toFixed(2)} ${meta.unidad}`;
        }

        const canvasAux = document.getElementById("chart-auxiliar");
        if (typeof window.Chart === "undefined") {
            dibujarCanvasRespaldo(canvasAux, labels, datos, meta.color, meta.unidad);
            return;
        }

        if (!chartAuxiliar && canvasAux) {
            chartAuxiliar = new Chart(canvasAux, {
                type: "line",
                data: {
                    labels,
                    datasets: [
                        {
                            label: `${meta.titulo} (${meta.unidad})`,
                            data: datos,
                            borderColor: meta.color,
                            backgroundColor: meta.relleno,
                            borderWidth: 2.4,
                            pointRadius: 1.5,
                            pointHoverRadius: 5,
                            fill: true,
                            tension: 0.2,
                        },
                    ],
                },
                options: opcionesBaseChart(meta.unidad),
            });
        } else if (chartAuxiliar) {
            chartAuxiliar.data.labels = labels;
            chartAuxiliar.data.datasets[0].label = `${meta.titulo} (${meta.unidad})`;
            chartAuxiliar.data.datasets[0].data = datos;
            chartAuxiliar.data.datasets[0].borderColor = meta.color;
            chartAuxiliar.data.datasets[0].backgroundColor = meta.relleno;
            chartAuxiliar.options.scales.y.title.text = meta.unidad;
            chartAuxiliar.update("none");
        }
    }

    // Respaldo nativo Canvas 2D si el navegador opera sin acceso al CDN de Chart.js
    function dibujarCanvasRespaldo(canvas, xs, ys, color, etiquetaY) {
        if (!canvas || !ys.length) return;
        const rect = canvas.parentElement.getBoundingClientRect();
        canvas.width = Math.max(320, rect.width);
        canvas.height = Math.max(240, rect.height);
        const ctx = canvas.getContext("2d");
        const pad = { l: 54, r: 18, t: 20, b: 34 };
        const w = canvas.width - pad.l - pad.r;
        const h = canvas.height - pad.t - pad.b;
        const minY = Math.min(0, ...ys);
        const maxY = Math.max(...ys, minY + 1);

        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.strokeStyle = "#1f2937";
        ctx.strokeRect(pad.l, pad.t, w, h);

        ctx.beginPath();
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.2;
        ys.forEach((v, i) => {
            const x = pad.l + (i / Math.max(1, ys.length - 1)) * w;
            const y = pad.t + h - ((v - minY) / (maxY - minY)) * h;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        });
        ctx.stroke();

        ctx.fillStyle = "#94a3b8";
        ctx.font = "11px Inter, sans-serif";
        ctx.fillText(`${maxY.toFixed(1)} ${etiquetaY}`, 6, pad.t + 10);
        ctx.fillText(`${minY.toFixed(1)}`, 6, pad.t + h);
    }

    // =========================================================================
    // 8. Controles del Simulador y Persistencia en MySQL (tallerpc4)
    // =========================================================================
    function inicializarControlesSimulador() {
        const chkSemilla = document.getElementById("chk-semilla-fija");
        const btnNuevaSemilla = document.getElementById("btn-nueva-semilla");
        const btnReset = document.getElementById("btn-reset-perillas");
        const chkDeseada = document.getElementById("chk-mostrar-deseada");
        const selectAux = document.getElementById("select-auxiliar");
        const chipsAux = document.querySelectorAll("[data-aux-key]");

        if (chkSemilla) {
            chkSemilla.addEventListener("change", () => {
                state.usarSemillaFija = chkSemilla.checked;
                ejecutarSimulacionRemota();
            });
        }

        if (btnNuevaSemilla) {
            btnNuevaSemilla.addEventListener("click", () => {
                state.semillaActual = Math.floor(Math.random() * 90000) + 10;
                ejecutarSimulacionRemota();
                mostrarToast(`Nueva secuencia estocástica aplicada (semilla #${state.semillaActual}).`, "info");
            });
        }

        if (btnReset) {
            btnReset.addEventListener("click", () => {
                state.semillaActual = 3;
                state.perillasConfig.forEach((p) => {
                    actualizarVisualPerilla(p.nombre_variable_pysd, p.valor_defecto, true);
                });
                ejecutarSimulacionRemota();
                mostrarToast("Perillas restablecidas a sus valores iniciales del modelo.", "info");
            });
        }

        if (chkDeseada) {
            chkDeseada.addEventListener("change", () => {
                state.mostrarCapacidadDeseada = chkDeseada.checked;
                if (state.simulacionActual) {
                    renderizarGraficosPrincipales(state.simulacionActual.series);
                }
            });
        }

        function seleccionarVariableAuxiliar(clave) {
            state.variableAuxActiva = clave;
            if (selectAux && selectAux.value !== clave) {
                selectAux.value = clave;
            }
            chipsAux.forEach((c) => {
                c.classList.toggle("active", c.dataset.auxKey === clave);
            });
            if (state.simulacionActual) {
                renderizarGraficoAuxiliar(state.simulacionActual.series);
            }
        }

        if (selectAux) {
            selectAux.addEventListener("change", () => seleccionarVariableAuxiliar(selectAux.value));
        }

        chipsAux.forEach((chip) => {
            chip.addEventListener("click", () => seleccionarVariableAuxiliar(chip.dataset.auxKey));
        });
    }

    function actualizarSelectorSimulacionesBD(lista, estadoBdOpcional) {
        if (Array.isArray(lista)) {
            state.simulacionesGuardadas = lista;
        }
        if (estadoBdOpcional) {
            state.estadoBd = estadoBdOpcional;
            sincronizarIndicadoresBD();
        }

        const selectEl = document.getElementById("select-simulaciones-bd");
        const bannerVacio = document.getElementById("estado-vacio-simulaciones");
        const btnCargar = document.getElementById("btn-cargar-seleccionada");
        const btnEliminar = document.getElementById("btn-eliminar-seleccionada");

        if (!selectEl) return;
        selectEl.innerHTML = "";

        if (!state.simulacionesGuardadas.length) {
            const opt = document.createElement("option");
            opt.value = "";
            opt.textContent = "— Sin simulaciones registradas en tallerpc4 —";
            selectEl.appendChild(opt);
            selectEl.disabled = true;
            if (bannerVacio) bannerVacio.style.display = "block";
            if (btnCargar) btnCargar.disabled = true;
            if (btnEliminar) btnEliminar.disabled = true;
            return;
        }

        selectEl.disabled = false;
        if (bannerVacio) bannerVacio.style.display = "none";
        if (btnCargar) btnCargar.disabled = false;
        if (btnEliminar) btnEliminar.disabled = false;

        state.simulacionesGuardadas.forEach((sim) => {
            const opt = document.createElement("option");
            opt.value = String(sim.id_simulacion);
            opt.textContent = `#${sim.id_simulacion} · ${sim.nombre_simulacion} (Obj: ${sim.tiempo_objetivo_atencion}d, RRHH: ${sim.tiempo_ajustar_fuerza_laboral}d, Mín: ${sim.tiempo_minimo_atencion}d)`;
            selectEl.appendChild(opt);
        });
    }

    function sincronizarIndicadoresBD() {
        const conectado = Boolean(state.estadoBd && state.estadoBd.conectado);
        const total = (state.estadoBd && state.estadoBd.total_simulaciones) || state.simulacionesGuardadas.length;

        const dot = document.getElementById("db-status-dot");
        if (dot) {
            dot.classList.toggle("online", conectado);
            dot.classList.toggle("offline", !conectado);
        }

        const title = document.getElementById("db-status-title");
        if (title) {
            title.textContent = conectado ? "MySQL Conectado" : "Modo Autónomo PySD";
        }

        const sub = document.getElementById("db-status-sub");
        if (sub) {
            sub.textContent = `BD: tallerpc4 (${total} guardadas)`;
        }

        const chipSql = document.getElementById("chip-sql-panel");
        if (chipSql) {
            chipSql.textContent = conectado ? "SQL Online" : "SQL Offline";
            chipSql.className = `chip ${conectado ? "chip-emerald" : "chip-amber"}`;
        }
    }

    function inicializarPersistenciaBD() {
        const modalGuardar = document.getElementById("modal-guardar-bd");
        const btnAbrirGuardar = document.getElementById("btn-abrir-guardar");
        const formGuardar = document.getElementById("form-guardar-simulacion");
        const inputNombre = document.getElementById("input-nombre-sim");
        const inputDesc = document.getElementById("input-desc-sim");
        const resumenGuardar = document.getElementById("resumen-parametros-guardar");
        const selectSim = document.getElementById("select-simulaciones-bd");
        const btnCargar = document.getElementById("btn-cargar-seleccionada");
        const btnEliminar = document.getElementById("btn-eliminar-seleccionada");

        if (btnAbrirGuardar && modalGuardar) {
            btnAbrirGuardar.addEventListener("click", () => {
                const tObj = Number(state.valoresPerillas.tiempo_objetivo_de_atencion || 1.5).toFixed(2);
                const tAj = Number(state.valoresPerillas.tiempo_para_ajutsar_la_fuerza_laboral || 20).toFixed(1);
                const tMin = Number(state.valoresPerillas.tiempo_minimo_de_atencion || 0.33).toFixed(2);

                if (resumenGuardar) {
                    resumenGuardar.innerHTML = `
                        <span class="eq-label">Parámetros que se almacenarán en tallerpc4</span>
                        Tiempo objetivo = ${tObj} d · Ajuste fuerza laboral = ${tAj} d · Tiempo mín. atención = ${tMin} d (91 pasos temporales)
                    `;
                }
                if (inputNombre && !inputNombre.value.trim()) {
                    inputNombre.value = `Escenario Hospital (Obj ${tObj}d · Ajuste ${tAj}d)`;
                }
                modalGuardar.classList.add("open");
                if (inputNombre) inputNombre.focus();
            });
        }

        if (formGuardar) {
            formGuardar.addEventListener("submit", async (ev) => {
                ev.preventDefault();
                const nombre = (inputNombre.value || "").trim();
                const descripcion = (inputDesc.value || "").trim();
                if (!nombre) {
                    mostrarToast("Ingrese un nombre para la simulación.", "error");
                    return;
                }

                const btnSubmit = document.getElementById("btn-confirmar-guardado");
                if (btnSubmit) btnSubmit.disabled = true;

                try {
                    const resp = await fetch("/api/simulaciones", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            nombre_simulacion: nombre,
                            descripcion: descripcion,
                            parametros: {
                                ...state.valoresPerillas,
                                ...state.controlTemporal,
                            },
                            series: state.simulacionActual ? state.simulacionActual.series : null,
                        }),
                    });
                    const data = await resp.json();
                    if (!resp.ok || !data.ok) {
                        throw new Error(data.error || "No se pudo guardar en MySQL.");
                    }

                    actualizarSelectorSimulacionesBD(data.simulaciones, data.estado_bd);
                    if (selectSim && data.simulacion && data.simulacion.id_simulacion) {
                        selectSim.value = String(data.simulacion.id_simulacion);
                    }
                    inputNombre.value = "";
                    inputDesc.value = "";
                    modalGuardar.classList.remove("open");
                    mostrarToast(data.mensaje || "Simulación almacenada en MySQL.", "success");
                } catch (err) {
                    mostrarToast(err.message || "Error guardando en MySQL.", "error");
                } finally {
                    if (btnSubmit) btnSubmit.disabled = false;
                }
            });
        }

        async function cargarDesdeBD() {
            if (!selectSim || !selectSim.value) return;
            const idSim = selectSim.value;
            try {
                const resp = await fetch(`/api/simulaciones/${encodeURIComponent(idSim)}`);
                const data = await resp.json();
                if (!resp.ok || !data.ok) {
                    throw new Error(data.error || "No se pudo cargar la simulación.");
                }
                aplicarResultadoSimulacion(data, true);
                mostrarToast(
                    `Cargada simulación #${data.cabecera.id_simulacion}: "${data.cabecera.nombre_simulacion}"`,
                    "success"
                );
            } catch (err) {
                mostrarToast(err.message || "Error al cargar desde MySQL.", "error");
            }
        }

        if (btnCargar) {
            btnCargar.addEventListener("click", cargarDesdeBD);
        }

        if (selectSim) {
            selectSim.addEventListener("change", cargarDesdeBD);
        }

        if (btnEliminar) {
            btnEliminar.addEventListener("click", async () => {
                if (!selectSim || !selectSim.value) return;
                const idSim = selectSim.value;
                try {
                    const resp = await fetch(`/api/simulaciones/${encodeURIComponent(idSim)}`, {
                        method: "DELETE",
                    });
                    const data = await resp.json();
                    if (!resp.ok || !data.ok) {
                        throw new Error(data.error || "No se pudo eliminar la simulación.");
                    }
                    actualizarSelectorSimulacionesBD(data.simulaciones, data.estado_bd);
                    mostrarToast(data.mensaje || "Simulación eliminada.", "info");
                } catch (err) {
                    mostrarToast(err.message || "Error eliminando simulación.", "error");
                }
            });
        }
    }

    // =========================================================================
    // 9. Notificaciones Toast
    // =========================================================================
    function mostrarToast(mensaje, tipo) {
        const cont = document.getElementById("toast-container");
        if (!cont) return;
        const toast = document.createElement("div");
        toast.className = `toast ${tipo || "info"}`;
        toast.textContent = mensaje;
        cont.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = "0";
            toast.style.transition = "opacity 0.25s ease";
            setTimeout(() => toast.remove(), 260);
        }, 3600);
    }

    // =========================================================================
    // 10. Arranque Inicial
    // =========================================================================
    document.addEventListener("DOMContentLoaded", () => {
        inicializarNavegacion();
        inicializarFiltroVariables();
        inicializarVisoresDiagramas();
        renderizarPerillas();
        inicializarControlesSimulador();
        actualizarSelectorSimulacionesBD(state.simulacionesGuardadas, state.estadoBd);
        inicializarPersistenciaBD();

        if (state.simulacionActual) {
            aplicarResultadoSimulacion(state.simulacionActual, false);
        } else {
            ejecutarSimulacionRemota();
        }
    });
})();
