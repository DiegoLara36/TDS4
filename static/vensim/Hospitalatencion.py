"""
Python model 'Hospitalatencion.py'
Translated using PySD
"""

from pathlib import Path
import numpy as np

from pysd.py_backend.functions import if_then_else
from pysd.py_backend.statefuls import Integ
from pysd import Component

__pysd_version__ = "3.15.0"

__data = {"scope": None, "time": lambda: 0}

_root = Path(__file__).parent


component = Component()

#######################################################################
#                          CONTROL VARIABLES                          #
#######################################################################

_control_vars = {
    "initial_time": lambda: 0,
    "final_time": lambda: 90,
    "time_step": lambda: 1,
    "saveper": lambda: time_step(),
}


def _init_outer_references(data):
    for key in data:
        __data[key] = data[key]


@component.add(name="Time")
def time():
    """
    Current time of the model.
    """
    return __data["time"]()


@component.add(
    name="FINAL TIME", units="Day", comp_type="Constant", comp_subtype="Normal"
)
def final_time():
    """
    The final time for the simulation.
    """
    return __data["time"].final_time()


@component.add(
    name="INITIAL TIME", units="Day", comp_type="Constant", comp_subtype="Normal"
)
def initial_time():
    """
    The initial time for the simulation.
    """
    return __data["time"].initial_time()


@component.add(
    name="SAVEPER",
    units="Day",
    limits=(0.0, np.nan),
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"time_step": 1},
)
def saveper():
    """
    The frequency with which output is stored.
    """
    return __data["time"].saveper()


@component.add(
    name="TIME STEP",
    units="Day",
    limits=(0.0, np.nan),
    comp_type="Constant",
    comp_subtype="Normal",
)
def time_step():
    """
    The time step for the simulation.
    """
    return __data["time"].time_step()


#######################################################################
#                           MODEL VARIABLES                           #
#######################################################################


@component.add(
    name="Tiempo minimo de atencion",
    limits=(0.02, 0.5),
    comp_type="Constant",
    comp_subtype="Normal",
)
def tiempo_minimo_de_atencion():
    return 0.33


@component.add(
    name="Acumulacion de pacientes",
    comp_type="Stateful",
    comp_subtype="Integ",
    depends_on={"_integ_acumulacion_de_pacientes": 1},
    other_deps={
        "_integ_acumulacion_de_pacientes": {
            "initial": {},
            "step": {
                "tasa_de_llegada_de_pacientes": 1,
                "tasa_de_finalizacion_de_atencion": 1,
            },
        }
    },
)
def acumulacion_de_pacientes():
    return _integ_acumulacion_de_pacientes()


_integ_acumulacion_de_pacientes = Integ(
    lambda: tasa_de_llegada_de_pacientes() - tasa_de_finalizacion_de_atencion(),
    lambda: 12,
    "_integ_acumulacion_de_pacientes",
)


@component.add(
    name="Llegada Random",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"acumulacion_de_pacientes": 1, "time": 2},
)
def llegada_random():
    return if_then_else(
        acumulacion_de_pacientes() > 7,
        lambda: float(np.random.uniform(4, 29, size=())),
        lambda: float(np.random.uniform(12, 29, size=())),
    )


@component.add(
    name="Tasa de llegada de pacientes",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"llegada_random": 1},
)
def tasa_de_llegada_de_pacientes():
    return llegada_random()


@component.add(
    name="Capacidad de servicio",
    comp_type="Stateful",
    comp_subtype="Integ",
    depends_on={"_integ_capacidad_de_servicio": 1},
    other_deps={
        "_integ_capacidad_de_servicio": {
            "initial": {},
            "step": {"tasa_de_contratacion": 1, "tasa_de_salida": 1},
        }
    },
)
def capacidad_de_servicio():
    return _integ_capacidad_de_servicio()


_integ_capacidad_de_servicio = Integ(
    lambda: tasa_de_contratacion() - tasa_de_salida(),
    lambda: 2,
    "_integ_capacidad_de_servicio",
)


@component.add(
    name="Capacidad deseada de atencion",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"acumulacion_de_pacientes": 1, "tiempo_objetivo_de_atencion": 1},
)
def capacidad_deseada_de_atencion():
    return acumulacion_de_pacientes() / tiempo_objetivo_de_atencion()


@component.add(
    name="Deficit de capacidad",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"capacidad_deseada_de_atencion": 1, "capacidad_de_servicio": 1},
)
def deficit_de_capacidad():
    return capacidad_deseada_de_atencion() - capacidad_de_servicio()


@component.add(
    name="Tasa de contratacion",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"deficit_de_capacidad": 1, "tiempo_para_ajutsar_la_fuerza_laboral": 1},
)
def tasa_de_contratacion():
    return deficit_de_capacidad() / tiempo_para_ajutsar_la_fuerza_laboral()


@component.add(
    name="Tasa de finalizacion de atencion",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"tasa_maxima_de_finalizacion": 1, "capacidad_de_servicio": 1},
)
def tasa_de_finalizacion_de_atencion():
    return float(np.minimum(tasa_maxima_de_finalizacion(), capacidad_de_servicio()))


@component.add(
    name="Tasa de Salida",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"deficit_de_capacidad": 2, "tiempo_para_ajutsar_la_fuerza_laboral": 1},
)
def tasa_de_salida():
    return if_then_else(
        deficit_de_capacidad() < 0,
        lambda: -deficit_de_capacidad() / tiempo_para_ajutsar_la_fuerza_laboral(),
        lambda: 0,
    )


@component.add(
    name="Tasa maxima de finalizacion",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"acumulacion_de_pacientes": 1, "tiempo_minimo_de_atencion": 1},
)
def tasa_maxima_de_finalizacion():
    return acumulacion_de_pacientes() / tiempo_minimo_de_atencion()


@component.add(
    name="Tiempo de espera",
    comp_type="Auxiliary",
    comp_subtype="Normal",
    depends_on={"acumulacion_de_pacientes": 1, "tasa_de_finalizacion_de_atencion": 1},
)
def tiempo_de_espera():
    return (acumulacion_de_pacientes() / tasa_de_finalizacion_de_atencion()) * 24


@component.add(
    name="Tiempo objetivo de atencion",
    limits=(0.5, 2.0),
    comp_type="Constant",
    comp_subtype="Normal",
)
def tiempo_objetivo_de_atencion():
    return 1.5


@component.add(
    name="Tiempo para ajutsar la fuerza laboral",
    limits=(2.0, 40.0),
    comp_type="Constant",
    comp_subtype="Normal",
)
def tiempo_para_ajutsar_la_fuerza_laboral():
    return 20
