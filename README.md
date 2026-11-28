# Mapi Control

Sistema de apoyo a ICON para Distribución Mapi S.A.C. Lee los Excel que exportan
ICON y Molitalia y los convierte en consultas, cálculos y discrepancias.
**No reemplaza a ICON ni escribe en él**: las correcciones se siguen haciendo en ICON.

Aplicación web local (Python + Django + SQLite). Corre en una PC de la oficina y
se abre desde el navegador de las demás PCs de la red.

## Estado

| Entrega | Contenido | Estado |
|---|---|---|
| 1. Base | Login con bloqueo, usuarios y roles, auditoría, respaldo diario, configuración, glosario | ✅ Lista para probar |
| 2. Productos | Subir archivo, stock, catálogo, marcas, pesos, cajas + picos | ✅ Lista para probar |
| 3. Kardex | Movimientos e informe de bonificaciones | ✅ Lista para probar |
| 4. Peso vendido | Ventas del mes y Excel para Ana | ✅ Lista para probar |
| 5. Precios | Listas Molitalia, variación, IGV | ✅ Lista para probar |
| 6. Bonificaciones | Malla y cruce con lo entregado | ✅ Lista para probar |
| 7. Inicio | Discrepancias e indicadores | ✅ Lista para probar |
| 8. Cierre | Instalador como servicio, manual, capacitación | ✅ Lista para probar (falta la carga inicial con datos reales y la capacitación) |

## Probar en Windows (primera vez)

Necesitas Python 3.11 o más nuevo (al instalarlo, marca «Add Python to PATH»).

1. En GitHub Desktop, cambia a la rama **avance** y pulsa *Fetch origin* / *Pull*.
2. Abre la carpeta del repositorio en el Explorador y haz doble clic en **`instalar.bat`**.
   Instala las librerías y crea la base de datos en **`C:\MapiControl\datos`** (fuera de la carpeta del código).
   Tarda unos minutos la primera vez.
3. Doble clic en **`crear_admin.bat`** y escribe tu usuario (por ejemplo `rodrigo`) y una contraseña de 8 caracteres o más.
4. Doble clic en **`iniciar.bat`** y abre <http://localhost:8000> en el navegador.
   Deja esa ventana negra abierta mientras usas el sistema.
5. Para correr las pruebas automáticas: doble clic en **`probar.bat`** (todas deben terminar en `OK`).

Cada vez que haya una actualización: *Pull* en GitHub Desktop y vuelve a ejecutar `instalar.bat`
(aplica los cambios a la base de datos sin borrar nada). Luego `iniciar.bat`.

Desde otra PC de la red: abre `http://IP-DE-ESTA-PC:8000` (la IP se ve con `ipconfig`).
Si Windows pregunta por el firewall, permite el acceso en redes privadas.

## Dónde quedan los datos

La carpeta del código (la del repositorio, la que abres en VS Code) **no guarda datos**. Todo lo que es de la
empresa vive aparte, en `C:\MapiControl\datos`:

