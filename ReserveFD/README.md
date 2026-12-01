# ReserveFD · Sistema de Reservaciones Hoteleras

Proyecto de la Actividad 4 (Ingeniería de Software). Arquitectura en capas:
interfaz web (`static/index.html`) → API REST con Flask (`app.py`) → base de datos SQLite (`schema.sql`).

## Cómo ejecutarlo

### Visual Studio (IDE)
1. Instala la carga de trabajo **Desarrollo de Python**.
2. `Archivo > Abrir > Carpeta` y elige la carpeta `ReserveFD`.
3. En el Explorador de soluciones, clic derecho en el entorno de Python > **Instalar desde requirements.txt**.
4. Clic derecho en `app.py` > **Establecer como archivo de inicio** y pulsa **F5**.

### Visual Studio Code o terminal
```
python -m venv .venv
.venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (Linux/macOS)
pip install -r requirements.txt
python app.py
```
Abre http://127.0.0.1:5000. La base `reservefd.db` se crea sola la primera vez, con datos de prueba.

## Módulos
- **Calendario de habitaciones** (recepción, administrador y gerencia): habitaciones × días con % de ocupación, filtro por tipo y por número; clic en una celda vacía para reservar y en una reserva para cobrar, modificar o cancelar.
- **Nueva reserva** (pantalla aparte): datos del huésped, fechas, tipo, **tarifa editable a mano** y opción de registrar el cobro en el momento.
- **Bloqueos**: bloquear una habitación por fechas y motivo (no se puede reservar mientras esté bloqueada) y liberarla.
- **Habitaciones y tarifas** (administrador): agregar habitaciones, cambiar la tarifa de una habitación o de todo un tipo, y su estatus.
- **Restaurante**: se activa en Configuración si el hotel tiene restaurante; sus ventas entran a los ingresos del turno.
- **Turnos**: Mañana 06:00–14:00, Tarde 14:00–22:00 y Noche 22:00–06:00. El servidor cierra cada turno solo (revisa cada 20 s), guarda su reporte de ingresos (hospedaje + restaurante, por método de pago) y abre el siguiente. La pantalla avisa con el reporte cuando cambia el turno.

- **Pagos** (recepción, administrador y gerencia): reservas con saldo pendiente, adeudos vencidos (check-in ya ocurrido), cobros de hoy y próximos. Se puede cobrar el saldo completo o registrar un **abono**. La barra superior avisa en rojo si hay adeudos vencidos.
- **Reportes** (gerencia y administrador): **Ocupación** y **Ventas**, de un día (detalle: ocupadas, llegadas, salidas, bloqueos; ventas por turno y método) o de un rango de hasta 31 días con resumen por día. Se pueden imprimir y las ventas se descargan en CSV.

## Cuentas de prueba (contraseña 12345678)
huesped@demo.com · recepcion@demo.com · admin@demo.com · gerente@demo.com

## Endpoints (E1 a E12)
| Método | Ruta | Rol | RF |
|---|---|---|---|
| POST | /api/auth/registro | Público | RF-01 |
| POST | /api/auth/login | Público | RF-02 |
| POST | /api/auth/recuperar | Público | RF-02 |
| GET | /api/habitaciones/disponibles?entrada&salida | Huésped, recepción | RF-03 |
| POST | /api/reservas | Huésped | RF-03 |
| PUT | /api/reservas/{id} | Huésped (propias), recepción | RF-06 |
| DELETE | /api/reservas/{id} | Huésped (propias), recepción | RF-06 |
| POST | /api/reservas/{id}/cobro | Huésped | RF-04, RF-05 |
| GET | /api/reservas/{id}/comprobante | Huésped, recepción | RF-05 |
| PUT | /api/habitaciones/{id} | Administrador | RF-07 |
| GET | /api/reportes/ocupacion?desde&hasta | Gerencia, admin | RF-08 |
| GET | /api/reservas | Huésped (propias), recepción (todas) | RF-06 |

## Notas
- El **trigger** de `schema.sql` impide reservas traslapadas en la misma habitación (RNF-05).
- Contraseñas con bcrypt (factor 12) y sesión con token JWT de 1 hora (RNF-02). Cambia `RESERVEFD_SECRET` antes de usarlo en serio.
- El proveedor de pagos y el correo están **simulados** en `app.py` (`proveedor_pago` y `enviar_correo`): una tarjeta que termina en `0000` se rechaza y los correos se imprimen en la consola.
- Para usarlo con HTTPS en producción, ponlo detrás de un servidor como Nginx o un hosting con TLS.

## Si falla el inicio de sesión
- **"Abre la app desde el servidor" / "No hay conexión":** ejecuta `app.py` y entra a http://127.0.0.1:5000. No abras `static/index.html` con doble clic.
- **"401 · Correo o contraseña incorrectos":** usa `huesped@demo.com` y `12345678`. Si cambiaste datos y quieres empezar de cero, cierra el servidor, borra `reservefd.db` y vuelve a ejecutar.
- **"500 · Error interno...":** el mensaje indica el motivo. Revisa que hayas instalado `requirements.txt` en el mismo entorno de Python con el que ejecutas `app.py`.

## Fondo de la pantalla de inicio
La pantalla de login usa un fondo ilustrado. Para usar una foto real de tu hotel, guarda la imagen como `static/img/fondo.jpg` y recarga la página; la foto reemplaza al fondo ilustrado. Cambia `[NOMBRE DEL HOTEL]` en `static/index.html` (barra superior).

