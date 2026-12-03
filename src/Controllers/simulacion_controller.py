"""
Controlador principal (MVC) para el Simulador de Dinámica de Hospital.
Orquesta la traducción/carga del modelo PySD (`Hospitalatencion.mdl` -> `Hospitalatencion.py`),
la extracción automática de límites/valores nativos, la fusión resiliente con MySQL (`tallerpc4`),
la ejecución de corridas dinámicas y el almacenamiento/recuperación de escenarios.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional
import logging
import math
import threading

import numpy as np
import pysd

from Connection.conexion import ConexionMySQL
from src.Models.simulacion_model import SimulacionModel

logger = logging.getLogger(__name__)


class SimulacionController:
    """Orquestador central entre PySD (`Hospitalatencion.py`), MySQL (`tallerpc4`) y Flask."""

    _lock = threading.Lock()
    _modelo_pysd: Optional[Any] = None
    _metadatos_nativos: Dict[str, Dict[str, Any]] = {}
    _control_nativo: Dict[str, float] = {
        "tiempo_inicial": 0.0,
        "tiempo_final": 90.0,
        "paso_tiempo": 1.0,
    }

    RUTA_RAIZ = Path(__file__).resolve().parent.parent.parent
    RUTA_MDL = RUTA_RAIZ / "static" / "vensim" / "Hospitalatencion.mdl"
    RUTA_PY = RUTA_RAIZ / "static" / "vensim" / "Hospitalatencion.py"

    # Metadatos descriptivos de las 3 perillas de política hospitalaria
    DEFINICION_PERILLAS = [
        {
            "clave_pysd": "tiempo_objetivo_de_atencion",
            "clave_sql": "tiempo_objetivo_atencion",
            "nombre_mostrar": "Tiempo objetivo de atención",
            "subtitulo": "Meta institucional de tolerancia máxima en espera",
            "unidad": "días",
            "paso_slider": 0.05,
            "decimales": 2,
            "respaldo": {"defecto": 1.5, "minimo": 0.5, "maximo": 2.0},
        },
        {
            "clave_pysd": "tiempo_para_ajutsar_la_fuerza_laboral",
            "clave_sql": "tiempo_ajustar_fuerza_laboral",
            "nombre_mostrar": "Tiempo para ajustar la fuerza laboral",
            "subtitulo": "Retardo administrativo CAS / Servicios Complementarios",
            "unidad": "días",
            "paso_slider": 0.5,
            "decimales": 1,
            "respaldo": {"defecto": 20.0, "minimo": 2.0, "maximo": 40.0},
        },
        {
            "clave_pysd": "tiempo_minimo_de_atencion",
            "clave_sql": "tiempo_minimo_atencion",
            "nombre_mostrar": "Tiempo mínimo de atención",
            "subtitulo": "Duración clínica estándar por protocolo médico",
            "unidad": "días",
            "paso_slider": 0.01,
            "decimales": 2,
            "respaldo": {"defecto": 0.33, "minimo": 0.02, "maximo": 0.5},
        },
    ]

    # Mapeo exacto: Clave interna/SQL -> Nombre Real en Vensim / PySD DataFrame
    MAPEO_COLUMNAS_PYSD = {
        "acumulacion_pacientes": "Acumulacion de pacientes",
        "capacidad_servicio": "Capacidad de servicio",
        "tasa_llegada_pacientes": "Tasa de llegada de pacientes",
        "tasa_finalizacion_atencion": "Tasa de finalizacion de atencion",
        "tasa_contratacion": "Tasa de contratacion",
        "tasa_salida": "Tasa de Salida",
        "llegada_random": "Llegada Random",
        "tasa_maxima_finalizacion": "Tasa maxima de finalizacion",
        "tiempo_espera": "Tiempo de espera",
        "capacidad_deseada_atencion": "Capacidad deseada de atencion",
        "deficit_atencion": "Deficit de capacidad",
    }

    @classmethod
    def inicializar_motor(cls) -> None:
        """
        Garantiza que `Hospitalatencion.py` exista (generándolo desde `.mdl` si hace falta),
        carga el modelo PySD en memoria y extrae sus valores por defecto y límites nativos
        antes de que cualquier corrida modifique el estado interno.
        """
        with cls._lock:
            if cls._modelo_pysd is not None:
                return

            if not cls.RUTA_PY.exists():
                logger.info("Traduciendo modelo Vensim %s -> %s", cls.RUTA_MDL, cls.RUTA_PY)
                modelo = pysd.read_vensim(str(cls.RUTA_MDL))
            else:
                modelo = pysd.load(str(cls.RUTA_PY))

            # Extraer controles temporales nativos directamente desde Hospitalatencion.py
            try:
                cls._control_nativo = {
                    "tiempo_inicial": float(modelo.components.initial_time()),
                    "tiempo_final": float(modelo.components.final_time()),
                    "paso_tiempo": float(modelo.components.time_step()),
                }
            except Exception as exc:
                logger.warning("Usando control temporal de respaldo: %s", exc)

            # Extraer límites y valores iniciales exactos desde modelo.doc y modelo.components
            doc_df = modelo.doc
            limites_por_pyname: Dict[str, Any] = {}
            unidades_por_pyname: Dict[str, Optional[str]] = {}
            if doc_df is not None and not doc_df.empty:
                for _, fila in doc_df.iterrows():
                    py_name = str(fila.get("Py Name", "")).strip()
                    if py_name:
                        limites_por_pyname[py_name] = fila.get("Limits")
                        unidades_por_pyname[py_name] = fila.get("Units")

            for item in cls.DEFINICION_PERILLAS:
                clave = item["clave_pysd"]
                respaldo = item["respaldo"]

                valor_defecto = respaldo["defecto"]
                try:
                    fn_comp = getattr(modelo.components, clave, None)
                    if callable(fn_comp):
                        valor_defecto = float(fn_comp())
                except Exception:
                    pass

                val_min = respaldo["minimo"]
                val_max = respaldo["maximo"]
                limites = limites_por_pyname.get(clave)
                if isinstance(limites, (tuple, list)) and len(limites) == 2:
                    if limites[0] is not None and not math.isnan(float(limites[0])):
                        val_min = float(limites[0])
                    if limites[1] is not None and not math.isnan(float(limites[1])):
                        val_max = float(limites[1])

                unidad_doc = unidades_por_pyname.get(clave)
                unidad_final = (
                    str(unidad_doc)
                    if unidad_doc and str(unidad_doc).lower() != "none"
                    else item["unidad"]
                )

                cls._metadatos_nativos[clave] = {
                    "nombre_variable_pysd": clave,
                    "clave_sql": item["clave_sql"],
                    "nombre_mostrar": item["nombre_mostrar"],
                    "subtitulo": item["subtitulo"],
                    "valor_defecto": round(valor_defecto, 4),
                    "valor_minimo": round(val_min, 4),
                    "valor_maximo": round(val_max, 4),
                    "unidad": unidad_final,
                    "paso_slider": item["paso_slider"],
                    "decimales": item["decimales"],
                    "origen": "Hospitalatencion.py",
                }

            cls._modelo_pysd = modelo

    @classmethod
    def obtener_configuracion_perillas(cls) -> Dict[str, Any]:
        """
        Retorna la configuración de las 3 perillas fusionando los valores nativos
        de `Hospitalatencion.py` con los registros de `parametros_modelo` en MySQL
        cuando existan datos cargados en SQL.
        """
        cls.inicializar_motor()
        catalogo_sql = SimulacionModel.obtener_parametros_catalogo()
        estado_bd = ConexionMySQL.verificar_estado()

        perillas: List[Dict[str, Any]] = []
        usa_sql = False

        for item in cls.DEFINICION_PERILLAS:
            clave = item["clave_pysd"]
            base = dict(cls._metadatos_nativos[clave])

            if clave in catalogo_sql:
                reg_sql = catalogo_sql[clave]
                base["nombre_mostrar"] = reg_sql.get("nombre_mostrar") or base["nombre_mostrar"]
                base["valor_defecto"] = float(reg_sql["valor_defecto"])
                base["valor_minimo"] = float(reg_sql["valor_minimo"])
                base["valor_maximo"] = float(reg_sql["valor_maximo"])
                base["unidad"] = reg_sql.get("unidad") or base["unidad"]
                base["origen"] = "MySQL (tallerpc4)"
                usa_sql = True

            perillas.append(base)

        return {
            "perillas": perillas,
            "control_temporal": dict(cls._control_nativo),
            "fuente_parametros": "MySQL (tallerpc4)" if usa_sql else "Hospitalatencion.py (PySD)",
            "estado_bd": estado_bd,
        }

    @classmethod
    def ejecutar_simulacion(
        cls,
        parametros_entrada: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Ejecuta el modelo `Hospitalatencion.py` con PySD usando los valores de las 3 perillas
        y retorna las series temporales completas y los KPIs asistenciales calculados.
        """
        cls.inicializar_motor()
        config = cls.obtener_configuracion_perillas()
        mapa_perillas = {p["nombre_variable_pysd"]: p for p in config["perillas"]}
        datos = parametros_entrada or {}

        def _resolver_parametro(clave_pysd: str, clave_sql: str) -> float:
            meta = mapa_perillas[clave_pysd]
            bruto = datos.get(clave_pysd, datos.get(clave_sql, meta["valor_defecto"]))
            try:
                valor = float(bruto)
            except (TypeError, ValueError):
                valor = float(meta["valor_defecto"])
            # Acotar dentro de límites seguros evitando valores no positivos
            minimo = max(0.001, float(meta["valor_minimo"]))
            maximo = float(meta["valor_maximo"])
            return max(minimo, min(maximo, valor))

        val_objetivo = _resolver_parametro(
            "tiempo_objetivo_de_atencion", "tiempo_objetivo_atencion"
        )
        val_ajuste_fl = _resolver_parametro(
            "tiempo_para_ajutsar_la_fuerza_laboral", "tiempo_ajustar_fuerza_laboral"
        )
        val_minimo_at = _resolver_parametro(
            "tiempo_minimo_de_atencion", "tiempo_minimo_atencion"
        )

        usar_semilla = datos.get("usar_semilla", True)
        semilla = datos.get("semilla", 3)

        params_pysd = {
            "tiempo_objetivo_de_atencion": val_objetivo,
            "tiempo_para_ajutsar_la_fuerza_laboral": val_ajuste_fl,
            "tiempo_minimo_de_atencion": val_minimo_at,
        }

        columnas_solicitar = list(cls.MAPEO_COLUMNAS_PYSD.values())
        t_ini = cls._control_nativo["tiempo_inicial"]
        t_fin = cls._control_nativo["tiempo_final"]
        paso_salida = cls._control_nativo["paso_tiempo"]
        marcas_salida = list(np.arange(t_ini, t_fin + paso_salida * 0.5, paso_salida))

        # Paso de integración binario exacto tipo Vensim (potencias de 1/2) para garantizar
        # divisibilidad exacta de SAVEPER = 1 día en IEEE-754 y estabilidad de Euler (dt <= tau/2)
        paso_integracion = float(paso_salida)
        umbral_euler = max(0.005, val_minimo_at / 2.0)
        while paso_integracion > umbral_euler and paso_integracion > (1.0 / 256.0):
            paso_integracion /= 2.0

        with cls._lock:
            if usar_semilla and semilla is not None:
                try:
                    np.random.seed(int(semilla) % (2**31 - 1))
                except (TypeError, ValueError):
                    np.random.seed(3)
            else:
                np.random.seed(None)

            df = cls._modelo_pysd.run(
                params=params_pysd,
                return_columns=columnas_solicitar,
                return_timestamps=marcas_salida,
                time_step=paso_integracion,
                initial_condition="original",
            )

        tiempos = [cls._limpiar_numero(t) for t in df.index.tolist()]
        series: Dict[str, List[float]] = {"tiempo": tiempos}

        for clave_interna, nombre_col_pysd in cls.MAPEO_COLUMNAS_PYSD.items():
            valores = df[nombre_col_pysd].tolist()
            series[clave_interna] = [cls._limpiar_numero(v) for v in valores]

        parametros_usados = {
            "tiempo_objetivo_de_atencion": round(val_objetivo, 4),
            "tiempo_para_ajutsar_la_fuerza_laboral": round(val_ajuste_fl, 4),
            "tiempo_minimo_de_atencion": round(val_minimo_at, 4),
            "tiempo_objetivo_atencion": round(val_objetivo, 4),
            "tiempo_ajustar_fuerza_laboral": round(val_ajuste_fl, 4),
            "tiempo_minimo_atencion": round(val_minimo_at, 4),
            "tiempo_inicial": cls._control_nativo["tiempo_inicial"],
            "tiempo_final": cls._control_nativo["tiempo_final"],
            "paso_tiempo": cls._control_nativo["paso_tiempo"],
        }

        return {
            "ok": True,
            "origen": "PySD en vivo (Hospitalatencion.py)",
            "parametros_usados": parametros_usados,
            "series": series,
            "kpis": cls._calcular_kpis(series),
        }

    @classmethod
    def guardar_simulacion_bd(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Valida el payload recibido desde la interfaz y persiste la corrida actual
        (cabecera + serie temporal completa) en MySQL (`tallerpc4`).
        """
        cls.inicializar_motor()
        nombre = str(payload.get("nombre_simulacion") or "").strip()
        if not nombre:
            raise ValueError("Debe ingresar un nombre para identificar la simulación.")
        descripcion = str(payload.get("descripcion") or "").strip()

        parametros = payload.get("parametros") or {}
        series = payload.get("series")

        # Si el cliente no adjuntó la serie en memoria, se genera con PySD
        if not isinstance(series, dict) or not series.get("tiempo"):
            corrida = cls.ejecutar_simulacion(parametros)
            series = corrida["series"]
            parametros = corrida["parametros_usados"]

        t_obj = float(
            parametros.get(
                "tiempo_objetivo_de_atencion",
                parametros.get("tiempo_objetivo_atencion", 1.5),
            )
        )
        t_aj = float(
            parametros.get(
                "tiempo_para_ajutsar_la_fuerza_laboral",
                parametros.get("tiempo_ajustar_fuerza_laboral", 20.0),
            )
        )
        t_min = float(
            parametros.get(
                "tiempo_minimo_de_atencion",
                parametros.get("tiempo_minimo_atencion", 0.33),
            )
        )

        tiempos = series.get("tiempo", [])
        n_pasos = len(tiempos)
        if n_pasos == 0:
            raise ValueError("La serie temporal de la simulación está vacía.")

        cabecera = {
            "nombre_simulacion": nombre[:150],
            "descripcion": descripcion,
            "tiempo_objetivo_atencion": t_obj,
            "tiempo_ajustar_fuerza_laboral": t_aj,
            "tiempo_minimo_atencion": t_min,
            "tiempo_inicial": float(
                parametros.get("tiempo_inicial", cls._control_nativo["tiempo_inicial"])
            ),
            "tiempo_final": float(
                parametros.get("tiempo_final", cls._control_nativo["tiempo_final"])
            ),
            "paso_tiempo": float(
                parametros.get("paso_tiempo", cls._control_nativo["paso_tiempo"])
            ),
        }

        claves_requeridas = list(cls.MAPEO_COLUMNAS_PYSD.keys())
        filas_serie: List[Dict[str, float]] = []
        for idx in range(n_pasos):
            fila_paso: Dict[str, float] = {"tiempo": cls._limpiar_numero(tiempos[idx])}
            for clave_var in claves_requeridas:
                lista_var = series.get(clave_var, [])
                valor = lista_var[idx] if idx < len(lista_var) else 0.0
                fila_paso[clave_var] = cls._limpiar_numero(valor)
            filas_serie.append(fila_paso)

        guardado = SimulacionModel.guardar_simulacion(cabecera, filas_serie)
        return {
            "ok": True,
            "mensaje": f"Simulación '{nombre}' almacenada correctamente en MySQL (ID #{guardado['id_simulacion']}).",
            "simulacion": guardado,
            "estado_bd": ConexionMySQL.verificar_estado(),
        }

    @classmethod
    def cargar_simulacion_bd(cls, id_simulacion: int) -> Optional[Dict[str, Any]]:
        """
        Carga una simulación desde `tallerpc4` y la transforma al mismo formato de
        series y KPIs que consume el simulador interactivo.
        """
        registro = SimulacionModel.obtener_simulacion_por_id(id_simulacion)
        if not registro:
            return None

        cab = registro["cabecera"]
        filas = registro["resultados"]

        series: Dict[str, List[float]] = {
            "tiempo": [],
            "acumulacion_pacientes": [],
            "capacidad_servicio": [],
            "tasa_llegada_pacientes": [],
            "tasa_finalizacion_atencion": [],
            "tasa_contratacion": [],
            "tasa_salida": [],
            "llegada_random": [],
            "tasa_maxima_finalizacion": [],
            "tiempo_espera": [],
            "capacidad_deseada_atencion": [],
            "deficit_atencion": [],
        }

        for fila in filas:
            for clave in series.keys():
                series[clave].append(cls._limpiar_numero(fila.get(clave, 0.0)))

        parametros_usados = {
            "tiempo_objetivo_de_atencion": cab["tiempo_objetivo_atencion"],
            "tiempo_para_ajutsar_la_fuerza_laboral": cab["tiempo_ajustar_fuerza_laboral"],
            "tiempo_minimo_de_atencion": cab["tiempo_minimo_atencion"],
            "tiempo_objetivo_atencion": cab["tiempo_objetivo_atencion"],
            "tiempo_ajustar_fuerza_laboral": cab["tiempo_ajustar_fuerza_laboral"],
            "tiempo_minimo_atencion": cab["tiempo_minimo_atencion"],
            "tiempo_inicial": cab["tiempo_inicial"],
            "tiempo_final": cab["tiempo_final"],
            "paso_tiempo": cab["paso_tiempo"],
        }

        return {
            "ok": True,
            "origen": f"MySQL tallerpc4 · Escenario #{cab['id_simulacion']}",
            "cabecera": cab,
            "parametros_usados": parametros_usados,
            "series": series,
            "kpis": cls._calcular_kpis(series),
        }

    @staticmethod
    def _limpiar_numero(valor: Any) -> float:
        try:
            num = float(valor)
            if math.isnan(num) or math.isinf(num):
                return 0.0
            return round(num, 4)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _calcular_kpis(series: Dict[str, List[float]]) -> Dict[str, Any]:
        tiempos = series.get("tiempo") or [0.0]
        cola = series.get("acumulacion_pacientes") or [0.0]
        capacidad = series.get("capacidad_servicio") or [0.0]
        espera = series.get("tiempo_espera") or [0.0]
        deficit = series.get("deficit_atencion") or [0.0]

        idx_max_cola = int(np.argmax(cola)) if cola else 0
        idx_max_esp = int(np.argmax(espera)) if espera else 0

        return {
            "cola_inicial": round(float(cola[0]), 2),
            "cola_maxima": round(float(cola[idx_max_cola]), 2),
            "dia_pico_cola": round(float(tiempos[idx_max_cola]), 1),
            "cola_promedio": round(float(np.mean(cola)), 2),
            "cola_final": round(float(cola[-1]), 2),
            "capacidad_inicial": round(float(capacidad[0]), 2),
            "capacidad_maxima": round(float( max(capacidad) ), 2),
            "capacidad_final": round(float(capacidad[-1]), 2),
            "espera_promedio_horas": round(float(np.mean(espera)), 2),
            "espera_maxima_horas": round(float(espera[idx_max_esp]), 2),
            "dia_pico_espera": round(float(tiempos[idx_max_esp]), 1),
            "espera_final_horas": round(float(espera[-1]), 2),
            "dias_balking": int(sum(1 for c in cola if c > 7.0)),
            "deficit_maximo": round(float(max(deficit)), 2),
        }
