#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mause Universal: controle simples do mouse pelo navegador.
Compatibilidade: X11 (xdotool) e Wayland (ydotool + ydotoold).
Funções: mover cursor, clique esquerdo e clique direito.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "0.0.0.0"
PORT = int(os.environ.get("MAUSE_PORT", "8765"))
TOKEN = secrets.token_urlsafe(24)
SESSION = os.environ.get("XDG_SESSION_TYPE", "").lower()
BACKEND = None
YDOTOOL_SOCKET = None
INPUT_LOCK = threading.Lock()


def run(args, *, env=None, check=True):
    return subprocess.run(
        args, env=env, check=check, capture_output=True,
        text=True, timeout=5
    )


def detect_session():
    global BACKEND
    if SESSION == "x11" or (not SESSION and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")):
        BACKEND = "x11"
    elif SESSION == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        BACKEND = "wayland"
    else:
        raise SystemExit(
            "Não consegui identificar X11 ou Wayland. "
            "Execute este programa dentro da sessão gráfica."
        )


def local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("1.1.1.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def ensure_x11():
    if not shutil.which("xdotool"):
        raise SystemExit("Falta xdotool. Instale: sudo apt install xdotool")


def socket_ready(path):
    if not os.path.exists(path):
        return False
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        sock.connect(path)
        return True
    except OSError:
        return False
    finally:
        sock.close()


def ensure_wayland():
    global YDOTOOL_SOCKET

    if not shutil.which("ydotool") or not shutil.which("ydotoold"):
        raise SystemExit(
            "Falta ydotool ou ydotoold. Tente: sudo apt install ydotool. "
            "Se seu Kali não oferecer esse pacote, instale ydotool pelo "
            "gerenciador de pacotes da sua versão."
        )

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise SystemExit("XDG_RUNTIME_DIR ausente na sessão Wayland.")

    if not os.path.exists("/dev/uinput"):
        print("Ativando suporte uinput do kernel...")
        subprocess.run(["sudo", "modprobe", "uinput"], check=True)

    if not os.path.exists("/dev/uinput"):
        raise SystemExit(
            "/dev/uinput não está disponível. O kernel pode não ter "
            "suporte a uinput. Não alterei permissões do sistema."
        )

    YDOTOOL_SOCKET = os.path.join(runtime, "mause-universal.sock")
    if socket_ready(YDOTOOL_SOCKET):
        return

    # O daemon precisa de acesso ao dispositivo virtual. O socket fica
    # restrito ao usuário atual, não aberto para todos os usuários.
    uid = str(os.getuid())
    gid = str(os.getgid())
    daemon = [
        "sudo", "-n", "ydotoold",
        "--socket-path", YDOTOOL_SOCKET,
        "--socket-perm", "0600",
        "--socket-own", uid + ":" + gid,
    ]

    # Solicita autenticação antes de iniciar o daemon, se necessário.
    subprocess.run(["sudo", "-v"], check=True)
    process = subprocess.Popen(
        daemon, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, start_new_session=True
    )

    for _ in range(40):
        if process.poll() is not None:
            detail = process.stderr.read().strip() if process.stderr else ""
            raise SystemExit("ydotoold não iniciou: " + detail)
        if socket_ready(YDOTOOL_SOCKET):
            return
        time.sleep(0.2)

    process.terminate()
    raise SystemExit(
        "ydotoold não criou o socket. Verifique /dev/uinput e as permissões."
    )


def input_command(*args):
    with INPUT_LOCK:
        if BACKEND == "x11":
            return run(["xdotool", *map(str, args)])
        env = os.environ.copy()
        env["YDOTOOL_SOCKET"] = YDOTOOL_SOCKET
        return run(["ydotool", *map(str, args)], env=env)


def move_mouse(dx, dy):
    # O navegador envia deslocamentos proporcionais; convertemos para pixels.
    x = max(-300, min(300, round(dx * 1000)))
    y = max(-300, min(300, round(dy * 800)))
    if x == 0 and y == 0:
        return
    if BACKEND == "x11":
        input_command("mousemove_relative", "--", x, y)
    else:
        input_command("mousemove", "-x", x, "-y", y)


def click_mouse(button):
    if BACKEND == "x11":
        input_command("click", "1" if button == "left" else "3")
    else:
        # Linux input event codes: BTN_LEFT=0x110, BTN_RIGHT=0x111.
        code = "0x110" if button == "left" else "0x111"
        input_command("click", code)


PAGE = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>Mause Universal</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:18px;background:#111827;color:#f8fafc;font-family:system-ui,sans-serif}
main{max-width:560px;margin:auto}h2{margin:4px 0 8px}p{color:#cbd5e1}
#pad{height:58vh;min-height:270px;max-height:540px;border:2px dashed #64748b;border-radius:16px;background:#1e293b;display:grid;place-items:center;text-align:center;touch-action:none;user-select:none;color:#e2e8f0}
.buttons{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}
button{height:58px;border:0;border-radius:12px;background:#2563eb;color:white;font-size:16px;font-weight:700}
button:active{background:#1d4ed8}#status{min-height:24px;font-size:14px}
</style>
</head>
<body><main>
<h2>Mause Universal</h2>
<p>Arraste o dedo na área para mover a setinha.</p>
<div id="pad">Área do mouse<br>Toque e arraste</div>
<div class="buttons">
<button id="left">Clique esquerdo</button>
<button id="right">Clique direito</button>
</div>
<p id="status">Conectando...</p>
</main>
<script>
"use strict";
const base=location.pathname.replace(/\/$/,"");
const pad=document.getElementById("pad");
const status=document.getElementById("status");
let active=false,pointer=null,lastX=0,lastY=0;
let dx=0,dy=0,sending=false;

async function post(action,data){
  const response=await fetch(base+"/api/"+action,{
    method:"POST",headers:{"Content-Type":"application/json"},
    cache:"no-store",body:JSON.stringify(data)
  });
  const result=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(result.error||"Falha na conexão");
}
async function flush(){
  if(sending||(!dx&&!dy))return;
  const x=dx,y=dy;dx=0;dy=0;sending=true;
  try{await post("move",{dx:x,dy:y});}
  catch(e){status.textContent="Erro: "+e.message;}
  finally{sending=false;}
}
setInterval(flush,35);
pad.addEventListener("pointerdown",e=>{
  active=true;pointer=e.pointerId;lastX=e.clientX;lastY=e.clientY;
  pad.setPointerCapture(pointer);e.preventDefault();
});
pad.addEventListener("pointermove",e=>{
  if(!active||e.pointerId!==pointer)return;
  dx=Math.max(-1,Math.min(1,dx+(e.clientX-lastX)/pad.clientWidth));
  dy=Math.max(-1,Math.min(1,dy+(e.clientY-lastY)/pad.clientHeight));
  lastX=e.clientX;lastY=e.clientY;e.preventDefault();
});
function stop(e){if(e.pointerId!==pointer)return;active=false;pointer=null;flush();}
pad.addEventListener("pointerup",stop);
pad.addEventListener("pointercancel",stop);
async function click(button){
  try{await post("click",{button});status.textContent="Clique enviado.";}
  catch(e){status.textContent="Erro: "+e.message;}
}
document.getElementById("left").addEventListener("click",()=>click("left"));
document.getElementById("right").addEventListener("click",()=>click("right"));
status.textContent="Interface pronta. Backend: "+(location.protocol==="http:"?"rede local":"local");
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def reply(self, status, body, content_type="application/json; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path != "/" + TOKEN and path != "/" + TOKEN + "/":
            self.reply(404, '{"error":"Não encontrado"}')
            return
        self.reply(200, PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        prefix = "/" + TOKEN + "/api/"
        path = self.path.split("?", 1)[0]
        if not path.startswith(prefix):
            self.reply(404, '{"error":"Não encontrado"}')
            return
        action = path[len(prefix):]
        if action not in ("move", "click"):
            self.reply(404, '{"error":"Ação não permitida"}')
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 1024:
                self.reply(400, '{"error":"Tamanho inválido"}')
                return
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Dados inválidos")
            if action == "move":
                dx, dy = data.get("dx"), data.get("dy")
                if type(dx) not in (int, float) or type(dy) not in (int, float):
                    raise ValueError("Movimento inválido")
                if not (-1 <= dx <= 1 and -1 <= dy <= 1):
                    raise ValueError("Movimento fora do limite")
                move_mouse(dx, dy)
            else:
                button = data.get("button")
                if button not in ("left", "right"):
                    raise ValueError("Botão inválido")
                click_mouse(button)
            self.reply(200, '{"ok":true}')
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self.reply(400, '{"error":"Dados inválidos"}')
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or "").strip() if hasattr(exc, "stderr") else ""
            self.reply(500, json.dumps({"error": detail[:180] or "Falha no backend"}))
        except Exception:
            self.reply(500, '{"error":"Não foi possível executar a ação"}')


def main():
    detect_session()
    if BACKEND == "x11":
        ensure_x11()
    else:
        ensure_wayland()

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{local_ip()}:{PORT}/{TOKEN}/"
    print("\nMAUSE UNIVERSAL ONLINE")
    print("Sessão detectada:", BACKEND.upper())
    print("Abra no navegador do celular:")
    print(url)
    print("Celular e notebook devem estar na mesma rede Wi-Fi.")
    print("Controles: mover, clique esquerdo e clique direito.")
    print("Mantenha o link privado. Ctrl+C encerra o servidor.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando Mause Universal...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
