# Conecta · Solicitudes entre empresas

Prototipo independiente de portafolio desarrollado con asistencia de IA. Simula la coordinación entre ICE, CNFL y RACSA con datos ficticios. No es un producto oficial, no está afiliado a estas organizaciones y no se conecta a sus sistemas.

## Probar en local

Con Python 3.12 ejecuta `python server.py` y abre http://127.0.0.1:8765/. No requiere paquetes externos. Detén el servidor con Ctrl+C. Para verificar la API ejecuta `python -B -m unittest -v test_api`.

El panel usa JavaScript, la API está escrita en Python y el historial se guarda en SQLite. La primera ejecución crea demo.sqlite3 con 12 casos de ejemplo. La cabecera X-Agency simula la identidad. Cualquier cliente local puede leer todos los casos y seleccionar una empresa. Usa únicamente datos sintéticos y mantén el servidor en localhost.

## Ensayo en dos pestañas

1. Como CNFL crea una solicitud de revisión de enlace para RACSA y conserva su número.
2. En otra pestaña elige RACSA, abre Solicitudes y filtra por Recibidas. La actualización automática tarda hasta 15 segundos.
3. Abre el caso, inicia atención, vuelve a abrirlo y registra la solución. Solo la receptora puede avanzar de Pendiente a En curso y luego a Resuelto.
4. Comprueba como CNFL la nota y las horas en el historial. Repite con ICE.

## Indicadores y conexión

El resumen cubre todo el historial y los filtros solo afectan la bandeja. Abiertas suma pendientes y en curso. La tasa divide resueltas por el total. El tiempo medio cuenta horas naturales entre creación y cierre solo para resueltas. Cada caso cuenta una vez como enviado y otra como recibido. Las fechas del historial se muestran en hora de Costa Rica.

La pestaña API ofrece un ejemplo de creación y el contrato OpenAPI. Para reintentar una creación usa el mismo Idempotency-Key y contenido. Para actualizar envía PATCH /api/v1/cases/{id} con X-Agency de destino, Content-Type application/json y cuerpo `{"status":"En curso","note":"Recibido"}`. Ante 409 vuelve a consultar el historial. Ejecuta `python -B -m unittest -v` para probar con bases temporales.

## Paso a un piloto institucional

Acordar un trámite y responsables en cada empresa, definir campos compartibles, visibilidad, retención y tiempos objetivo. Solicitar las especificaciones y entornos de prueba autorizados. Crear un adaptador por sistema que relacione su identificador interno con el caso común. Validar reintentos y conciliación con datos sintéticos antes de conectar información real.

Para un despliegue compartido hacen falta identidad corporativa verificada en servidor, permisos por usuario y caso, TLS, auditoría protegida, base administrada, respaldos y monitoreo. Mantener esta demo en localhost.


