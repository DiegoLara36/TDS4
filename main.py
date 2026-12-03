"""
Punto de entrada de la aplicación Flask: Simulador "Dinámica de Hospital" (TDS4).
Inicializa el esquema MySQL (si XAMPP está activo), traduce/carga el modelo Vensim
mediante PySD y levanta el servidor web en http://127.0.0.1:5000.
"""

import logging
import os

from flask import Flask

from Connection.conexion import ConexionMySQL
from src.Controllers.simulacion_controller import SimulacionController
from src.Routes.simulacion_routes import simulacion_bp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def crear_app() -> Flask:
    """Fábrica de la aplicación Flask configurada con carpetas static y templates."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config["JSON_AS_ASCII"] = False
    app.config["JSON_SORT_KEYS"] = False

    # Verificar/asegurar esquema en MySQL (no bloqueante si XAMPP está apagado)
    ConexionMySQL.asegurar_esquema()

    # Inicializar motor PySD (Hospitalatencion.mdl -> Hospitalatencion.py)
    SimulacionController.inicializar_motor()

    # Registrar rutas y API
    app.register_blueprint(simulacion_bp)

    return app


app = crear_app()


if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=puerto, debug=True)
