# Timer de monitorización

El evento `schedule` de GitHub Actions no se dispara de forma fiable en este fork, así que el
monitor de producción lo lanza un timer de systemd del contenedor cada 5 minutos.

Instalación en el contenedor:

```sh
sudo install -m 755 ops/monitor/wsm-monitor-trigger.sh /usr/local/bin/
sudo install -m 644 ops/monitor/wsm-monitor.service ops/monitor/wsm-monitor.timer /etc/systemd/system/
sudo install -d -m 700 -o alumno /etc/wsm-monitor
# token de grano fino: solo este repositorio, permiso Actions: read and write
sudo install -m 600 -o alumno /dev/stdin /etc/wsm-monitor/token
sudo systemctl daemon-reload && sudo systemctl enable --now wsm-monitor.timer
systemctl list-timers wsm-monitor.timer
```
