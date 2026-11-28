# Manual de Mapi Control

Mapi Control es el sistema de apoyo de la distribuidora. **No reemplaza a ICON**: solo lee los Excel que se bajan de
ICON y los que manda Molitalia, los cruza y muestra lo que no cuadra. Las correcciones se siguen haciendo en ICON.

## 1. Entrar

1. En cualquier PC de la oficina, abre el navegador (Chrome o Edge) y escribe la dirección que te dio el administrador,
   por ejemplo `http://192.168.1.20:8000`. En la PC donde está instalado también funciona `http://localhost:8000`.
2. Escribe tu usuario y contraseña. La primera vez el sistema te pide cambiar la contraseña.
3. Después de 5 intentos fallidos la cuenta se bloquea 15 minutos. Si no usas el sistema 30 minutos, se cierra solo.
4. Para cambiar tu contraseña: menú **Ayuda → Mi contraseña**. Si la olvidas, el administrador la restablece.

## 2. Qué ve cada uno

| Rol | Quién | Qué puede hacer |
|---|---|---|
| Administrador | Rodrigo | Todo, más usuarios, auditoría, configuración y respaldos |
| Operaciones | Sr. Gustavo | Subir archivos, productos, kardex, peso vendido, precios, bonificaciones, indicadores |
| Ventas y peso | Ana | Subir ventas, precios, malla e informe de bonificaciones; peso vendido; precios; bonificaciones |
| Consulta | Sr. Hugo y otros | Ver inicio, productos, kardex, precios, bonificaciones e indicadores (no sube ni cambia nada) |

## 3. El Inicio

Es lo primero que se ve al entrar. Cada número es un enlace a su detalle.

- **Discrepancias**: lo que hay que revisar. Precios vendidos que no cuadran con la lista de Molitalia (y cuántos se
  vendieron por debajo del precio DIM, o sea a pérdida), productos vendidos sin precio en la lista del mes, productos
  sin peso, productos con el factor de caja por revisar y productos cuyo kardex no cuadra con el stock de ICON.
- **Estado de cargas**: la última vez que se subió cada archivo y qué falta subir este mes.
- **Ventas del mes**: soles y kilos contra el mes anterior, los productos y divisiones que más venden.
- **Bonificaciones**: promociones vigentes hoy y el resultado del cruce del último mes.
- **Precios**: cuántos productos subieron o bajaron en la última lista y las 5 variaciones más grandes.
- **Stock que preocupa**: productos sin movimiento en 60 días y productos con menos de 7 días de inventario.

## 4. Subir un archivo

Menú **Cargas → Subir archivo**. El sistema reconoce solo qué archivo es por sus columnas.

1. Elige el archivo tal como sale de ICON o como lo manda Molitalia. **No hace falta abrirlo ni cambiarle nada.**
2. Revisa la **vista previa**: cuántas filas son nuevas, cuáles reemplazan datos anteriores (con el valor de antes y el
   de ahora), cuáles se rechazaron y por qué, y los productos nuevos.
3. Revisa la fecha o el periodo de los datos. Si el archivo no la trae, elígela.
4. Pulsa **Confirmar**. Todo se guarda junto; si algo falla, no se guarda nada.

Reglas importantes:

- El mismo archivo no se puede subir dos veces (aunque tenga otro nombre).
- Si subes otra vez el mismo periodo, los datos nuevos **reemplazan** a los anteriores; los viejos no se borran.
- Si te equivocaste, en **Historial de cargas** puedes **anular** una carga escribiendo el motivo. Lo que había antes
  vuelve a contar solo.
- Si ICON entrega un reporte de exactamente 500, 1,000, 1,500… filas, el sistema avisa que pudo cortarse por el campo
  «Límite» de ICON. Vuelve a exportarlo con un límite mayor.

| Archivo | De dónde sale | Cada cuánto | Quién lo sube |
|---|---|---|---|
| Stock consolidado | ICON (inventario consolidado) | Cuando se quiera revisar stock; al menos a fin de mes | Operaciones |
| Movimientos de inventario | ICON (se baja como .xls) | Semanal o mensual; puede traslaparse, no se duplica | Operaciones |
| Ventas del mes (`01_ENERO.xlsx`) | ICON (informe de ventas) | Al cerrar cada mes | Ana / Operaciones |
| Lista de precios | Molitalia (Confites; Fanny, avenas y tomates; Mascotas) | Cada vez que llega una lista nueva | Ana / Operaciones |
| Malla de bonificaciones | Molitalia | Cada mes | Ana / Operaciones |
| Informe de bonificaciones | Molitalia (se lo mandan a Ana) | Cada vez que llega | Ana |