## Importante al actualizar
Esta versión agrega tablas y más datos de prueba. Si ya habías ejecutado una versión anterior, cierra el servidor y **borra `reservefd.db`** para que se cree con el esquema y los datos nuevos.

## Dejar el servidor siempre abierto (Windows)
1. **Mueve la carpeta** a `C:\Proyectos\ReserveFD` (fuera de tu usuario y de OneDrive) para que arranque al encender la PC, aunque nadie inicie sesión.
2. Instala **Python 3.12** desde python.org (marca *Add python.exe to PATH*).
3. Doble clic en **`instalar_inicio_automatico.bat`** y acepta el permiso de administrador. El script prepara Python, crea la tarea programada "ReserveFD", abre el puerto 5000 solo en redes privadas y prende el servidor.
4. Abre `http://127.0.0.1:5000` en esa PC. Desde otras computadoras o celulares de la misma red usa `http://IP-DE-LA-PC:5000` (el script te muestra la IP).
5. **Evita que la PC se suspenda** (si se duerme, el servidor se detiene). En PowerShell como administrador:
   ```
   powercfg /change standby-timeout-ac 0
   powercfg /change hibernate-timeout-ac 0
   ```
- Si el servidor se cae, se reinicia solo a los 5 segundos. Los errores quedan en `servidor.log`.
- **Respaldos:** cada día se copia la base de datos a la carpeta `respaldos/` (se conservan 14 días). Para restaurar, detén el servidor y reemplaza `reservefd.db` por la copia.
- Para detenerlo: `detener_servidor.bat`. Para que deje de arrancar solo: `quitar_inicio_automatico.bat` (no borra tus datos).
- Los turnos solo se cierran mientras el servidor esté prendido; si la PC estuvo apagada en un cambio de turno, el turno vencido se cierra al volver a prenderla.
- La clave de las sesiones se guarda en `secret.key` (se crea sola). No la compartas.

## ¿No ves los cambios? (versión 2.1)
La pantalla de login muestra la versión en la barra superior (`ReserveFD v2.3`). Si ves otra, estás en una copia o un servidor anterior:
1. **Cierra todos los servidores viejos.** En PowerShell: `netstat -ano | findstr :5000` y luego `taskkill /PID <número> /F` por cada línea. Si instalaste el inicio automático de una copia anterior, ejecuta primero `quitar_inicio_automatico.bat` de esa carpeta.
2. **Usa solo la carpeta nueva** (descomprime el zip en una carpeta vacía; no copies encima de la anterior).
3. **Borra `reservefd.db`** de la carpeta nueva si ya existía, para que se creen las tablas y los datos nuevos.
4. Ejecuta `python servidor.py` (o `instalar_inicio_automatico.bat`) desde la carpeta nueva y abre la página con **Ctrl+F5**.
5. Entra como `admin@demo.com` > **Config.**: ahí aparece la carpeta exacta desde la que corre el servidor.

## Endpoints agregados en la versión 2.2
| Método | Ruta | Rol |
|---|---|---|
| GET | /api/pagos/pendientes | Recepción, admin, gerencia |
| GET | /api/reportes/ocupacion/dia?fecha= | Gerencia, admin |
| GET | /api/reportes/ventas?desde=&hasta= | Gerencia, admin |
| POST | /api/reservas/{id}/cobro (campo opcional `monto` para abonos, solo personal) | Huésped, recepción, admin |

## Subir ReserveFD a la nube (VPS con Ubuntu)
Recomendado porque SQLite necesita un disco que no se borre. Pasos:
1. Crea un servidor **Ubuntu 24.04** (1 GB de RAM alcanza) en DigitalOcean, Vultr, Hetzner, Azure u otro, y anota su **IP**.
2. Compra o usa un **dominio** y crea un registro **A** que apunte a esa IP (el HTTPS se activa solo con el dominio).
3. Desde tu PC (PowerShell): `scp ReserveFD_proyecto.zip root@IP:~` y luego `ssh root@IP`.
4. En el servidor: `apt-get install -y unzip && unzip ReserveFD_proyecto.zip && cd ReserveFD`
5. `bash deploy/instalar_en_servidor.sh reservas.tuhotel.com admin@tuhotel.com 'UnaClaveLarga2026' "Nombre del hotel"`
6. Abre `https://reservas.tuhotel.com` e inicia sesión con el correo y la contraseña del paso 5.

En producción (`RESERVEFD_PRODUCCION=1`) **no hay cuentas ni datos de demostración**: solo el administrador que indicas. Se bloquea 10 minutos tras 5 intentos fallidos de inicio de sesión. La zona horaria se fija a la de México para que los turnos cierren a la hora correcta.
- **Actualizar:** sube el zip nuevo, descomprímelo y vuelve a ejecutar el mismo script (conserva los datos).
- **Respaldos:** diarios en `/var/lib/reservefd/respaldos`. Descárgalos de vez en cuando a tu PC (`scp`), porque si el servidor se pierde, también se pierden.
- **Ver errores:** `journalctl -u reservefd -f`. **Reiniciar:** `systemctl restart reservefd`.
- Con `Dockerfile` puedes usar servicios de contenedores; monta un volumen persistente en `/data` y define `RESERVEFD_SECRET`, `RESERVEFD_ADMIN_CORREO` y `RESERVEFD_ADMIN_PASSWORD`.
