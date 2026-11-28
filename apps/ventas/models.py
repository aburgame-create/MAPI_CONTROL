from django.db import models


class VentaQuerySet(models.QuerySet):
    def vigentes(self):
        return self.filter(carga__estado="vigente")


class VentaFila(models.Model):
    """Una fila del informe de ventas del mes de ICON: lo que vendió un vendedor de
    un producto en el mes. Llave: mes + vendedor + código. Subir otra vez el mismo
    mes reemplaza la carga anterior."""

    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, related_name="filas_venta")
    mes = models.DateField(help_text="Primer día del mes de los datos", db_index=True)
    vendedor = models.CharField(max_length=120)
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="ventas")
    division = models.CharField("división", max_length=80, blank=True)
    familia = models.CharField(max_length=80, blank=True)
    importe = models.DecimalField("importe vendido (S/)", max_digits=14, decimal_places=2)
    unidades = models.DecimalField("unidades vendidas", max_digits=14, decimal_places=2)
    fila_excel = models.PositiveIntegerField()

    objects = VentaQuerySet.as_manager()

    class Meta:
        verbose_name = "venta del mes"
        verbose_name_plural = "ventas del mes"
        constraints = [models.UniqueConstraint(fields=["carga", "vendedor", "producto"], name="venta_unica_por_carga")]
        indexes = [models.Index(fields=["mes", "producto"])]
