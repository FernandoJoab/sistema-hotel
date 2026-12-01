"""ReserveFD · servidor de producción (waitress). Es el que usa el inicio automático.
Ejecutar a mano:  python servidor.py   (para detenerlo: Ctrl+C)"""
import os, glob, socket, sqlite3, threading, time, datetime as dt
from waitress import serve
import app as A

def respaldos():
    """Copia diaria de la base de datos en la carpeta respaldos/ (conserva los últimos 14 días)."""
    carpeta = os.path.join(os.path.dirname(A.DB_PATH), "respaldos")
    os.makedirs(carpeta, exist_ok=True)
    while True:
        try:
            destino = os.path.join(carpeta, f"reservefd_{dt.date.today().isoformat()}.db")
            if not os.path.exists(destino):
                src, dst = sqlite3.connect(A.DB_PATH), sqlite3.connect(destino)
                src.backup(dst)
                dst.close()
                src.close()
                print("[RESPALDO] creado", destino, flush=True)
                for viejo in sorted(glob.glob(os.path.join(carpeta, "reservefd_*.db")))[:-14]:
                    os.remove(viejo)
        except Exception as e:
            print("[RESPALDO] error:", e, flush=True)
        time.sleep(3600)

def ip_local():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "IP-de-esta-PC"

if __name__ == "__main__":
    host, port = os.environ.get("RESERVEFD_HOST", "0.0.0.0"), int(os.environ.get("RESERVEFD_PORT", "5000"))
    threading.Thread(target=respaldos, daemon=True).start()
    print(f"ReserveFD activo · en esta PC: http://127.0.0.1:{port} · en la red del hotel: http://{ip_local()}:{port}", flush=True)
    serve(A.app, host=host, port=port, threads=8, trusted_proxy=os.environ.get("RESERVEFD_PROXY", "127.0.0.1"),
          trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto", "x-forwarded-host"}, clear_untrusted_proxy_headers=True)
