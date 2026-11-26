from dataclasses import dataclass, field


@dataclass
class Analisis:
    """Resultado de leer y validar un archivo, antes de guardar nada."""

    filas: list = field(default_factory=list)          # filas válidas (diccionarios)
    rechazadas: list = field(default_factory=list)     # [{"fila": n, "motivo": "..."}]
    avisos: list = field(default_factory=list)
    periodo_desde: object = None
    periodo_hasta: object = None
    periodo_origen: str = ""
    periodo_obligatorio: bool = False                  # True si hay que elegirlo a mano
    filas_leidas: int = 0
