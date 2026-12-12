# LUKMI AI Core

Backend comercial modular en desarrollo. Fitness, Cinema y Banking son dominios independientes.

No contiene datos de clientes, credenciales reales ni precios comerciales. No desplegar en producción hasta completar autenticación, aislamiento multiempresa, auditoría y adaptadores de proveedores. Las solicitudes de pago y asistencia no confirman cobros ni autorizan acceso.

Pruebas: instalar requirements-dev.txt y ejecutar python -m unittest discover -s fitness -v.
