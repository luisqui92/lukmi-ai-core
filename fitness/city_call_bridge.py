"""Private, single-destination demo call queue. No public port or audio relay."""
import os,re,socket,socketserver,subprocess,time,stat
from pathlib import Path
from collections import deque

BRIDGE=Path("/opt/lukmi-call-bridge")
SOCKET=Path("/opt/lukmi-ai/data/city-call.sock")
NODE="/opt/lukmi-node/bin/node"

def request_call(root):
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
            s.settimeout(3)
            s.connect(str(root/"city-call.sock"))
            s.sendall(b"CALL\n")
            reply=s.recv(128).decode("ascii").strip()
        return {
            "QUEUED":{"status":"requested","text":"Solicitud de llamada al WhatsApp privado de prueba enviada al puente. No está confirmado que haya sonado ni que alguien haya contestado."},
            "BUSY":{"status":"busy","text":"Ya hay una llamada de prueba en curso."},
            "LIMIT":{"status":"limited","text":"Alcanzamos el límite de llamadas de demostración. No se inició otra llamada."}
        }.get(reply,{"status":"unavailable","text":"No se pudo iniciar la llamada de prueba."})
    except (OSError,UnicodeError):
        return {"status":"unavailable","text":"El puente de llamadas de prueba no está disponible."}

class Confirmation:
    def __init__(self):
        self.pending_until=0
        self.prompt_finished=False
        self.used=False
    def offer(self):
        if self.used:
            return {"status":"limited","text":"Solo una solicitud de llamada por conversación."}
        self.pending_until=time.monotonic()+45
        self.prompt_finished=False
        return {"status":"confirm","text":"Pregunta si quiere llamar al operador privado de demostración. Espera un sí explícito. No es un servicio municipal ni de emergencias."}
    def turn_finished(self):
        if self.pending_until>time.monotonic():
            self.prompt_finished=True
    def cancel(self):
        self.pending_until=0
        self.prompt_finished=False
        return {"status":"cancelled","text":"Llamada cancelada."}
    def confirm(self,root):
        if self.used or not self.prompt_finished or time.monotonic()>=self.pending_until:
            return {"status":"not_confirmed","text":"Primero solicita autorización verbal y espera su respuesta."}
        self.cancel()
        self.used=True
        return request_call(root)

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(2)
        try:
            command=self.rfile.readline(32)
            if command!=b"CALL\n":
                self.wfile.write(b"DENIED\n");return
            self.wfile.write(self.server.start_call()+b"\n")
        except OSError:
            pass

class Server(socketserver.UnixStreamServer):
    def __init__(self):
        self.child=None
        self.attempts=deque()
        target=BRIDGE/"destination"
        if target.stat().st_mode&0o077:
            raise RuntimeError("Destino debe tener permisos 600")
        self.number=target.read_text().strip()
        if not re.fullmatch(r"591[0-9]{8}",self.number):
            raise RuntimeError("Destino boliviano inválido")
        super().__init__(str(SOCKET),Handler)
        SOCKET.chmod(0o600)
    def service_actions(self):
        if self.child is not None and self.child.poll() is not None:
            self.child=None
    def start_call(self):
        if self.child is not None and self.child.poll() is None:
            return b"BUSY"
        now=time.monotonic()
        while self.attempts and now-self.attempts[0]>=600:
            self.attempts.popleft()
        if len(self.attempts)>=3 or (self.attempts and now-self.attempts[-1]<90):
            return b"LIMIT"
        self.attempts.append(now)
        try:
            self.child=subprocess.Popen(
                ["/usr/bin/timeout","--kill-after=5s","75s",NODE,"--max-old-space-size=128","llamar.mjs"],
                cwd=BRIDGE,stdin=subprocess.PIPE,
                env={**os.environ,"PATH":"/opt/lukmi-node/bin:/usr/bin:/bin"})
            self.child.stdin.write((self.number+"\n").encode("ascii"))
            self.child.stdin.close()
            print("Solicitud privada iniciada",flush=True)
            return b"QUEUED"
        except OSError:
            return b"ERROR"

def main():
    os.umask(0o077)
    if SOCKET.exists():
        if not stat.S_ISSOCK(SOCKET.lstat().st_mode):
            raise RuntimeError("Ruta de socket ocupada")
        SOCKET.unlink()
    try:
        with Server() as server:
            print("Puente privado listo",flush=True)
            server.serve_forever()
    finally:
        SOCKET.unlink(missing_ok=True)

if __name__=="__main__":
    main()
