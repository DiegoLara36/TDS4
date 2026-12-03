# Dinámica de Hospital (`TDS4`) — Simulador Web con Flask, PySD y MySQL

Aplicación web interactiva de **Dinámica de Sistemas** diseñada en **Flask** con interfaz oscura (*Dark Slate*), motor matemático en tiempo real **PySD** (traducido desde Vensim `Hospitalatencion.mdl`) y persistencia transaccional en **MySQL / XAMPP (`tallerpc4`)**.

El sistema modela la congestión de colas en consulta externa y triaje de emergencia junto con la gestión de brechas de recursos humanos asistenciales en establecimientos públicos de salud del Perú (**Categorías I-4 y II-1**), integrando el sustento técnico y normativo del **MINSA**, **DIGEP**, **SUSALUD (ENSUSALUD)**, **D.L. N° 1154** y **SERVIR (D.L. N° 1057)**.

---

## Tabla de Contenidos
1. [Arquitectura y Estructura del Proyecto](#1-arquitectura-y-estructura-del-proyecto)
2. [Guía de Implementación e Instalación](#2-guía-de-implementación-e-instalación)
3. [Configuración de la Base de Datos MySQL (`tallerpc4`)](#3-configuración-de-la-base-de-datos-mysql-tallerpc4)
4. [Guía de Usuario Paso a Paso](#4-guía-de-usuario-paso-a-paso)
5. [Referencia de Endpoints API REST](#5-referencia-de-endpoints-api-rest)
6. [Solución de Problemas Frecuentes](#6-solución-de-problemas-frecuentes)

---

## 1. Arquitectura y Estructura del Proyecto

El proyecto sigue un patrón **MVC (Modelo – Vista – Controlador)** limpio sobre la estructura original del repositorio:

```text
TDS4/
├── .venv/                           # Entorno virtual de Python
├── Connection/
│   └── conexion.py                  # Gestor resiliente de conexión e inicialización MySQL (XAMPP)
├── Database/
│   └── tallerpc4.sql                # Script DDL/DML en español para crear BD y tablas en MySQL
├── src/
│   ├── Controllers/
│   │   └── simulacion_controller.py # Orquestación PySD (Hospitalatencion.py), KPIs y lógica de negocio
│   ├── Models/
│   │   └── simulacion_model.py      # Consultas SQL parametrizadas (CRUD de simulaciones y catálogo)
│   └── Routes/
│       └── simulacion_routes.py     # Blueprint de Flask (vista principal y endpoints JSON)
├── static/
│   ├── css/
│   │   └── styles.css               # Tema oscuro (#0b1120 / #111827), tarjetas, modales y perillas
│   ├── js/
│   │   └── dashboard.js             # Navegación SPA, perillas SVG, gráficos Chart.js y llamadas AJAX
│   ├── vensim/
│   │   ├── Hospitalatencion.mdl     # Modelo original construido en Vensim
│   │   └── Hospitalatencion.py      # Modelo Python traducido automáticamente por PySD
│   ├── Causal.png                   # Diagrama Causal del modelo
│   └── Forrester.png                # Diagrama de Forrester (Niveles y Flujos)
├── templates/
│   └── index.html                   # Interfaz SPA con barra lateral fija de 5 módulos
├── main.py                          # Punto de entrada del servidor Flask (http://127.0.0.1:5000)
├── prompt.md                        # Especificación técnica del sistema
└── README.md                        # Guía de implementación y manual de usuario
```

---

## 2. Guía de Implementación e Instalación

### 2.1 Requisitos Previos
* **Python 3.9 o superior** (el proyecto incluye soporte directo para `.venv`).
* **XAMPP** (con el módulo **MySQL** en el puerto `3306`, usuario `root` y contraseña vacía `""` por defecto).
* Navegador web moderno (Chrome, Edge, Firefox).

### 2.2 Activación del Entorno Virtual e Instalación de Dependencias

Abra una terminal **PowerShell** o **CMD** en la raíz del proyecto (`C:\Users\diego\PycharmProjects\TDS4`):

```powershell
# 1. Activar el entorno virtual (PowerShell)
.\.venv\Scripts\Activate.ps1

# (Alternativa en CMD clásico)
# .\.venv\Scripts\activate.bat

# 2. Instalar las librerías requeridas
pip install flask pysd mysql-connector-python
```

### 2.3 Traducción del Modelo Vensim (`Hospitalatencion.mdl` → `Hospitalatencion.py`)
El archivo `static/vensim/Hospitalatencion.py` ya ha sido generado y verificado con **PySD**. Además, el controlador verifica su existencia automáticamente al iniciar el servidor; si en algún momento actualiza `Hospitalatencion.mdl` y desea regenerarlo manualmente, ejecute:

```powershell
python -c "import pysd; pysd.read_vensim('static/vensim/Hospitalatencion.mdl')"
```

### 2.4 Puesta en Marcha del Servidor Web
Con el entorno virtual activo, inicie la aplicación ejecutando:

```powershell
python main.py
```

El servidor se levantará en:
> **http://127.0.0.1:5000**

---

## 3. Configuración de la Base de Datos MySQL (`tallerpc4`)

### 3.1 Inicialización Automática o Manual en XAMPP
1. Abra el **Panel de Control de XAMPP** e inicie el servicio **MySQL** (puerto `3306`) y opcionalmente **Apache** (para usar `phpMyAdmin`).
2. **Opción A — Automática**: Al ejecutar `python main.py`, `Connection/conexion.py` detecta MySQL y ejecuta de forma idempotente `Database/tallerpc4.sql` (`CREATE DATABASE IF NOT EXISTS tallerpc4` y sus tres tablas).
3. **Opción B — Importación Manual en phpMyAdmin**:
   * Ingrese a `http://localhost/phpmyadmin`.
   * Vaya a la pestaña **Importar**, seleccione el archivo `Database/tallerpc4.sql` y pulse **Continuar**.

### 3.2 Tablas del Esquema `tallerpc4`
* **`simulaciones`**: Almacena la cabecera de cada escenario guardado (`id_simulacion`, `nombre_simulacion`, `descripcion`, los valores de las 3 perillas, horizonte temporal y `fecha_creacion`).
* **`resultados_simulacion`**: Almacena los **91 pasos temporales** (`t = 0..90 días`) con los 2 niveles, 4 flujos y 5 variables auxiliares vinculadas mediante llave foránea con `ON DELETE CASCADE`.
* **`parametros_modelo`**: Catálogo opcional para personalizar en SQL los valores iniciales, mínimos y máximos de las 3 perillas.
  * **Resiliencia automática**: Mientras `parametros_modelo` esté vacía (o si MySQL está apagado), la aplicación lee y mantiene automáticamente los valores iniciales y límites nativos desde `static/vensim/Hospitalatencion.py`.
  * Si desea administrar los límites desde MySQL, descomente y ejecute el bloque `INSERT INTO parametros_modelo ...` incluido al final de `Database/tallerpc4.sql`.

### 3.3 Variables de Entorno Opcionales
Si su instancia de MySQL utiliza credenciales distintas a las estándar de XAMPP, puede definirlas antes de arrancar `main.py`:

```powershell
$env:MYSQL_HOST = "localhost"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = ""
$env:MYSQL_DATABASE = "tallerpc4"
$env:PORT = "5000"
python main.py
```

---

## 4. Guía de Usuario Paso a Paso

Al abrir **http://127.0.0.1:5000**, encontrará una **barra lateral fija a la izquierda** con el indicador de estado de conexión MySQL en la parte inferior y acceso directo a las **5 secciones** del sistema:

### Módulo 01 · Modelo
* Presenta el caso de estudio operativo de consulta externa y triaje de emergencia en establecimientos públicos peruanos **Categoría I-4 y II-1**.
* Resume los parámetros estructurales clave (*cola matutina inicial de 12 pacientes*, *capacidad base de 2 módulos*, *umbral de desistimiento/balking > 7 pacientes* y *retardo administrativo de 20 días*).
* Incluye las **5 Fuentes Bibliográficas y Normativas Consolidadas** oficiales (MINSA, DIGEP, SUSALUD, D.L. N° 1154 y SERVIR D.L. N° 1057).
* Pulse el botón **"Ir al Simulador Interactivo →"** para saltar directamente al laboratorio de simulación.

### Módulo 02 · Variables
* Documenta en tarjetas técnicas las **14 variables** del modelo divididas en tres bloques:
  * **Categoría A — Variables de Nivel (Stocks)**: *Acumulación de pacientes* y *Capacidad de servicio*.
  * **Categoría B — Variables de Flujo (Flows)**: *Tasa de llegada de pacientes*, *Tasa de finalización de atención*, *Tasa de contratación* y *Tasa de Salida*.
  * **Categoría C — Variables Auxiliares y Parámetros**: *Llegada Random*, *Tiempo mínimo de atención*, *Tasa máxima de finalización*, *Tiempo de espera*, *Tiempo objetivo de atención*, *Capacidad deseada de atención*, *Déficit de atención* y *Tiempo para ajustar la fuerza laboral*.
* **Filtros y búsqueda**: Use los botones superiores para mostrar solo Niveles, Flujos o Auxiliares, o escriba en el cuadro de búsqueda (por ejemplo, `"Little"`, `"CAS"`, `"SUSALUD"` o `"INTEG"`) para filtrar tarjetas al instante.

### Módulo 03 · Diagrama de Forrester
* Visualiza el diagrama hidrodinámico original (`/static/Forrester.png`) acompañado de la explicación técnica de los dos subsistemas acoplados (cola asistencial y capacidad de recursos humanos).
* **Herramientas del visor**:
  * Botones **`− Zoom`**, **`100%`** y **`+ Zoom`** para acercar o alejar el esquema.
  * Botón **`Modo Oscuro/Claro`** para invertir el lienzo blanco original e integrarlo visualmente al tema oscuro si lo prefiere.
  * Botón **`Ampliar ⤢`** (o clic directo sobre la imagen) para abrir el diagrama en pantalla completa; presione `Esc` para cerrar.

### Módulo 04 · Diagrama Causal
* Muestra `/static/Causal.png` con las mismas herramientas de zoom, contraste y pantalla completa.
* Explica paso a paso las cadenas de causalidad (`→`) y polaridades `(+) / (−)` del **Bucle de Balance de Contratación (B1)**, el **Bucle de Desistimiento por Congestión / Balking (B2)** y el drenaje físico regido por la Ley de Little.

### Módulo 05 · Gráficos (Simulador Interactivo y Persistencia MySQL)

#### A. Uso del Panel de 3 Perillas (SyntheSim Web)
Dispone de tres controles interactivos sincronizados con el motor PySD:
1. **Tiempo objetivo de atención** (*Inicial: `1.50 días` · Rango: `[0.5, 2.0]`*): Meta máxima tolerable de espera; reducirlo exige mayor capacidad deseada y acelera la respuesta de contratación.
2. **Tiempo para ajustar la fuerza laboral** (*Inicial: `20.0 días` · Rango: `[2.0, 40.0]`*): Plazo administrativo CAS / Servicios Complementarios; disminuirlo amortigua los picos de cola y espera.
3. **Tiempo mínimo de atención** (*Inicial: `0.33 días` · Rango: `[0.02, 0.5]`*): Duración mínima clínica por protocolo médico; acota el flujo máximo físico de evacuación.

> **Cómo interactuar con las perillas:** Puede **deslizar la barra horizontal** inferior de cada tarjeta o **arrastrar verticalmente hacia arriba/abajo directamente sobre el dial circular SVG**. Al modificar cualquier perilla, Flask ejecuta `modelo.run(params={...})` en vivo y actualiza las tarjetas KPI y todos los gráficos sin recargar la página.

* **Semilla reproducible**: Activada por defecto para mantener la misma secuencia pseudoaleatoria al mover las perillas y comparar de forma limpia el impacto causal de cada política.
* **🎲 Aleatorizar Llegadas**: Genera una nueva realización estocástica de `Llegada Random`.
* **↺ Valores Iniciales**: Restaura las tres perillas a sus valores por defecto (`1.5`, `20`, `0.33`).

#### B. Lectura de KPIs y Gráficos Principales (Niveles)
* **Banda de 4 KPIs**: Resume al instante el *Pico de acumulación en cola*, la *Capacidad operativa alcanzada*, el *Tiempo de espera promedio y máximo (horas)* y los *Días en congestión crítica (> 7 pacientes)*.
* **Nivel 1 — Acumulación de pacientes**: Grafica la cola diaria junto con la línea punteada ámbar en **7 pacientes** (umbral donde se activa el desistimiento / *balking*).
* **Nivel 2 — Capacidad de servicio**: Grafica la dotación operativa activa e incluye la casilla **"Comparar con deseada"** para superponer o apagar la curva de *Capacidad deseada de atención*.

#### C. Explorador Dinámico de Variables Auxiliares y Flujos
* En la tarjeta inferior, utilice el menú desplegable **"Variable a graficar"** o los **botones rápidos (chips)** para inspeccionar cualquiera de las variables auxiliares (*Tiempo de espera*, *Déficit de atención*, *Capacidad deseada*, *Llegada Random*, *Tasa máxima de finalización*) o cualquiera de los cuatro flujos (*Tasa de llegada*, *Tasa de finalización*, *Tasa de contratación*, *Tasa de Salida*).
* En la esquina superior derecha del gráfico se actualizan automáticamente la ecuación y los indicadores **Mín**, **Prom**, **Máx** y **Final** de la variable elegida.

#### D. Guardar, Cargar y Eliminar Escenarios en MySQL (`tallerpc4`)
1. **Guardar Simulación en BD**:
   * Ajuste las perillas al escenario deseado y haga clic en **`💾 Guardar Simulación en BD`**.
   * Ingrese un **nombre** identificativo y una **descripción** opcional en la ventana emergente y confirme con **`Guardar en tallerpc4`**.
   * Se almacenarán tanto los parámetros como los 91 registros de la serie temporal exacta en MySQL.
2. **Cargar Simulación Guardada**:
   * Seleccione cualquier escenario en el desplegable **`Cargar Simulación Guardada`** (o pulse **`📂 Cargar`**).
   * Las 3 perillas, las tarjetas KPI y los 3 gráficos adoptarán de inmediato los datos recuperados desde MySQL.
3. **Eliminar Escenario**:
   * Con un escenario seleccionado en la lista, pulse el botón **`🗑`** para borrarlo de `simulaciones` (sus series asociadas en `resultados_simulacion` se eliminan en cascada).

---

## 5. Referencia de Endpoints API REST

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/` | Renderiza la interfaz web principal con el estado inicial de PySD y MySQL. |
| `GET` | `/api/parametros` | Retorna los valores por defecto, mínimos y máximos vigentes de las 3 perillas y el origen activo (`Hospitalatencion.py` o `MySQL`). |
| `POST` | `/api/simular` | Recibe JSON con los valores de las 3 perillas, ejecuta PySD en tiempo real y devuelve `series` (91 pasos) y `kpis`. |
| `GET` | `/api/simulaciones` | Lista las simulaciones guardadas en `tallerpc4.simulaciones` y el estado de conexión SQL. |
| `POST` | `/api/simulaciones` | Persiste una nueva corrida (`simulaciones` + `resultados_simulacion`) en una transacción ACID. |
| `GET` | `/api/simulaciones/<id>` | Recupera los parámetros, KPIs y serie temporal completa de una simulación almacenada. |
| `DELETE` | `/api/simulaciones/<id>` | Elimina la simulación indicada y sus resultados en cascada. |

---

## 6. Solución de Problemas Frecuentes

* **El indicador lateral muestra *"Modo Autónomo PySD"* o *"SQL Offline"*:**
  Verifique en el Panel de Control de **XAMPP** que el servicio **MySQL** esté en estado *Running* (verde) en el puerto `3306`. Aun con MySQL detenido, el simulador interactivo funciona al 100% usando los parámetros nativos de `Hospitalatencion.py`.
* **Error de permisos al activar `.venv` en PowerShell:**
  Ejecute `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` en la ventana actual de PowerShell y vuelva a lanzar `.\.venv\Scripts\Activate.ps1`, o inicie directamente con `.\.venv\Scripts\python.exe main.py`.
* **El puerto `5000` está ocupado por otro proceso:**
  Defina otro puerto antes de iniciar, por ejemplo: `$env:PORT="5050"; python main.py`.
