#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MAUSE KALI
Controle do mouse do Kali Linux pelo navegador do celular.

Compatibilidade:
- X11: xdotool
- Wayland: ydotool + ydotoold + /dev/uinput

O próprio script instala as dependências ausentes via APT.
Não executa o servidor como root. No Wayland, usa sudo apenas
para iniciar o daemon ydotoold que precisa acessar /dev/uinput.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "0.0.0.0"
PORT = int(os.environ.get("MAUSE_PORT", "8765"))
TOKEN = secrets.token_urlsafe(24)
SESSION = os.environ.get("XDG_SESSION_TYPE", "").lower()
BACKEND = None
YDOTOOL_SOCKET = None
DAEMON_LOG = Path.home() / ".cache" / "mause-kali-ydotoold.log"


def run(args, *, check=True, env=None, timeout=30):
    return subprocess.run(
        args, check=check, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout
    )


def sudo_prefix():
    if os.geteuid() == 0:
        return []
    if not shutil.which("sudo"):
        raise SystemExit("Não encontrei sudo. Instale sudo e tente novamente.")
    return ["sudo"]


def apt_install(packages):
    """Instala apenas pacotes ausentes; não altera a sessão gráfica."""
    prefix = sudo_prefix()
    print("Instalando dependências necessárias:", ", ".join(packages), flush=True)
    try:
        run(prefix + ["apt-get", "update"], timeout=300)
        result = run(prefix + ["apt-get", "install", "-y"] + packages, timeout=600)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        if any(term in detail.lower() for term in (
            "não foi possível localizar", "não foi possível encontrar",
            "não é possível encontrar", "não é possível localizar",
            "unable to locate package", "has no installation candidate"
        )):
            policy = subprocess.run(
                ["apt-cache", "policy"] + packages,
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            ).stdout.strip()
            raise SystemExit(
                "O APT não encontrou o pacote: " + ", ".join(packages) + "\\n"
                "Não vou trocar seus repositórios automaticamente.\\n"
                "O pacote existe no Kali Rolling; confira se os repositórios "
                "oficiais do Kali estão habilitados e atualizados.\\n"
                "Diagnóstico do APT:\\n" + (policy or "Nenhuma versão candidata.") +
                "\\nErro original: " + detail[-700:]
            )
        raise SystemExit("Falha no APT: " + detail[-1200:])
    except subprocess.TimeoutExpired:
        raise SystemExit("O APT demorou demais. Verifique a internet e tente novamente.")
    return result


def ensure_commands(commands, packages):
    missing = [cmd for cmd in commands if not shutil.which(cmd)]
    if missing:
        apt_install(packages)
    still_missing = [cmd for cmd in commands if not shutil.which(cmd)]
    if still_missing:
        raise SystemExit("Continuam faltando comandos: " + ", ".join(still_missing))


def detect_session():
    global BACKEND
    if SESSION in ("x11", "wayland"):
        BACKEND = SESSION
    elif os.environ.get("WAYLAND_DISPLAY"):
        BACKEND = "wayland"
    elif os.environ.get("DISPLAY"):
        BACKEND = "x11"
    else:
        raise SystemExit(
            "Não encontrei uma sessão gráfica. Abra o terminal dentro do "
            "Kali GNOME e execute novamente."
        )

    if BACKEND == "x11" and not os.environ.get("DISPLAY"):
        raise SystemExit("A sessão diz X11, mas DISPLAY está vazio.")
    if BACKEND == "wayland" and not os.environ.get("WAYLAND_DISPLAY"):
        raise SystemExit("A sessão diz Wayland, mas WAYLAND_DISPLAY está vazio.")


def local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("1.1.1.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def socket_ready(path):
    if not path or not os.path.exists(path):
        return False
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        sock.connect(path)
        return True
    except OSError:
        return False
    finally:
        sock.close()


def ensure_x11():
    ensure_commands(["xdotool"], ["xdotool"])


def ensure_wayland():
    global YDOTOOL_SOCKET

    # Nas versões atuais do Kali, o pacote ydotool inclui o daemon ydotoold.
    # Em instalações antigas, o daemon pode estar em pacote separado.
    if not shutil.which("ydotool"):
        apt_install(["ydotool"])
    if not shutil.which("ydotoold"):
        # Compatibilidade com distribuições que ainda separam o daemon.
        apt_install(["ydotoold"])
    missing = [cmd for cmd in ("ydotool", "ydotoold") if not shutil.which(cmd)]
    if missing:
        raise SystemExit(
            "Após a instalação ainda faltam: " + ", ".join(missing) +
            ". Confira os repositórios oficiais do Kali e execute apt update."
        )
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise SystemExit("XDG_RUNTIME_DIR não existe nesta sessão Wayland.")

    if not Path("/dev/uinput").exists():
        print("Ativando o módulo uinput do kernel...", flush=True)
        try:
            run(sudo_prefix() + ["modprobe", "uinput"], timeout=20)
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or str(exc)).strip()
            raise SystemExit("Não consegui ativar uinput: " + detail[-800:])

    if not Path("/dev/uinput").exists():
        raise SystemExit(
            "/dev/uinput continua ausente. O kernel pode não oferecer suporte "
            "a uinput. Não alterei permissões de dispositivos."
        )

    YDOTOOL_SOCKET = str(Path(runtime) / "mause-kali.sock")
    if socket_ready(YDOTOOL_SOCKET):
        return

    # Solicita a senha antes de iniciar o daemon. O servidor web continua
    # sendo executado pelo usuário normal, nunca como root.
    prefix = sudo_prefix()
    if prefix:
        try:
            subprocess.run(prefix + ["-v"], check=True)
        except subprocess.CalledProcessError:
            raise SystemExit("Autorização sudo não concedida.")

    uid, gid = str(os.getuid()), str(os.getgid())
    command = prefix + [
        "ydotoold",
        "--socket-path", YDOTOOL_SOCKET,
        "--socket-perm", "0600",
        "--socket-own", uid + ":" + gid,
    ]

    DAEMON_LOG.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(DAEMON_LOG, "a", encoding="utf-8")
    try:
        subprocess.Popen(
            command, stdin=subprocess.DEVNULL,
            stdout=log_file, stderr=subprocess.STDOUT,
            start_new_session=True
        )
    except OSError as exc:
        log_file.close()
        raise SystemExit("Não consegui iniciar ydotoold: " + str(exc))

    for _ in range(50):
        if socket_ready(YDOTOOL_SOCKET):
            log_file.close()
            return
        time.sleep(0.2)

    log_file.close()
    raise SystemExit(
        "ydotoold não criou o socket. Consulte: " + str(DAEMON_LOG) +
        ". Verifique /dev/uinput e as permissões."
    )


