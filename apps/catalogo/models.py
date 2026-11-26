from django.core.cache import cache
from django.db import models

CLAVE_CACHE = "mapi:glosario"


class TerminoGlosario(models.Model):
    """Abreviaturas que se ven en pantalla y su significado (RNF-16)."""

    abreviatura = models.CharField(max_length=30, unique=True,
                                   error_messages={"unique": "Esa abreviatura ya está en el glosario."})
    significado = models.CharField(max_length=200)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["abreviatura"]
        verbose_name = "término del glosario"
        verbose_name_plural = "glosario"

    def __str__(self):
        return f"{self.abreviatura}: {self.significado}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        cache.delete(CLAVE_CACHE)

    def datos_auditables(self):
        return {"abreviatura": self.abreviatura, "significado": self.significado}

    @classmethod
    def diccionario(cls):
        """{abreviatura en mayúsculas: significado}, guardado en memoria."""
        datos = cache.get(CLAVE_CACHE)
        if datos is None:
            datos = {t.abreviatura.upper(): t.significado for t in cls.objects.all()}
            cache.set(CLAVE_CACHE, datos, 600)
        return datos