## 5. Tareas de cada mes

**Ana, al cerrar el mes (peso vendido):**

1. Sube el informe de ventas del mes (por ejemplo `10_OCTUBRE.xlsx`) y confirma el mes y el año.
2. Entra a **Consultas → Peso vendido**. Si arriba dice «Productos sin peso», escribe el peso por unidad en kilos de
   cada uno (por ejemplo 0.900 para 900 g) y pulsa Guardar. Se recuerda para los meses siguientes.
3. Pulsa **Descargar Excel con PESO**: es el mismo Excel que subiste, con la columna PESO llena fila por fila.

**Sr. Gustavo (operaciones):**

1. Sube el stock y los movimientos del periodo.
2. Revisa en el Inicio el bloque **Discrepancias** y **Stock que preocupa**.
3. En **Consultas → Resumen mensual** ve qué productos no cuadran con el stock de ICON, y en **Kardex** el detalle
   de cada uno.

**Sr. Hugo (correcciones):**

1. Revisa **Resumen mensual** y **Kardex** de los productos que no cuadran.
2. Corrige en ICON con las facturas físicas. Después, sube otra vez los movimientos o el stock para ver el cambio.

**Bonificaciones (Ana u Operaciones):**

1. Sube la malla del mes, los movimientos y el informe de bonificaciones **del mismo periodo**.
2. En **Consultas → Bonificaciones** revisa las mecánicas en rojo («Se regaló más de lo posible») y la tabla de la
   bodega 004 (lo que salió contra lo entregado).

**Precios:**

1. Sube cada lista de Molitalia cuando llegue. Se lee la hoja **DIM LIMA**.
2. En **Consultas → Precios** se ve la lista vigente y cuánto cambió cada producto.
3. En **Verificar precios** se compara lo vendido en el mes contra la lista de ese mes.

## 6. Pantallas de consulta

- **Productos**: búsqueda sin tildes, filtros por división, familia, marca y bodega, stock en cajas, picos y unidades.
  Se pueden editar solo los datos propios de Mapi: marca, peso por unidad, factor de caja, «inactivo» y notas. Los
  productos se crean solos desde los Excel de ICON.
- **Kardex**: entradas, salidas y saldo día por día de un producto en una bodega, con las bonificaciones entregadas.
- **Resumen mensual**: por producto, saldo inicial, compras, ventas, devoluciones, egresos, traslados y saldo final,
  contra el stock de ICON.
- **Indicadores**: por producto, días de inventario, rotación, días sin movimiento, más vendidos, margen y
  devoluciones. Se filtra por mes, bodega, división, familia y marca.
- **Glosario** (menú Ayuda): qué significa cada abreviatura (CAJ, PIC, DP, IGV…). Al pasar el mouse sobre una
  abreviatura subrayada también se ve su significado.

En **Peso vendido**, **Verificar precios** y **Precios** también se filtra por división, familia, marca o una
búsqueda. En **Bonificaciones** y en el **Historial de cargas** hay un buscador (DTS, código, nombre de archivo o
usuario); el historial se muestra de 50 en 50.

Todas las tablas tienen **Exportar a Excel** con lo que se ve filtrado, y el botón **Columnas** para ocultar las que
no uses (se recuerda en tu PC).

Las cantidades se muestran como **CAJ | PIC | UN** (cajas, picos sueltos y total de unidades). Si el factor de caja de
un producto está «por revisar», solo se muestra el total en unidades.

## 7. Para el administrador

### Instalar en la PC de la oficina (una sola vez)

1. Instala Python (marcando «Add Python to PATH») y GitHub Desktop. Clona el repositorio en, por ejemplo,
   `C:\MapiControl\sistema`.
2. Ejecuta `instalar.bat` y luego `crear_admin.bat`.
3. Clic derecho en `instalar_servicio.bat` → **Ejecutar como administrador**. Esto:
   - pone el sistema en modo oficina (`MAPI_DEBUG=0` en el archivo `.env`);
   - crea la tarea «Mapi Control» que lo arranca al prender la PC, aunque nadie inicie sesión;
   - abre el puerto 8000 en el firewall solo para la red local;
   - muestra las direcciones para entrar desde otras PCs.
4. Pide que en el router esta PC tenga siempre la misma IP, para que la dirección no cambie.
5. Crea los usuarios en **Administración → Usuarios**.

### Actualizar a una versión nueva

1. En GitHub Desktop: **Fetch origin** y **Pull**.
2. Clic derecho en `actualizar.bat` → **Ejecutar como administrador**. Hace un respaldo, actualiza y reinicia el
   servidor solo.

