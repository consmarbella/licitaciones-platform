# Ruta operativa de una adquisición

## 1. Obtener el listado del día

En [Compra Ágil](https://buscador.mercadopublico.cl/compra-agil) elegir Publicada, Metropolitana, fecha de publicación de los últimos 30 días sin mínimo de presupuesto. Aplicar el tope de $7.000.000 localmente, salvo que se use Todos_los_montos.cmd. Repetir con adquisición y adquisicion. El buscador trata las dos grafías de forma diferente. En Playwright, `radar.url` genera la URL observada con region=13, status=2 y page_number. `radar.buscar` espera tarjetas que indiquen recepción de cotizaciones. Un texto que conserva el total mientras las tarjetas están vacías no demuestra carga correcta.

* Comparar el campo de región y el total declarado contra los códigos leídos de cada consulta. Si falla una página, reintentar una vez y registrar el faltante.
* Unir ambas consultas por el código completo. El filtro de título es opcional porque la descripción también puede contener la palabra. Revisar esos casos.
* Convertir el cierre a America/Santiago, excluir vencidas y aplicar el límite solo después de deduplicar. El límite no fuerza que existan 70. Los resultados con indicios de servicios se revisan por separado.
* Evidencia en archivos de cada página, listado.csv, activas_al_inicio.csv y seleccion.txt.

## 2. Recoger la versión actual de los anexos

Abrir la ficha por código. `radar.ficha` espera la etiqueta Adjuntos hasta 105 segundos, busca enlaces en su contenedor y registra el evento download antes de cada clic. El enlace puede carecer de href. Se guarda por orden de aparición para evitar que dos nombres iguales se sobrescriban. Comprobar tamaño y formato admitido, conservar el original y calcular su SHA-256. La huella solo documenta el contenido recibido.

Una ficha vacía puede mostrar archivos. Descargar lo disponible y marcar datos incompletos. Un contador vacío no permite inferir baja competencia. Si el portal falla se conserva el diagnóstico de hoy. Nunca se consulta un anexo antiguo como sustituto.

## 3. Convertir documentos en líneas

`radar.analizar` extrae texto y fragmentos por página, hoja o tabla. `lineas.extraer_lineas` combina encabezados de cantidad y detalle, filas de características y patrones de texto. Dos cantidades incompatibles en una ficha vertical quedan pendientes. Una búsqueda por título sin desglose no acredita cantidades. El PDF, DOCX y XLSX pueden repetir líneas y hay que contrastarlos. El OCR de PDF con muy poco texto necesita Tesseract y el idioma español. Revisar manualmente DOC antiguos, imágenes, documentos comprimidos, tablas complejas y formularios incompletos.

Ejemplo de comprobación. Cuatro packs de cuatro colores exigen cuatro juegos completos o dieciséis cartuchos distribuidos correctamente. No se deben multiplicar cuatro cartuchos individuales por el precio de un kit, ni comparar una funda con el producto. El programa propone candidatos y puede omitir restricciones. Revisar el texto original junto a la extracción.

## 4. Buscar el mismo producto en Chile

`lineas.consulta` prepara nombre, modelo y medidas extraídas. Solo se envía la consulta de producto a Google, sin adjuntar archivos. Usar --solo-anexos si no se desea ninguna consulta a comercios o buscadores.

`proveedores.Motor.buscar` consulta Google Chile con site:cl, obtiene enlaces de resultados con h3, deduplica URLs y limita la exploración a seis candidatas por línea. Si no aparecen enlaces, prueba una expresión más corta si corresponde. Ante un CAPTCHA o bloqueo detectado se detiene esa búsqueda automática y se deja el enlace de revisión. Un dominio .cl por sí solo no comprueba que el comercio facture en Chile.

`Motor.visitar` lee la página de producto, título, texto y JSON-LD. `evaluar` contrasta referencias, moneda, medidas, disponibilidad y posibles accesorios. Conservar evidencia en fuentes. Comprobar manualmente factura, disponibilidad efectiva, condiciones de envío a la comuna y ficha técnica. Para requisitos de plazo o calidad, cotejar el anexo con la política del proveedor. El programa no automatiza esa última decisión.

## 5. Aceptar o dejar pendiente

En control.json y revision.html comprobar línea por línea. Sin cantidad, sin precio comparable, con stock insuficiente o con contradicciones no se debe declarar una oportunidad. La cobertura calculada se limita a las líneas detectadas. Una ficha compartida por varios pedidos no reserva inventario.

Para decidir, igualar primero la unidad comprada y la pedida. Si un pack trae 20 y se piden 90 unidades, se compran cinco packs. El subtotal automático supone una presentación por unidad de pedido. En el ejemplo hay que corregirlo manualmente. Convertir los valores netos a brutos una sola vez. Aplicar al costo el factor 1,018 y agregar flete y otros gastos. Si venta y costos tienen IVA homogéneo y crédito fiscal completo:

- Oferta de referencia = presupuesto × 0,98.
- Contribución previa a gastos generales = (oferta bruta − costo bruto total) ÷ 1,19.
- Margen sobre ventas = (oferta bruta − costo bruto total) ÷ oferta bruta.
- Priorizar más de 20% y revisar especialmente lo que quede entre 15% y 20%.

El saldo para flete es un tope. No afirma que el flete cueste cero. Una oferta al 98% tampoco predice el precio ganador. Revalidar cierre, cantidades y costo final antes de ofertar.
