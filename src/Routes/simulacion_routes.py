"""
Rutas y Endpoints REST (Blueprint Flask) para "Dinámica de Hospital".
Sirve tanto la vista principal modular (`index.html`) como la API JSON para
simulación en tiempo real con PySD y persistencia en MySQL (`tallerpc4`).
"""

from flask import Blueprint, jsonify, render_template, request

from Connection.conexion import ConexionMySQL
from src.Controllers.simulacion_controller import SimulacionController
from src.Models.simulacion_model import SimulacionModel

simulacion_bp = Blueprint("simulacion", __name__)


@simulacion_bp.route("/", methods=["GET"])
def vista_principal():
    """Renderiza la aplicación principal cargando estado inicial desde PySD y MySQL."""
    config_perillas = SimulacionController.obtener_configuracion_perillas()
    simulacion_inicial = SimulacionController.ejecutar_simulacion()
    simulaciones_guardadas = SimulacionModel.listar_simulaciones()

    return render_template(
        "index.html",
        config_perillas=config_perillas,
        simulacion_inicial=simulacion_inicial,
        simulaciones_guardadas=simulaciones_guardadas,
    )


@simulacion_bp.route("/api/parametros", methods=["GET"])
def api_obtener_parametros():
    """Retorna la configuración vigente de perillas (MySQL si existe, o Hospitalatencion.py)."""
    config = SimulacionController.obtener_configuracion_perillas()
    return jsonify({"ok": True, **config})


@simulacion_bp.route("/api/simular", methods=["POST"])
def api_simular():
    """Ejecuta `modelo.run(params={...})` en PySD con los valores enviados por las perillas."""
    datos = request.get_json(silent=True) or {}
    try:
        resultado = SimulacionController.ejecutar_simulacion(datos)
        return jsonify(resultado)
    except Exception as exc:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"Error al ejecutar la simulación en PySD: {exc}",
                }
            ),
            400,
        )


@simulacion_bp.route("/api/simulaciones", methods=["GET"])
def api_listar_simulaciones():
    """Lista todas las simulaciones almacenadas en `tallerpc4.simulaciones`."""
    simulaciones = SimulacionModel.listar_simulaciones()
    estado_bd = ConexionMySQL.verificar_estado()
    return jsonify(
        {
            "ok": True,
            "simulaciones": simulaciones,
            "estado_bd": estado_bd,
        }
    )


@simulacion_bp.route("/api/simulaciones", methods=["POST"])
def api_guardar_simulacion():
    """Guarda la simulación actual (cabecera y serie temporal) en MySQL (`tallerpc4`)."""
    datos = request.get_json(silent=True) or {}
    try:
        respuesta = SimulacionController.guardar_simulacion_bd(datos)
        respuesta["simulaciones"] = SimulacionModel.listar_simulaciones()
        return jsonify(respuesta), 201
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503
    except Exception as exc:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"No se pudo guardar la simulación en MySQL: {exc}",
                }
            ),
            500,
        )


@simulacion_bp.route("/api/simulaciones/<int:id_simulacion>", methods=["GET"])
def api_cargar_simulacion(id_simulacion: int):
    """Recupera los parámetros y la serie temporal completa de una simulación guardada."""
    try:
        simulacion = SimulacionController.cargar_simulacion_bd(id_simulacion)
        if simulacion is None:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": f"No se encontró la simulación #{id_simulacion} en la base de datos.",
                    }
                ),
                404,
            )
        return jsonify(simulacion)
    except Exception as exc:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"Error al cargar la simulación desde MySQL: {exc}",
                }
            ),
            500,
        )


@simulacion_bp.route("/api/simulaciones/<int:id_simulacion>", methods=["DELETE"])
def api_eliminar_simulacion(id_simulacion: int):
    """Elimina una simulación almacenada en MySQL y actualiza el listado."""
    try:
        eliminado = SimulacionModel.eliminar_simulacion(id_simulacion)
        if not eliminado:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": f"No se encontró o no se pudo eliminar la simulación #{id_simulacion}.",
                    }
                ),
                404,
            )
        return jsonify(
            {
                "ok": True,
                "mensaje": f"Simulación #{id_simulacion} eliminada correctamente.",
                "simulaciones": SimulacionModel.listar_simulaciones(),
                "estado_bd": ConexionMySQL.verificar_estado(),
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
