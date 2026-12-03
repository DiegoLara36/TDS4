"""
Módulo de conexión resiliente a MySQL (XAMPP) para la base de datos tallerpc4.
Si el servidor MySQL no está iniciado o la base de datos aún no ha sido creada,
captura las excepciones de forma limpia para que la aplicación continúe operando
con los valores extraídos directamente de static/vensim/Hospitalatencion.py.
"""

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, Optional
import logging
import os

import mysql.connector
from mysql.connector import Error as MySQLError

logger = logging.getLogger(__name__)


class ConexionMySQL:
    """Gestor de conexiones y estado de disponibilidad para MySQL (XAMPP)."""

    CONFIG_DEFECTO: Dict[str, Any] = {
        "host": os.environ.get("MYSQL_HOST", "localhost"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "tallerpc4"),
        "charset": "utf8mb4",
        "collation": "utf8mb4_unicode_ci",
        "connection_timeout": 3,
        "autocommit": False,
    }

    @classmethod
    def obtener_conexion(cls, incluir_bd: bool = True) -> Optional[Any]:
        """
        Abre y retorna una conexión activa a MySQL.
        Retorna None si MySQL no está disponible o si la base de datos no existe.
        """
        config = dict(cls.CONFIG_DEFECTO)
        if not incluir_bd:
            config.pop("database", None)

        try:
            conexion = mysql.connector.connect(**config)
            if conexion.is_connected():
                return conexion
        except MySQLError as exc:
            logger.warning("Conexión MySQL no disponible (%s): %s", config.get("database", "servidor"), exc)
        except Exception as exc:
            logger.warning("Error inesperado al conectar a MySQL: %s", exc)
        return None

    @classmethod
    @contextmanager
    def cursor_contexto(cls, dictionary: bool = True) -> Generator[Optional[Any], None, None]:
        """
        Context manager seguro para operaciones de lectura/escritura.
        Si no hay conexión disponible, entrega None sin lanzar excepción.
        """
        conexion = cls.obtener_conexion(incluir_bd=True)
        if conexion is None:
            yield None
            return

        cursor = None
        try:
            cursor = conexion.cursor(dictionary=dictionary)
            yield (conexion, cursor)
        except MySQLError as exc:
            logger.error("Error ejecutando consulta MySQL: %s", exc)
            try:
                conexion.rollback()
            except Exception:
                pass
            raise
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass
            try:
                conexion.close()
            except Exception:
                pass

    @classmethod
    def asegurar_esquema(cls, ruta_sql: Optional[Path] = None) -> Dict[str, Any]:
        """
        Verifica la conexión con MySQL e inicializa de forma idempotente la base de datos
        `tallerpc4` y sus tablas si el servidor MySQL está activo pero aún no se ejecutó el DDL.
        """
        if ruta_sql is None:
            ruta_sql = Path(__file__).resolve().parent.parent / "Database" / "tallerpc4.sql"

        conexion = cls.obtener_conexion(incluir_bd=False)
        if conexion is None:
            return {
                "conectado": False,
                "base_datos": cls.CONFIG_DEFECTO["database"],
                "mensaje": "Servidor MySQL (XAMPP) fuera de línea. Operando en modo autónomo con PySD.",
            }

        cursor = None
        try:
            if ruta_sql.exists():
                script_sql = ruta_sql.read_text(encoding="utf-8")
                cursor = conexion.cursor()
                for sentencia in cls._dividir_sentencias_sql(script_sql):
                    cursor.execute(sentencia)
                conexion.commit()
            return {
                "conectado": True,
                "base_datos": cls.CONFIG_DEFECTO["database"],
                "mensaje": "Conectado a MySQL (tallerpc4).",
            }
        except MySQLError as exc:
            logger.warning("No se pudo inicializar el esquema SQL automáticamente: %s", exc)
            return {
                "conectado": False,
                "base_datos": cls.CONFIG_DEFECTO["database"],
                "mensaje": f"Advertencia SQL: {exc}",
            }
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass
            try:
                conexion.close()
            except Exception:
                pass

    @classmethod
    def verificar_estado(cls) -> Dict[str, Any]:
        """Comprueba si la base de datos `tallerpc4` responde y cuenta las simulaciones guardadas."""
        conexion = cls.obtener_conexion(incluir_bd=True)
        if conexion is None:
            return {
                "conectado": False,
                "base_datos": cls.CONFIG_DEFECTO["database"],
                "total_simulaciones": 0,
                "parametros_sql": 0,
                "mensaje": "Sin conexión a MySQL (usando parámetros nativos de Hospitalatencion.py)",
            }

        cursor = None
        try:
            cursor = conexion.cursor()
            total_sim = 0
            total_param = 0
            try:
                cursor.execute("SELECT COUNT(*) FROM simulaciones")
                fila = cursor.fetchone()
                total_sim = int(fila[0]) if fila else 0
            except MySQLError:
                pass

            try:
                cursor.execute("SELECT COUNT(*) FROM parametros_modelo")
                fila = cursor.fetchone()
                total_param = int(fila[0]) if fila else 0
            except MySQLError:
                pass

            return {
                "conectado": True,
                "base_datos": cls.CONFIG_DEFECTO["database"],
                "total_simulaciones": total_sim,
                "parametros_sql": total_param,
                "mensaje": "MySQL activo (tallerpc4)",
            }
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass
            try:
                conexion.close()
            except Exception:
                pass

    @staticmethod
    def _dividir_sentencias_sql(script_sql: str) -> list:
        """Elimina comentarios de bloque y línea y separa las sentencias SQL ejecutables."""
        import re

        limpio = re.sub(r"/\*[\s\S]*?\*/", "", script_sql)
        lineas = []
        for linea in limpio.splitlines():
            recortada = linea.strip()
            if not recortada or recortada.startswith("--"):
                continue
            # Quitar comentarios inline -- fuera de comillas simples si existieran
            lineas.append(linea)
        unido = "\n".join(lineas)
        return [s.strip() for s in unido.split(";") if s.strip()]
