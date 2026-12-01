@echo off
schtasks /end /tn ReserveFD
echo Servidor detenido. Para volver a prenderlo: schtasks /run /tn ReserveFD  (o reinicia la PC).
pause
