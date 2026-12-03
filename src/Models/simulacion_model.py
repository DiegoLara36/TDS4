"""
Capa de Acceso a Datos (Modelo MVC) para `tallerpc4`.
Ejecuta consultas SQL sobre las tablas `simulaciones`, `resultados_simulacion`
y `parametros_modelo`, garantizando resiliencia total cuando MySQL está vacío
o temporalmente fuera de línea.
"""

from typing import Any, Dict, List, Optional
import logging

from mysql.connector import Error as MySQLError
from Connection.conexion import ConexionMySQL

logger = logging.getLogger(__name__)


class SimulacionModel:
    """Operaciones CRUD en MySQL para simulaciones y catálogo de parámetros."""

    @staticmethod
    def obtener_parametros_catalogo() -> Dict[str, Dict[str, Any]]:
        """
        Obtiene los parámetros personalizados desde `parametros_modelo` si existen.
        Retorna un diccionario indexado por `nombre_variable_pysd`.
        Si la tabla está vacía o no hay conexión, retorna `{}` sin fallar.
        """
        consulta = """
            SELECT
                id_parametro,
                nombre_variable_pysd,
                nombre_mostrar,
                valor_defecto,
                valor_minimo,
                valor_maximo,
                unidad
            FROM parametros_modelo
            ORDER BY id_parametro ASC
        """
        try:
            with ConexionMySQL.cursor_contexto(dictionary=True) as ctx:
                if ctx is None:
                    return {}
                _, cursor = ctx
                cursor.execute(consulta)
                filas = cursor.fetchall() or []
                resultado: Dict[str, Dict[str, Any]] = {}
                for fila in filas:
                    clave = str(fila["nombre_variable_pysd"]).strip()
                    resultado[clave] = {
                        "id_parametro": int(fila["id_parametro"]),
                        "nombre_variable_pysd": clave,
                        "nombre_mostrar": fila["nombre_mostrar"],
                        "valor_defecto": float(fila["valor_defecto"]),
                        "valor_minimo": float(fila["valor_minimo"]),
                        "valor_maximo": float(fila["valor_maximo"]),
                        "unidad": fila.get("unidad") or "días",
                    }
                return resultado
        except MySQLError as exc:
            logger.warning("No se pudieron leer parámetros desde MySQL: %s", exc)
            return {}
        except Exception as exc:
            logger.warning("Error inesperado leyendo parametros_modelo: %s", exc)
            return {}

    @staticmethod
    def _formatear_fecha(valor: Any) -> str:
        if valor is None:
            return ""
        if hasattr(valor, "strftime"):
            return valor.strftime("%Y-%m-%d %H:%M:%S")
        return str(valor)

    @staticmethod
    def listar_simulaciones() -> List[Dict[str, Any]]:
        """
        Lista todas las simulaciones almacenadas en `simulaciones` junto con el conteo
        de pasos temporales e indicadores resumidos, ordenadas desde la más reciente.
        """
        consulta = """
            SELECT
                s.id_simulacion,
                s.nombre_simulacion,
                s.descripcion,
                s.tiempo_objetivo_atencion,
                s.tiempo_ajustar_fuerza_laboral,
                s.tiempo_minimo_atencion,
                s.tiempo_inicial,
                s.tiempo_final,
                s.paso_tiempo,
                s.fecha_creacion,
                COUNT(r.id_resultado) AS total_pasos,
                COALESCE(MAX(r.acumulacion_pacientes), 0) AS pico_pacientes,
                COALESCE(AVG(r.tiempo_espera), 0) AS espera_promedio
            FROM simulaciones s
            LEFT JOIN resultados_simulacion r
                ON r.id_simulacion = s.id_simulacion
            GROUP BY
                s.id_simulacion,
                s.nombre_simulacion,
                s.descripcion,
                s.tiempo_objetivo_atencion,
                s.tiempo_ajustar_fuerza_laboral,
                s.tiempo_minimo_atencion,
                s.tiempo_inicial,
                s.tiempo_final,
                s.paso_tiempo,
                s.fecha_creacion
            ORDER BY s.fecha_creacion DESC, s.id_simulacion DESC
        """
        try:
            with ConexionMySQL.cursor_contexto(dictionary=True) as ctx:
                if ctx is None:
                    return []
                _, cursor = ctx
                cursor.execute(consulta)
                filas = cursor.fetchall() or []
                salida: List[Dict[str, Any]] = []
                for f in filas:
                    salida.append(
                        {
                            "id_simulacion": int(f["id_simulacion"]),
                            "nombre_simulacion": f["nombre_simulacion"],
                            "descripcion": f.get("descripcion") or "",
                            "tiempo_objetivo_atencion": float(f["tiempo_objetivo_atencion"]),
                            "tiempo_ajustar_fuerza_laboral": float(f["tiempo_ajustar_fuerza_laboral"]),
                            "tiempo_minimo_atencion": float(f["tiempo_minimo_atencion"]),
                            "tiempo_inicial": float(f["tiempo_inicial"]),
                            "tiempo_final": float(f["tiempo_final"]),
                            "paso_tiempo": float(f["paso_tiempo"]),
                            "fecha_creacion": SimulacionModel._formatear_fecha(f["fecha_creacion"]),
                            "total_pasos": int(f["total_pasos"] or 0),
                            "pico_pacientes": round(float(f["pico_pacientes"] or 0.0), 2),
                            "espera_promedio": round(float(f["espera_promedio"] or 0.0), 2),
                        }
                    )
                return salida
        except MySQLError as exc:
            logger.warning("No se pudo listar simulaciones desde MySQL: %s", exc)
            return []
        except Exception as exc:
            logger.warning("Error inesperado listando simulaciones: %s", exc)
            return []

    @staticmethod
    def guardar_simulacion(
        cabecera: Dict[str, Any],
        filas_serie: List[Dict[str, float]],
    ) -> Dict[str, Any]:
        """
        Guarda de forma transaccional una simulación en `simulaciones` y todos sus
        pasos temporales en `resultados_simulacion`.
        """
        ConexionMySQL.asegurar_esquema()

        sql_cabecera = """
            INSERT INTO simulaciones (
                nombre_simulacion,
                descripcion,
                tiempo_objetivo_atencion,
                tiempo_ajustar_fuerza_laboral,
                tiempo_minimo_atencion,
                tiempo_inicial,
                tiempo_final,
                paso_tiempo
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """

        sql_resultados = """
            INSERT INTO resultados_simulacion (
                id_simulacion,
                tiempo,
                acumulacion_pacientes,
                capacidad_servicio,
                tasa_llegada_pacientes,
                tasa_finalizacion_atencion,
                tasa_contratacion,
                tasa_salida,
                llegada_random,
                tasa_maxima_finalizacion,
                tiempo_espera,
                capacidad_deseada_atencion,
                deficit_atencion
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        with ConexionMySQL.cursor_contexto(dictionary=True) as ctx:
            if ctx is None:
                raise RuntimeError(
                    "No hay conexión activa con MySQL (XAMPP). Verifique que el servicio MySQL esté iniciado en el puerto 3306."
                )

            conexion, cursor = ctx
            cursor.execute(
                sql_cabecera,
                (
                    cabecera["nombre_simulacion"],
                    cabecera.get("descripcion", ""),
                    float(cabecera["tiempo_objetivo_atencion"]),
                    float(cabecera["tiempo_ajustar_fuerza_laboral"]),
                    float(cabecera["tiempo_minimo_atencion"]),
                    float(cabecera["tiempo_inicial"]),
                    float(cabecera["tiempo_final"]),
                    float(cabecera["paso_tiempo"]),
                ),
            )
            id_simulacion = int(cursor.lastrowid)

            valores_lote = [
                (
                    id_simulacion,
                    float(paso["tiempo"]),
                    float(paso["acumulacion_pacientes"]),
                    float(paso["capacidad_servicio"]),
                    float(paso["tasa_llegada_pacientes"]),
                    float(paso["tasa_finalizacion_atencion"]),
                    float(paso["tasa_contratacion"]),
                    float(paso["tasa_salida"]),
                    float(paso["llegada_random"]),
                    float(paso["tasa_maxima_finalizacion"]),
                    float(paso["tiempo_espera"]),
                    float(paso["capacidad_deseada_atencion"]),
                    float(paso["deficit_atencion"]),
                )
                for paso in filas_serie
            ]

            if valores_lote:
                cursor.executemany(sql_resultados, valores_lote)

            conexion.commit()

            return {
                "id_simulacion": id_simulacion,
                "pasos_guardados": len(valores_lote),
                "nombre_simulacion": cabecera["nombre_simulacion"],
            }

    @staticmethod
    def obtener_simulacion_por_id(id_simulacion: int) -> Optional[Dict[str, Any]]:
        """
        Recupera la cabecera y la serie temporal completa de una simulación guardada.
        """
        sql_cabecera = """
            SELECT
                id_simulacion,
                nombre_simulacion,
                descripcion,
                tiempo_objetivo_atencion,
                tiempo_ajustar_fuerza_laboral,
                tiempo_minimo_atencion,
                tiempo_inicial,
                tiempo_final,
                paso_tiempo,
                fecha_creacion
            FROM simulaciones
            WHERE id_simulacion = %s
        """

        sql_resultados = """
            SELECT
                tiempo,
                acumulacion_pacientes,
                capacidad_servicio,
                tasa_llegada_pacientes,
                tasa_finalizacion_atencion,
                tasa_contratacion,
                tasa_salida,
                llegada_random,
                tasa_maxima_finalizacion,
                tiempo_espera,
                capacidad_deseada_atencion,
                deficit_atencion
            FROM resultados_simulacion
            WHERE id_simulacion = %s
            ORDER BY tiempo ASC, id_resultado ASC
        """

        with ConexionMySQL.cursor_contexto(dictionary=True) as ctx:
            if ctx is None:
                return None
            _, cursor = ctx
            cursor.execute(sql_cabecera, (id_simulacion,))
            cabecera = cursor.fetchone()
            if not cabecera:
                return None

            cursor.execute(sql_resultados, (id_simulacion,))
            resultados = cursor.fetchall() or []

            return {
                "cabecera": {
                    "id_simulacion": int(cabecera["id_simulacion"]),
                    "nombre_simulacion": cabecera["nombre_simulacion"],
                    "descripcion": cabecera.get("descripcion") or "",
                    "tiempo_objetivo_atencion": float(cabecera["tiempo_objetivo_atencion"]),
                    "tiempo_ajustar_fuerza_laboral": float(cabecera["tiempo_ajustar_fuerza_laboral"]),
                    "tiempo_minimo_atencion": float(cabecera["tiempo_minimo_atencion"]),
                    "tiempo_inicial": float(cabecera["tiempo_inicial"]),
                    "tiempo_final": float(cabecera["tiempo_final"]),
                    "paso_tiempo": float(cabecera["paso_tiempo"]),
                    "fecha_creacion": SimulacionModel._formatear_fecha(cabecera["fecha_creacion"]),
                },
                "resultados": resultados,
            }

    @staticmethod
    def eliminar_simulacion(id_simulacion: int) -> bool:
        """Elimina una simulación por ID (ON DELETE CASCADE borra su serie temporal)."""
        with ConexionMySQL.cursor_contexto(dictionary=False) as ctx:
            if ctx is None:
                return False
            conexion, cursor = ctx
            cursor.execute("DELETE FROM simulaciones WHERE id_simulacion = %s", (id_simulacion,))
            eliminado = cursor.rowcount > 0
            conexion.commit()
            return eliminado