def input_command(*args):
    if BACKEND == "x11":
        return run(["xdotool", *map(str, args)], timeout=5)

    env = os.environ.copy()
    env["YDOTOOL_SOCKET"] = YDOTOOL_SOCKET
    return run(["ydotool", *map(str, args)], env=env, timeout=5)


def move_mouse(dx, dy):
    # Deslocamento relativo limitado para impedir saltos extremos.
    x = max(-250, min(250, round(float(dx) * 1000)))
    y = max(-250, min(250, round(float(dy) * 800)))
    if not x and not y:
        return
    if BACKEND == "x11":
        input_command("mousemove_relative", "--", str(x), str(y))
    else:
        input_command("mousemove", "-x", str(x), "-y", str(y))


def click_mouse(button):
    if BACKEND == "x11":
        input_command("click", "1" if button == "left" else "3")
    else:
        input_command("click", "0xC0" if button == "left" else "0xC1")


PAGE = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<meta name="robots" content="noindex,nofollow">
<title>Mause Kali</title>
<style>
*{box-sizing:border-box}
body{margin:0;padding:16px;background:#101827;color:#f8fafc;font-family:system-ui,sans-serif}
main{max-width:560px;margin:auto}
h2{margin:4px 0 6px}
p{color:#cbd5e1}
#pad{height:55vh;min-height:260px;max-height:520px;border:2px dashed #64748b;border-radius:16px;background:#1e293b;display:grid;place-items:center;text-align:center;touch-action:none;user-select:none;color:#e2e8f0}
.buttons{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}
button{height:58px;border:0;border-radius:12px;background:#2563eb;color:white;font-size:16px;font-weight:700}
button:active{background:#1d4ed8}
#status{min-height:24px;font-size:14px;overflow-wrap:anywhere}
</style>
</head>
<body><main>
<h2>Mause Kali 🖱️</h2>
<p>Arraste o dedo na área para mover o cursor do notebook.</p>
<div id="pad">Área do mouse<br>Toque e arraste</div>
<div class="buttons">
<button id="left">Clique esquerdo</button>
<button id="right">Clique direito</button>
</div>
<p id="status">Interface carregada.</p>
<p><small>Use somente em sua rede Wi-Fi privada. Não compartilhe este endereço.</small></p>
</main>
<script>
"use strict";
const api=location.pathname.replace(/\/$/,"")+"/api/";
const pad=document.getElementById("pad");
const status=document.getElementById("status");
let active=false,pointer=null,lastX=0,lastY=0;
let dx=0,dy=0,sending=false;

async function post(action,data){
  const response=await fetch(api+action,{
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
setInterval(flush,40);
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
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path not in ("/" + TOKEN, "/" + TOKEN + "/"):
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
            detail = (exc.stderr or exc.stdout or "").strip()
            self.reply(500, json.dumps({"error": detail[:180] or "Falha no backend"}))
        except Exception as exc:
            self.reply(500, json.dumps({"error": str(exc)[:180]}))


def main():
    if os.name != "posix":
        raise SystemExit("Este programa foi feito para Linux.")
    detect_session()
    print("Sessão detectada:", BACKEND.upper(), flush=True)

    if BACKEND == "x11":
        ensure_x11()
    else:
        ensure_wayland()

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    url = "http://" + local_ip() + ":" + str(PORT) + "/" + TOKEN + "/"
    print("\nMAUSE KALI ONLINE")
    print("Backend:", BACKEND.upper())
    print("Abra este endereço no navegador do celular:")
    print(url)
    print("\nNotebook e celular precisam estar na mesma rede Wi-Fi.")
    print("Mantenha o link privado. O endereço muda a cada execução.")
    print("Para encerrar, pressione Ctrl+C neste terminal.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando Mause Kali...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
