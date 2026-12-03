-- ============================================================================
-- Script DDL / DML: Simulador de Dinámica de Hospital (TDS4)
-- Motor: MySQL / MariaDB (XAMPP)
-- Base de datos: tallerpc4
-- Fuente de variables: static/vensim/Hospitalatencion.py (PySD)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS tallerpc4
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE tallerpc4;

-- ============================================================================
-- 1. Tabla de cabecera de simulaciones (escenarios ejecutados con perillas)
-- ============================================================================
CREATE TABLE IF NOT EXISTS simulaciones (
    id_simulacion INT AUTO_INCREMENT PRIMARY KEY,
    nombre_simulacion VARCHAR(150) NOT NULL,
    descripcion TEXT NULL,
    tiempo_objetivo_atencion DOUBLE NOT NULL COMMENT 'PySD: tiempo_objetivo_de_atencion (días)',
    tiempo_ajustar_fuerza_laboral DOUBLE NOT NULL COMMENT 'PySD: tiempo_para_ajutsar_la_fuerza_laboral (días)',
    tiempo_minimo_atencion DOUBLE NOT NULL COMMENT 'PySD: tiempo_minimo_de_atencion (días)',
    tiempo_inicial DOUBLE NOT NULL DEFAULT 0 COMMENT 'PySD: initial_time (Day)',
    tiempo_final DOUBLE NOT NULL DEFAULT 90 COMMENT 'PySD: final_time (Day)',
    paso_tiempo DOUBLE NOT NULL DEFAULT 1 COMMENT 'PySD: time_step (Day)',
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 2. Tabla de resultados paso a paso de cada simulación (serie temporal)
-- ============================================================================
CREATE TABLE IF NOT EXISTS resultados_simulacion (
    id_resultado INT AUTO_INCREMENT PRIMARY KEY,
    id_simulacion INT NOT NULL,
    tiempo DOUBLE NOT NULL COMMENT 'PySD: time (días)',

    -- Variables de Nivel (Stocks / Stateful Integ)
    acumulacion_pacientes DOUBLE NOT NULL COMMENT 'PySD: acumulacion_de_pacientes',
    capacidad_servicio DOUBLE NOT NULL COMMENT 'PySD: capacidad_de_servicio',

    -- Variables de Flujo (Flows)
    tasa_llegada_pacientes DOUBLE NOT NULL COMMENT 'PySD: tasa_de_llegada_de_pacientes',
    tasa_finalizacion_atencion DOUBLE NOT NULL COMMENT 'PySD: tasa_de_finalizacion_de_atencion',
    tasa_contratacion DOUBLE NOT NULL COMMENT 'PySD: tasa_de_contratacion',
    tasa_salida DOUBLE NOT NULL COMMENT 'PySD: tasa_de_salida',

    -- Variables Auxiliares
    llegada_random DOUBLE NOT NULL COMMENT 'PySD: llegada_random',
    tasa_maxima_finalizacion DOUBLE NOT NULL COMMENT 'PySD: tasa_maxima_de_finalizacion',
    tiempo_espera DOUBLE NOT NULL COMMENT 'PySD: tiempo_de_espera (horas)',
    capacidad_deseada_atencion DOUBLE NOT NULL COMMENT 'PySD: capacidad_deseada_de_atencion',
    deficit_atencion DOUBLE NOT NULL COMMENT 'PySD: deficit_de_capacidad',

    CONSTRAINT fk_resultados_simulacion
        FOREIGN KEY (id_simulacion)
        REFERENCES simulaciones (id_simulacion)
        ON DELETE CASCADE,

    INDEX idx_resultados_simulacion_tiempo (id_simulacion, tiempo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 3. Catálogo opcional de parámetros del modelo (perillas y rangos en SQL)
-- Nota: Mientras esta tabla esté vacía, la aplicación lee automáticamente los
-- valores iniciales, mínimos y máximos desde static/vensim/Hospitalatencion.py.
-- Descomente el bloque INSERT inferior si desea gestionar los rangos desde SQL.
-- ============================================================================
CREATE TABLE IF NOT EXISTS parametros_modelo (
    id_parametro INT AUTO_INCREMENT PRIMARY KEY,
    nombre_variable_pysd VARCHAR(100) NOT NULL UNIQUE,
    nombre_mostrar VARCHAR(150) NOT NULL,
    valor_defecto DOUBLE NOT NULL,
    valor_minimo DOUBLE NOT NULL,
    valor_maximo DOUBLE NOT NULL,
    unidad VARCHAR(50) NOT NULL DEFAULT 'días'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

/*
INSERT INTO parametros_modelo (nombre_variable_pysd, nombre_mostrar, valor_defecto, valor_minimo, valor_maximo, unidad) VALUES
('tiempo_objetivo_de_atencion', 'Tiempo objetivo de atención', 1.5, 0.5, 2.0, 'días'),
('tiempo_para_ajutsar_la_fuerza_laboral', 'Tiempo para ajustar la fuerza laboral', 20.0, 2.0, 40.0, 'días'),
('tiempo_minimo_de_atencion', 'Tiempo mínimo de atención', 0.33, 0.02, 0.5, 'días')
ON DUPLICATE KEY UPDATE
    nombre_mostrar = VALUES(nombre_mostrar),
    valor_defecto = VALUES(valor_defecto),
    valor_minimo = VALUES(valor_minimo),
    valor_maximo = VALUES(valor_maximo),
    unidad = VALUES(unidad);
*/
