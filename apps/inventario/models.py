from django.db import models


class Bodega(models.Model):
    """Solo hay 3 bodegas en la sede Comas: 01 Principal, 0003 Mermas, 004 Bonificación."""

    codigo = models.CharField(max_length=10, unique=True)
    nombre = models.CharField(max_length=60)
    nombre_corto = models.CharField(max_length=20)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "codigo"]
        verbose_name = "bodega"
        verbose_name_plural = "bodegas"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"


class StockFilaQuerySet(models.QuerySet):
    def vigentes(self):
        return self.filter(carga__estado="vigente")


class StockFila(models.Model):
    """Una fila del consolidado de inventario de ICON: stock de un producto en una
    bodega en una fecha. Nunca se borra: si se vuelve a subir la misma fecha, la
    carga anterior queda «reemplazada» y deja de contar."""

    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, related_name="filas_stock")
    fecha = models.DateField(db_index=True)
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT)
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="stock")
    unidades = models.DecimalField(max_digits=14, decimal_places=2)
    valor = models.DecimalField("valor al costo (S/)", max_digits=14, decimal_places=2, null=True)
    peso_kg = models.DecimalField(max_digits=14, decimal_places=3, null=True)
    fila_excel = models.PositiveIntegerField()

    objects = StockFilaQuerySet.as_manager()

    class Meta:
        verbose_name = "fila de stock"
        verbose_name_plural = "stock"
        constraints = [
            models.UniqueConstraint(fields=["carga", "bodega", "producto"], name="stock_unico_por_carga"),
        ]
        indexes = [models.Index(fields=["producto", "fecha"])]

    @property
    def costo_unitario(self):
        if self.valor and self.unidades:
            return self.valor / self.unidades
        return None


class TipoMovimiento(models.TextChoices):
    SALDO_INICIAL = "saldo_inicial", "Saldo inicial"
    COMPRA = "compra", "Compra"
    VENTA = "venta", "Venta"
    DEVOLUCION = "devolucion", "Devolución"
    EGRESO = "egreso", "Egreso (ajuste o merma)"
    TRASLADO = "traslado", "Traslado"


class VigentesPorRangoQuerySet(models.QuerySet):
    def vigentes(self):
        """Filas de cargas vigentes que ninguna carga vigente posterior reemplazó
        (si la carga que reemplazó se anula, estas filas vuelven a contar solas)."""
        return self.filter(carga__estado="vigente").exclude(reemplazada_por__estado="vigente")


class MovimientoFila(models.Model):
    """Una fila del reporte de movimientos de inventario de ICON, ya clasificada (RF-16).
    El reporte no tiene una llave fiable por fila (las compras traen documento «0»),
    así que una carga nueva reemplaza completo el rango de fechas y bodegas que cubre."""

    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, related_name="filas_movimiento")
    reemplazada_por = models.ForeignKey("cargas.Carga", null=True, blank=True, on_delete=models.PROTECT,
                                        related_name="movimientos_reemplazados")
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="movimientos")
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT)
    fecha = models.DateField()
    documento = models.CharField(max_length=40, blank=True)
    tipo = models.CharField(max_length=15, choices=TipoMovimiento.choices)
    detalle_icon = models.CharField("tipo en ICON", max_length=40, blank=True)
    entrada = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    salida = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    saldo_icon = models.DecimalField(max_digits=14, decimal_places=2, null=True)
    fila_excel = models.PositiveIntegerField()

    objects = VigentesPorRangoQuerySet.as_manager()

    class Meta:
        verbose_name = "movimiento"
        verbose_name_plural = "movimientos"
        indexes = [models.Index(fields=["producto", "bodega", "fecha"]), models.Index(fields=["fecha", "bodega"])]


class BonificacionEntregada(models.Model):
    """Lo que realmente se regaló, factura por factura, según el informe que Molitalia
    le manda a Ana. No sale de ICON: por eso se suma al kardex como columna aparte."""

    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, related_name="filas_bonificacion")
    reemplazada_por = models.ForeignKey("cargas.Carga", null=True, blank=True, on_delete=models.PROTECT,
                                        related_name="bonificaciones_reemplazadas")
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="bonificaciones")
    bodega = models.ForeignKey(Bodega, on_delete=models.PROTECT)
    fecha = models.DateField()
    factura = models.CharField(max_length=40)
    mecanica = models.CharField("mecánica (DTS)", max_length=20, db_index=True)
    ruta = models.CharField(max_length=40, blank=True)
    vendedor = models.CharField(max_length=120, blank=True)
    cliente_codigo = models.CharField(max_length=40, blank=True)
    cliente = models.CharField(max_length=200, blank=True)
    unidades = models.DecimalField(max_digits=14, decimal_places=2)
    fila_excel = models.PositiveIntegerField()

    objects = VigentesPorRangoQuerySet.as_manager()

    class Meta:
        verbose_name = "bonificación entregada"
        verbose_name_plural = "bonificaciones entregadas"
        indexes = [models.Index(fields=["producto", "bodega", "fecha"])]
