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
