# Subir The Warp Zone a un servidor (VPS Ubuntu)

1. Crea el servidor (Clouding u otro) con **Ubuntu 22.04 o 24.04**, mínimo 1 vCPU / 1 GB de RAM. Anota su **IP pública**.
2. (Recomendado) Un dominio, o uno gratis en duckdns.org, apuntando a esa IP. Sin dominio funciona por `http://IP`, sin candado.
3. Desde tu computadora, sube la carpeta (sin `tienda.db` ni `media` de pruebas):
   `scp -r tienda_tcg root@IP:/root/`
4. En el servidor: `ssh root@IP`, luego
   `bash /root/tienda_tcg/deploy/instalar.sh tu-dominio.com`   (o sin dominio: `bash /root/tienda_tcg/deploy/instalar.sh`)
5. Crea el dueño: `cd /opt/tienda_tcg && set -a && . /etc/tienda.env && set +a && /opt/tienda_tcg/venv/bin/python crear_usuario.py`
6. Abre `https://tu-dominio.com` en cualquier navegador o celular.
7. En el panel de escritorio: pantalla de login → enlace para cambiar servidor → escribe `https://tu-dominio.com` (queda guardado).

Las cuentas demo (`demo12345`) NO se crean en el servidor: solo existen si ejecutas `seed.py`. No lo ejecutes.

## Respaldos
Todo vive en `/var/lib/tienda` (base `tienda.db` y carpeta `media`). Respaldo: `tar czf respaldo.tar.gz /var/lib/tienda`.

## Actualizar a una versión nueva
Sube la carpeta de nuevo sobre `/opt/tienda_tcg` (sin tocar `/var/lib/tienda`) y ejecuta `systemctl restart tienda`.
Ver errores: `journalctl -u tienda -n 50`.
