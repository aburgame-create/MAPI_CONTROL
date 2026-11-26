"""Flujo de una carga (sección 4 y tarea 2.1):

1. Subir: se calcula la huella; si el mismo archivo ya se subió, se rechaza.
2. Se reconoce el tipo por las columnas y se valida cada fila.
3. Vista previa: nuevas, reemplazadas (valor anterior y nuevo), rechazadas y productos nuevos.
4. Confirmar: todo se guarda junto en una transacción; si algo falla, no se guarda nada.
5. Anular: la carga deja de contar y la que había antes para ese periodo vuelve a estar vigente.
"""

import hashlib
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.catalogo.servicios import actualizar_productos_desde_stock
from apps.inventario.models import Bodega, StockFila

from . import lectura
from .lectores import stock as lector_stock
from .models import Carga, EstadoCarga
from .periodo import avisos_periodo, fecha_desde_nombre


class ErrorCarga(Exception):
    def __init__(self, mensaje, columnas=None, tipo=None):
        super().__init__(mensaje)
        self.columnas = columnas or []
        self.tipo = tipo


LECTORES = {"stock": lector_stock}
MAX_EJEMPLOS = 300


def huella(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _ya_subido(h):
    return (Carga.objects.filter(huella=h, estado__in=[EstadoCarga.VIGENTE, EstadoCarga.REEMPLAZADA])
            .select_related("usuario").first())


def crear_borrador(archivo, usuario) -> Carga:
    """Recibe el archivo subido, lo valida y deja una carga en vista previa."""
    contenido = archivo.read()
    if not contenido:
        raise ErrorCarga("El archivo está vacío.")
    h = huella(contenido)
    previa = _ya_subido(h)
    if previa:
        raise ErrorCarga(
            f"Este archivo ya se subió el {timezone.localtime(previa.confirmada or previa.creada):%d/%m/%Y %H:%M} "
            f"por {previa.usuario.nombre_visible} (carga {previa.pk}, «{previa.nombre_archivo}»). "
            "No se vuelve a cargar aunque tenga otro nombre."
        )
    tablas = lectura.leer_tablas(contenido)
    tipo, hoja, tabla, fila, mapa = lectura.detectar_tipo(tablas)
    if usuario.rol not in tipo.roles:
        raise ErrorCarga(f"Tu rol no permite subir «{tipo.nombre}».")
    if not tipo.disponible:
        raise ErrorCarga(f"Reconocí el archivo como «{tipo.nombre}». Ese tipo se podrá subir desde la entrega "
                         f"{tipo.entrega}.")
    errores, _ = lectura.revisar_columnas(tipo, tabla, fila, mapa)
    if errores:
        raise ErrorCarga("Al archivo le faltan columnas obligatorias. No se cargó nada.", columnas=errores,
                         tipo=tipo)

    # Borradores viejos (más de 2 días sin confirmar) se descartan.
    for vieja in Carga.objects.filter(estado=EstadoCarga.BORRADOR, creada__lt=timezone.now() - timedelta(days=2)):
        vieja.archivo.delete(save=False)
        vieja.delete()
    existente = Carga.objects.filter(estado=EstadoCarga.BORRADOR, huella=h, usuario=usuario).first()
    if existente:
        return existente
    carga = Carga(tipo=tipo.clave, nombre_archivo=archivo.name[:255], huella=h, usuario=usuario)
    carga.archivo.save(archivo.name, ContentFile(contenido), save=False)
    carga.save()
    return carga


def analizar(carga: Carga):
    """Vuelve a leer el Excel guardado de la carga (así la confirmación usa
    exactamente lo mismo que se vio en la vista previa)."""
    with carga.archivo.open("rb") as f:
        contenido = f.read()
    tablas = lectura.leer_tablas(contenido)
    tipo, hoja, tabla, fila, mapa = lectura.detectar_tipo(tablas, tipo_forzado=carga.tipo)
    errores, desconocidas = lectura.revisar_columnas(tipo, tabla, fila, mapa)
    if errores:
        raise ErrorCarga("Al archivo le faltan columnas obligatorias.", columnas=errores, tipo=tipo)
    analisis = LECTORES[carga.tipo].analizar(tabla, fila, mapa, carga.nombre_archivo)
    if desconocidas:
        analisis.avisos.append("Columnas nuevas que el sistema no usa (se cargó igual): " + ", ".join(desconocidas))
    cortado = lectura.aviso_archivo_cortado(analisis.filas_leidas)
    if cortado:
        analisis.avisos.append(cortado)
    return analisis


def _cargas_del_periodo(tipo, fecha):
    return Carga.objects.filter(tipo=tipo, estado=EstadoCarga.VIGENTE, periodo_desde=fecha).select_related("usuario")


def vista_previa(carga: Carga, analisis, fecha):
    """Arma lo que se muestra antes de confirmar."""
    from apps.catalogo.models import Producto

    codigos = {f["codigo"] for f in analisis.filas}
    existentes = dict(Producto.objects.filter(codigo__in=codigos).values_list("codigo", "nombre"))
    nuevos = {}
    cambios_nombre = []
    for f in analisis.filas:
        if f["codigo"] not in existentes:
            nuevos.setdefault(f["codigo"], f["nombre"])
        elif existentes[f["codigo"]] != f["nombre"]:
            cambios_nombre.append({"codigo": f["codigo"], "antes": existentes[f["codigo"]], "despues": f["nombre"]})
            existentes[f["codigo"]] = f["nombre"]

    anteriores = list(_cargas_del_periodo(carga.tipo, fecha)) if fecha else []
    previos = {}
    if anteriores:
        for fila in StockFila.objects.filter(carga__in=anteriores).select_related("bodega", "producto"):
            previos[(fila.bodega.codigo, fila.producto.codigo)] = fila.unidades
    reemplazos, nuevas = [], 0
    for f in analisis.filas:
        llave = (f["bodega"], f["codigo"])
        if llave in previos:
            antes, despues = previos.pop(llave), Decimal(f["unidades"])
            reemplazos.append({"codigo": f["codigo"], "nombre": f["nombre"], "bodega": f["bodega"],
                               "antes": antes, "despues": despues, "cambia": antes != despues})
        else:
            nuevas += 1
    return {
        "anteriores": anteriores,
        "nuevas": nuevas,
        "reemplazadas": len(reemplazos),
        "reemplazos_con_cambio": [r for r in reemplazos if r["cambia"]][:MAX_EJEMPLOS],
        "cantidad_con_cambio": sum(1 for r in reemplazos if r["cambia"]),
        "dejan_de_estar": len(previos),
        "productos_nuevos": sorted(nuevos.items())[:MAX_EJEMPLOS],
        "cantidad_productos_nuevos": len(nuevos),
        "cambios_nombre": cambios_nombre[:MAX_EJEMPLOS],
        "rechazadas": analisis.rechazadas[:MAX_EJEMPLOS],
        "cantidad_rechazadas": len(analisis.rechazadas),
        "avisos": analisis.avisos + avisos_periodo(fecha, fecha, fecha_desde_nombre(carga.nombre_archivo)),
        "validas": len(analisis.filas),
        "leidas": analisis.filas_leidas,
    }


@transaction.atomic
def confirmar(carga_id: int, usuario, fecha):
    """Guarda la carga. Si ya estaba confirmada (doble clic), no hace nada."""
    carga = Carga.objects.select_for_update().get(pk=carga_id)
    if carga.estado != EstadoCarga.BORRADOR:
        return carga, False
    if fecha is None:
        raise ErrorCarga("Elige la fecha de los datos antes de guardar.")
    analisis = analizar(carga)
    if not analisis.filas:
        raise ErrorCarga("No hay ninguna fila válida para guardar.")
    previa = vista_previa(carga, analisis, fecha)

    anteriores = previa["anteriores"]
    for anterior in anteriores:
        anterior.estado = EstadoCarga.REEMPLAZADA
        anterior.save(update_fields=["estado"])

    productos, resumen = actualizar_productos_desde_stock(analisis.filas, carga)
    bodegas = {b.codigo: b for b in Bodega.objects.all()}
    StockFila.objects.bulk_create([
        StockFila(
            carga=carga, fecha=fecha, bodega=bodegas[f["bodega"]], producto=productos[f["codigo"]],
            unidades=Decimal(f["unidades"]),
            valor=Decimal(f["valor"]) if f["valor"] is not None else None,
            peso_kg=Decimal(f["peso_kg"]) if f["peso_kg"] is not None else None,
            fila_excel=f["fila"],
        )
        for f in analisis.filas
    ], batch_size=500)

    carga.estado = EstadoCarga.VIGENTE
    carga.confirmada = timezone.now()
    carga.periodo_desde = carga.periodo_hasta = fecha
    carga.periodo_origen = analisis.periodo_origen if not analisis.periodo_obligatorio else "Elegida al subir"
    carga.filas_leidas = analisis.filas_leidas
    carga.filas_nuevas = previa["nuevas"]
    carga.filas_reemplazadas = previa["reemplazadas"]
    carga.filas_rechazadas = previa["cantidad_rechazadas"]
    carga.productos_nuevos = previa["cantidad_productos_nuevos"]
    carga.avisos = previa["avisos"]
    carga.vista_previa = {
        "rechazadas": previa["rechazadas"],
        "cambios_nombre": previa["cambios_nombre"],
        "productos_nuevos": previa["productos_nuevos"],
        "reemplazos_con_cambio": [
            {**r, "antes": str(r["antes"]), "despues": str(r["despues"])} for r in previa["reemplazos_con_cambio"]
        ],
        "cambios_productos": resumen,
    }
    carga.save()
    carga.reemplaza.set(anteriores)
    registrar(
        Accion.CARGA, f"Confirmó la carga {carga.pk}: {carga.nombre_tipo} del {carga.periodo_texto} "
                      f"({len(analisis.filas)} filas, {carga.filas_rechazadas} rechazadas)",
        usuario=usuario, objeto=carga,
        despues={"archivo": carga.nombre_archivo, "huella": carga.huella, "periodo": carga.periodo_texto,
                 "reemplaza": [a.pk for a in anteriores]},
    )
    return carga, True


@transaction.atomic
def anular(carga_id: int, usuario, motivo: str):
    carga = Carga.objects.select_for_update().get(pk=carga_id)
    if carga.estado != EstadoCarga.VIGENTE:
        raise ErrorCarga("Solo se puede anular una carga vigente.")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise ErrorCarga("Escribe el motivo de la anulación (al menos 5 letras).")
    carga.estado = EstadoCarga.ANULADA
    carga.motivo_anulacion = motivo[:300]
    carga.anulada_por = usuario
    carga.anulada = timezone.now()
    carga.save()
    restauradas = []
    for anterior in carga.reemplaza.filter(estado=EstadoCarga.REEMPLAZADA):
        anterior.estado = EstadoCarga.VIGENTE
        anterior.save(update_fields=["estado"])
        restauradas.append(anterior.pk)
    registrar(Accion.CARGA_ANULADA, f"Anuló la carga {carga.pk} ({carga.nombre_tipo} del {carga.periodo_texto})",
              usuario=usuario, objeto=carga, despues={"motivo": motivo, "vuelven a estar vigentes": restauradas})
    return carga, restauradas