| Qué | Dónde |
|---|---|
| Base de datos | `C:\MapiControl\datos\db.sqlite3` |
| Respaldos diarios | `C:\MapiControl\datos\respaldos\` (se puede cambiar en Configuración) |
| Excel originales de cada carga | `C:\MapiControl\datos\archivos\` |
| Clave secreta del sistema | `C:\MapiControl\datos\secret_key.txt` |

Para usar otra carpeta, copia `.env.ejemplo` como `.env` y cambia `MAPI_DATOS`. El archivo `.env`, las bases de datos
y los respaldos están en `.gitignore`: nunca se suben a GitHub. Si ya tenías un `db.sqlite3` de prueba dentro de la
carpeta del código, `instalar.bat` lo mueve solo a la carpeta de datos.

## Qué trae la entrega 1

- **Login** con usuario y contraseña. 5 intentos fallidos seguidos bloquean la cuenta 15 minutos.
  La sesión se cierra sola tras 30 minutos sin uso.
- **Usuarios y 4 roles** (Administrador, Operaciones, Ventas y peso, Consulta). Cada pantalla verifica el rol en el servidor:
  escribir la dirección a mano no salta el permiso.
- **Contraseñas** guardadas con Argon2 (nadie puede verlas). El administrador las restablece y el usuario debe cambiarla al entrar.
- **Auditoría** de inicios de sesión, intentos fallidos, bloqueos, cambios de usuarios, contraseñas, configuración y glosario,
  con valor anterior y nuevo. Filtros por usuario, acción y fechas, y exportación a Excel. No se puede editar ni borrar.
- **Respaldo diario automático**: con la primera visita del día se copia la base a la carpeta de respaldos y se borran
  los de más de 30 días. El inicio avisa en verde, ámbar o rojo. La pantalla Respaldos permite respaldar ahora y probar una copia.
- **Configuración**: tolerancia de precios, IGV, días de «sin movimiento» y «pocos días de inventario», carpeta de respaldos
  y si cada hoja de precios de Molitalia incluye IGV (DIM LIMA = sí, por defecto).
- **Glosario** de abreviaturas: al pasar el cursor sobre una abreviatura subrayada se ve su significado; el administrador agrega términos.

## Qué trae la entrega 2

- **Subir archivo**: una sola pantalla. El sistema reconoce el tipo por sus columnas (en esta entrega, el stock
  consolidado de ICON; acepta .xlsx, .xls y la página HTML con extensión .xls que exporta ICON).
  - Huella del archivo: el mismo archivo no se carga dos veces aunque tenga otro nombre.
  - Vista previa antes de guardar: filas nuevas, filas que reemplazan datos (con cantidad anterior y nueva),
    rechazadas (con número de fila y motivo) y productos nuevos. Nada se guarda hasta pulsar «Confirmar».
  - Fecha de los datos: se toma del nombre del archivo (`CONSOLIDADO 16-11-2026.xlsx`); si no la trae, hay que elegirla.
  - Subir otra vez la misma fecha reemplaza la carga anterior (nunca se suma dos veces).
- **Historial de cargas** con usuario, fecha, periodo, huella, Excel original descargable y **anulación con motivo**
  (solo Administrador): la carga anulada deja de contar y la anterior vuelve a estar vigente. Nada se borra.
- **Diccionario de columnas**: si ICON renombra una columna, el aviso dice cuál falta y cuál se parece; el administrador
  la agrega como sinónimo desde la pantalla, sin tocar código.
- **Productos**: se crean solo desde el stock de ICON. Lista con búsqueda (sin importar mayúsculas ni tildes), filtros,
  stock por bodega en CAJ | PIC | UN y exportación a Excel. En la ficha se editan marca, peso, factor, inactivo y notas,
  con historial de cambios. Lo escrito a mano nunca lo pisa una carga nueva.
- **Factor de empaque** calculado del stock de ICON ((unidades − picos) ÷ cajas); si no se puede, se lee del nombre y queda
  «por revisar». **Peso por unidad** calculado de la columna «Kg» de ICON (que viene en gramos) o del nombre.
- **Marcas**: cada marca de ICON se asocia una vez a su marca general (con sugerencia automática) y los productos la heredan.
- **Inactivos sugeridos**: productos con 1 unidad o menos en el último stock (desde la entrega 3 también se exigirá
  «sin movimiento en 90 días»).

## Qué trae la entrega 3

- **Movimientos de inventario de ICON** (la página HTML con extensión .xls): cada fila se clasifica en saldo inicial,
  compra, venta, devolución, egreso (ajuste o merma) o traslado. Las filas de subtotal se ignoran. Como el reporte no
  tiene una llave fiable por fila (las compras traen documento «0»), una carga nueva **reemplaza el rango de fechas y
  bodegas** que cubre: los traslapes nunca se duplican. Si se anula, lo anterior vuelve a contar solo.
- **Informe de bonificaciones entregadas** (lo que Molitalia le manda a Ana): factura por factura, con su mecánica DTS.
  Lo puede subir el rol Ventas y peso. Periodo tomado de «FECHA INICIAL / FECHA FINAL».
- **Kardex** por producto y bodega: fecha, documento, tipo, entrada, salida, bonificación entregada, saldo según ICON y
  saldo real (restando las bonificaciones), con cajas y picos, filtro de fechas y exportación a Excel. Si el saldo no
  coincide con el que trae ICON en el reporte, se marca.
- **Resumen mensual** por producto: saldo inicial, compras, ventas, devoluciones, egresos, traslados, bonificaciones y
  saldo final, **cruzado con el stock de ICON** del último día del mes que tenga stock cargado. Muestra la diferencia sin y
  con bonificaciones, y por defecto solo los productos que no cuadran.
- **Inactivos sugeridos** ahora exige también «sin movimiento en 90 días» (configurable).

## Qué trae la entrega 4

- **Ventas del mes de ICON** (por ejemplo `01_ENERO.xlsx`): el mes se toma del nombre del archivo y el año se confirma
  antes de guardar. Se ignoran las filas «Sub Total», «Total» y el listado final de productos sin vendedor y en cero.
  Volver a subir el mismo mes **reemplaza** la carga anterior (y si se anula, vuelve la anterior). La división y la
  familia de cada producto se actualizan con lo que trae ICON.
- **Peso vendido** (menú Consultas): unidades vendidas × peso por unidad, con totales del mes y desglose por división,
  vendedor y producto. Arriba se ve cuántos productos no tienen peso.
- **Completar pesos pendientes**: si un producto no tiene peso (no se pudo leer del nombre ni del stock), se escribe a
  mano en kilos desde la misma pantalla. Queda en auditoría y las cargas futuras no lo sobrescriben.
- **Descargar Excel con PESO**: devuelve el mismo Excel que se subió, igualito, pero con la columna PESO llena (en kg)
  fila por fila. Es el archivo que Ana usa a fin de mes.

Prueba sugerida: Subir archivo → elegir `01_ENERO.xlsx` → confirmar Enero y el año → Consultas → Peso vendido →
Descargar Excel con PESO.

## Qué trae la entrega 5

- **Listas de precios de Molitalia**: se suben igual que los demás archivos. Se lee solo la hoja marcada en
  Configuración como «la que aplica a Mapi» (DIM LIMA), con su precio DIM (crédito 2) y su precio sugerido. La fecha
  de vigencia («01.08.2026») se toma de la lista. Las listas anteriores se guardan; si llega otro archivo con la misma
  vigencia, solo se reemplazan los productos que trae. Los productos que aún no están en ICON no se crean: su precio se
  guarda y se usa cuando aparezcan.
- **Precio por unidad**: la lista trae el precio por CAJ, DP, BOL o UN; se divide entre las unidades
  que trae esa presentación usando el factor de empaque de ICON (o el nombre si el producto no está en ICON). Se
  muestra con y sin IGV.
- **Precios** (menú Consultas): la lista vigente en una fecha, con la variación de cada producto frente a su precio
  anterior (en soles y en %), cuántos subieron o bajaron y las 5 mayores variaciones. Filtros y exportación a Excel.
- **Verificar precios**: para un mes de ventas, el precio vendido por unidad (ICON viene sin IGV, se le suma el 18%)
  contra el precio sugerido de la lista de ese mes, con la tolerancia de Configuración. Marca las ventas por debajo del
  precio DIM (a pérdida), los productos vendidos sin precio en la lista y cuántos vendedores vendieron por debajo; al
  hacer clic se ve el precio de cada vendedor.

Prueba sugerida: Subir archivo → las listas de Confites y de Fanny/avenas/tomates → Consultas → Precios. Para la
verificación hace falta la lista que regía en el mes de las ventas subidas.

## Qué trae la entrega 6

- **Malla de bonificaciones de Molitalia**: se lee por nombre de columna (junio y octubre tienen columnas distintas y
  empiezan en otra posición). Guarda cada mecánica: códigos que activan la promoción y códigos de regalo (varios
  separados por «/»), cantidades y unidades (UN, DP, BOL, CAJ), ciudad e inicio/fin. Volver a subir una mecánica
  (mismo DTS e inicio) la reemplaza; las de otros meses se conservan. Las que no son para Lima se guardan pero no se
  usan en el cruce.
- **Bonificaciones** (menú Consultas), para el periodo que elijas:
  - **Por mecánica**: con lo vendido de los productos de compra (movimientos de ICON, ventas menos devoluciones) se
    calcula el **máximo** que se pudo regalar y se compara con lo entregado según el informe de bonificaciones (por
    código DTS). Es un máximo porque la promoción se cumple factura por factura: regalar menos es normal; regalar
    más es una alerta. Las cajas y displays se pasan a unidades con el factor de empaque de ICON.
  - **Bodega 004**: lo que salió de la bodega de bonificaciones según ICON contra lo entregado según el informe.
  - Avisa si faltan movimientos o informe para ese periodo. Exportación a Excel.
- **Malla de bonificaciones** (menú Consultas): la malla guardada, con búsqueda por DTS, código o producto.

Prueba sugerida: Subir archivo → la malla del mes, los movimientos y el informe de bonificaciones **del mismo mes** →
Consultas → Bonificaciones.

## Qué trae la entrega 7

- **Inicio** con seis bloques, cada uno con enlace a su detalle:
  - **Discrepancias**: precios vendidos que no cuadran con la lista (y cuántos a pérdida), productos vendidos sin
    precio en la lista del mes, productos sin peso, factores de empaque por revisar y productos cuyo kardex no cuadra
    con el stock de ICON.
  - **Estado de cargas**: la última carga de cada tipo y qué falta subir este mes.
  - **Ventas del mes**: soles y kilos contra el mes anterior, los 5 productos y las divisiones que más venden
    (solo Administrador, Operaciones y Ventas).
  - **Bonificaciones**: mecánicas vigentes hoy y el resultado del cruce del último mes.
  - **Precios**: cuántos subieron o bajaron y las 5 mayores variaciones.
  - **Stock que preocupa**: productos sin movimiento en 60 días y con menos de 7 días de inventario (los días se
    cambian en Configuración).
- **Indicadores por producto** (menú Principal): stock en CAJ | PIC | UN, vendido en unidades, soles y kilos,
  devoluciones, venta diaria, días de inventario, rotación, días sin movimiento y margen (si hay ventas del mes y
  costo en el stock). Filtros por mes, bodega, división, familia y marca; varios órdenes; exportación a Excel.

## Qué trae la entrega 8

- **Servidor para la oficina** con Waitress (estable en Windows) y los archivos de pantalla servidos por WhiteNoise, así
  funciona en modo oficina (`MAPI_DEBUG=0`) sin depender del modo de prueba.
- **`instalar_servicio.bat`** (como administrador): deja el sistema arrancando solo al prender la PC (tarea programada
  «Mapi Control», aunque nadie inicie sesión), abre el puerto 8000 en el firewall solo para la red local y muestra las
  direcciones para entrar desde otras PCs. Si el servidor se cae, se levanta solo en 10 segundos.
- **`actualizar.bat`** (como administrador): respaldo, librerías, base de datos y reinicio del servidor.
- **`desinstalar_servicio.bat`**: quita el arranque automático (no borra datos).
- Página de error propia y registro del servidor en `C:\MapiControl\datos\servidor.log`.
- **Manual de uso** en [docs/MANUAL.md](docs/MANUAL.md): entrar, roles, el Inicio, cómo subir cada archivo, las tareas
  de cada mes (Ana, Sr. Gustavo, Sr. Hugo), las pantallas y la parte del administrador.

Prueba sugerida en tu PC: clic derecho en `instalar_servicio.bat` → Ejecutar como administrador; luego abre
`http://localhost:8000` y, desde otra PC o celular en la misma red, la dirección que muestra.