### Respaldos

- Se hace un respaldo automático cada día, con la primera visita del día, y se guardan 30 días.
- La carpeta se cambia en **Configuración** (ideal: una carpeta sincronizada con Drive o un disco externo).
- En **Administración → Respaldos** se ve el último respaldo y se puede hacer uno al momento.
- Para restaurar uno, sigue la sección «Restaurar un respaldo» del README. Antes, detén el servidor:
  `desinstalar_servicio.bat` (como administrador) y después vuelve a ejecutar `instalar_servicio.bat`.

Una vez al mes conviene **probar un respaldo** (botón «Probar» junto a un respaldo, en Administración → Respaldos). Si pasan 30 días sin
probar, el Inicio lo recuerda al administrador.

### Practicar sin tocar los datos reales

Para capacitar o probar, se puede usar una base aparte con datos inventados:

```
set MAPI_DATOS=C:\MapiControl\demo
python manage.py migrate
python manage.py datos_demo
python manage.py runserver
```

Entra con el usuario `demo` y la contraseña `Demo.Mapi.2026`. El comando solo funciona en una base vacía, así que no
puede mezclarse con la base real.

### Dónde están los datos

Todo vive en `C:\MapiControl\datos`, fuera de la carpeta del código: la base de datos (`db.sqlite3`), los respaldos, los
Excel originales de cada carga y el registro del servidor (`servidor.log`). Se puede cambiar con `MAPI_DATOS` en `.env`.

### Modo oscuro

Cada usuario puede cambiar entre modo claro y oscuro con el botón que está junto a su nombre, abajo del menú. Se
recuerda en esa PC.

### Configuración

En **Administración → Configuración**: tolerancia de precios (%), precio de referencia para verificar ventas
(precio sugerido de la lista, o precio DIM + un margen), unidad de la columna PESO del Excel para Ana (kilos o
gramos), IGV, días para «sin movimiento», días para «pocos
días de inventario», días para sugerir «inactivo», carpeta y días de los respaldos, y qué hoja de las listas de
precios aplica a Mapi y si incluye IGV.

## 8. Pendientes por confirmar con la empresa

Estos puntos no están confirmados. El sistema funciona con un valor por defecto que se puede cambiar en
Configuración sin tocar el código.

| Tema | Qué hace hoy el sistema | Qué falta saber | Dónde se cambia |
|---|---|---|---|
| Precio con que se compara lo vendido | Usa el **precio sugerido** de la lista DIM LIMA. Lo que queda por debajo del precio DIM se marca como venta a pérdida. | ¿MAPI cobra el sugerido, el precio DIM más un margen u otra lista? | Configuración → precio de referencia y margen |
| Tolerancia de precios | 2 % | ¿Cuánto se puede alejar el precio vendido sin que sea un problema? | Configuración → tolerancia |
| Lista de Mascotas | Se rechaza porque no tiene hoja DIM LIMA. | ¿Qué hoja y qué columna de precio le corresponde a MAPI? ¿MAPI compra como DEX o como DIM? Falta el archivo. | Configuración → hojas de precios |
| Unidad de PESO para Ana | Kilos. | ¿Ana usa kilos o gramos? (la columna llega vacía) | Configuración → unidad de PESO |
| «Cantidad neta» de ventas | Se toma como unidades sueltas (cuadra con los precios: spaghetti 450 g a S/ 1.80). | Confirmar con ICON o con Ana. | — |
| Lista de enero de 2026 | No hay: las ventas de enero no se pueden comparar con precios. | Conseguir la lista que regía en enero, si existe. | Subir archivo |

## 9. Si algo no funciona

| Qué pasa | Qué hacer |
|---|---|
| No abre desde otra PC | Revisa que la PC del sistema esté prendida y que la IP no haya cambiado. En esa PC, abre `http://localhost:8000`. |
| No abre ni en la misma PC | Ejecuta `instalar_servicio.bat` como administrador otra vez y mira `C:\MapiControl\datos\servidor.log`. |
| «La cuenta está bloqueada» | Espera 15 minutos o pide al administrador que la desbloquee. |
| «No reconozco este archivo» | Revisa que sea el reporte correcto. Si ICON cambió el nombre de una columna, el administrador lo agrega en **Diccionario de columnas**. |
| «Este archivo ya se subió» | Ya está cargado; búscalo en Historial de cargas. |
| Subí un archivo equivocado | Anúlalo en Historial de cargas con el motivo. |
| Aparece «Algo salió mal» | Anota qué hacías y la hora, y avisa al administrador. No se guardó nada a medias. |
