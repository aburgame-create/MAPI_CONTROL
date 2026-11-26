from decimal import ROUND_HALF_UP, Decimal

from django.db import models


class PrecioQuerySet(models.QuerySet):
    def vigentes(self):
        """Filas de cargas vigentes que ninguna carga vigente posterior reemplazó."""
        return self.filter(carga__estado="vigente").exclude(reemplazada_por__estado="vigente")


class OrigenUnidades(models.TextChoices):
    UNIDAD = "unidad", "Se vende por unidad"
    FACTOR = "factor", "Factor de empaque del producto"
    NOMBRE = "nombre", "Leído del nombre"
    REVISAR = "revisar", "Por revisar"


class PrecioLista(models.Model):
    """Precio de un producto en una lista de Molitalia (RF-23).

    Las listas llegan por fecha de vigencia (01.08.2026) y en varios archivos
    (Confites; Fanny, avenas y tomates; Mascotas). Un archivo nuevo con la misma
    vigencia reemplaza solo los productos que trae; las listas anteriores se guardan.
    El precio viene por unidad de venta (CAJ, DP, BOL, UN); para comparar con ICON se
    divide entre las unidades que trae esa presentación."""

    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, related_name="precios")
    reemplazada_por = models.ForeignKey("cargas.Carga", null=True, blank=True, on_delete=models.PROTECT,
                                        related_name="precios_reemplazados")
    vigencia = models.DateField("vigente desde", db_index=True)
    hoja = models.CharField(max_length=60)
    # Por código y no por llave al producto: la lista de Molitalia trae productos que
    # quizá aún no llegaron a ICON, y los productos solo se crean desde ICON (RF-11).
    codigo = models.CharField("código", max_length=20, db_index=True)
    descripcion = models.CharField("descripción en la lista", max_length=200)
    categoria = models.CharField("categoría de la lista", max_length=80, blank=True)
    unidad_venta = models.CharField("unidad de venta", max_length=10)
    unidades_presentacion = models.PositiveIntegerField("unidades por unidad de venta")
    unidades_origen = models.CharField(max_length=10, choices=OrigenUnidades.choices)
    precio = models.DecimalField("precio por unidad de venta (S/)", max_digits=12, decimal_places=4)
    precio_sugerido = models.DecimalField("precio sugerido por unidad de venta (S/)", max_digits=12,
                                          decimal_places=4, null=True, blank=True)
    incluye_igv = models.BooleanField(default=True)
    fila_excel = models.PositiveIntegerField()

    objects = PrecioQuerySet.as_manager()

    class Meta:
        verbose_name = "precio de lista"
        verbose_name_plural = "precios de lista"
        constraints = [models.UniqueConstraint(fields=["carga", "codigo"], name="precio_unico_por_carga")]
        indexes = [models.Index(fields=["vigencia", "codigo"])]

    def _por_unidad(self, valor, igv_pct, con_igv):
        if valor is None or not self.unidades_presentacion:
            return None
        valor = valor / self.unidades_presentacion
        factor = 1 + Decimal(igv_pct) / 100
        if con_igv and not self.incluye_igv:
            valor *= factor
        elif not con_igv and self.incluye_igv:
            valor /= factor
        return valor.quantize(Decimal("0.0001"), ROUND_HALF_UP)

    def unitario(self, igv_pct, con_igv=True):
        return self._por_unidad(self.precio, igv_pct, con_igv)

    def sugerido_unitario(self, igv_pct, con_igv=True):
        return self._por_unidad(self.precio_sugerido, igv_pct, con_igv)
