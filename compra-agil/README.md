# Panel local de Compra Ágil

Extrae la carpeta completa y haz doble clic en **Iniciar.cmd** (Windows puede mostrar solo **Iniciar**). Necesitas Python 3.11 o posterior. Mantén la consola abierta. En http://127.0.0.1:8501 pulsa **Buscar adquisiciones**. La primera búsqueda prepara Playwright y el entorno virtual. Los indicadores distinguen el trabajo actual del historial local.

El panel utiliza la biblioteca estándar de Python. El botón Detener también desactiva la repetición. Pausar y detener se aplican entre etapas, una descarga ya iniciada puede tardar en terminar. Para programar búsquedas marca la opción antes de iniciar y deja el servidor encendido. No se inician dos búsquedas simultáneas en el mismo panel. Las repeticiones terminan al cerrar el servidor.

## Compra Ágil RM con Playwright

El radar busca compras publicadas, descarga todos los anexos disponibles de cada ficha seleccionada y busca proveedores en Chile por producto. Usa Python local y un navegador. No necesita claves, LLM ni una API de búsqueda. No inicia sesión, no envía ofertas y no contacta proveedores.

## Ejecutar en Windows

Descarga la rama y abre la carpeta `compra-agil`. Se requiere Python 3.11 o posterior. Los lanzadores crean un entorno virtual, instalan las dependencias y usan Chrome o descargan Chromium.

| Lanzador | Alcance |
|---|---|
| `Prueba_3.cmd` | Tres códigos, navegador visible |
| `Buscar.cmd` | Todos los resultados vigentes de la RM por ambas grafías desde $0 hasta $7.000.000 CLP, incluidos los pendientes de monto |
| `Todos_los_montos.cmd` | Sin mínimo ni máximo. Incluye pendientes de monto |

Con el entorno instalado se puede limitar el lote a 70, sin cambiar el valor predeterminado que recorre todas las páginas.

```bat
Buscar.cmd --max 70 --visible
Buscar.cmd --solo-anexos
Buscar.cmd --solo-titulo
```

El filtro de presupuesto se aplica después de leer el listado completo. Un cero explícito se conserva como $0 y un importe ausente se deja en blanco. En ambos casos se descargan los anexos sin calcular una oferta sobre ese importe.

Cada ejecución crea una carpeta distinta en `resultados`. Abre `revision.html` para consultar la evidencia. El archivo `ruta.jsonl` registra páginas, códigos, archivos, huellas y búsquedas. `resumen.json` contiene los totales de esa ejecución. Si el proceso se interrumpe, revisa el último evento antes de usar su informe.

## Cómo se reproduce la búsqueda

La [ruta detallada](RUTA.md) relaciona cada acción manual con el código, el criterio de aceptación y el dato que se guarda.

1. Consultar el listado oficial con y sin tilde, recorrer sus páginas y quitar códigos repetidos.
2. Abrir cada ficha y descargar los anexos otra vez, aunque el código, monto, nombre o fecha coincidan con ayer.
3. Leer documentos localmente y asociar cada producto y cantidad con su tabla o fragmento.
4. Buscar el producto por nombre y especificación en Google Chile. Abrir las fichas candidatas y contrastar precios, formatos y stock con el pedido.
5. Revisar manualmente equivalencias, plazos, IVA, garantía, despacho y condiciones antes de considerar una oferta.

Cada ejecución utiliza contextos nuevos. El archivo del día anterior nunca se usa para rellenar una descarga fallida. Las consultas iguales y las páginas de comercio se comparten en memoria dentro de la misma ejecución. Cada pedido se evalúa por separado. El número de consultas web depende de las líneas distintas y de los proveedores que aparezcan.

## Pruebas

Desde la carpeta del módulo, con dependencias instaladas:

```bat
.venv\\Scripts\\python.exe -m unittest -v
.venv\\Scripts\\python.exe -m playwright install chromium
.venv\\Scripts\\python.exe prueba.py
```

La primera prueba usa PDFs generados y navegación simulada. Incluye un lote de 70 y dos versiones de un mismo adjunto. La segunda prueba de Python usa Chromium con respuestas locales interceptadas. Verifica aparte el portal real con el lanzador de tres casos. Un ensayo sintético no mide la cobertura de Google ni los tiempos de Mercado Público.