## Mejoras después de la entrega 8

- **Filtros** por división, familia, marca y búsqueda en Peso vendido, Verificar precios y Precios; buscador en
  Bonificaciones y en el Historial de cargas (con páginas de 50).
- **Modo oscuro** por usuario (botón junto al nombre, abajo del menú).
- **Aviso mensual** en el Inicio para probar la restauración de un respaldo.
- **Datos de demostración** para capacitar: `python manage.py datos_demo` en una base vacía (ver el manual, sección 7).
- Corregido: el Kardex sin producto elegido daba error.

## Restaurar un respaldo

1. Cierra la ventana de `iniciar.bat` (el sistema debe estar detenido).
2. Abre una ventana de comandos en la carpeta del sistema y ejecuta:
   ```
   .venv\Scripts\activate
   python manage.py restaurar_respaldo "RUTA\DEL\RESPALDO\mapi_2026-11-26_080000.sqlite3"
   ```
   Escribe `SI` para confirmar. La base actual se guarda antes como `antes_de_restaurar_....sqlite3`.
3. Vuelve a abrir `iniciar.bat`.

Otros comandos útiles: `python manage.py respaldar` (respaldo inmediato) y `python manage.py probar_respaldo`
(revisa que el último respaldo esté sano, sin cambiar nada).

## Si algo no funciona

| Qué pasa | Qué hacer |
|---|---|
| `instalar.bat` dice que no encuentra Python | Reinstala Python marcando «Add Python to PATH» |
| «La cuenta está bloqueada» | Espera 15 minutos o pide al administrador que la desbloquee en Usuarios |
| Olvidé mi contraseña | El administrador la restablece en Usuarios → Restablecer contraseña |
| El inicio dice que el respaldo falló | Revisa en Configuración que la carpeta de respaldos exista y tenga permiso de escritura |
| No encuentro la base de datos | Está en `C:\MapiControl\datos\db.sqlite3`, no en la carpeta del código |
| Desde otra PC no abre | Confirma que `iniciar.bat` está abierto y que el firewall permite Python en redes privadas |

## Para quien programa

- Apps en `apps/`: `core` (inicio, configuración, respaldos), `cuentas` (usuarios, roles, login),
  `auditoria`, `catalogo` (glosario; luego productos). Cada entrega agrega sus apps.
- Permisos: decorador `rol_requerido(...)` en `apps/cuentas/permisos.py`.
- Auditoría: `apps.auditoria.servicios.registrar(...)`.
- Abreviaturas en plantillas: `{% abbr "CAJ" %}`.
- Colores en variables CSS en `static/css/mapi.css` (preparado para modo oscuro).
- Pico CSS y HTMX están copiados en `static/vendor/` para que funcione sin internet.
- No subir datos reales de la empresa al repositorio: los tests usan datos de prueba.
