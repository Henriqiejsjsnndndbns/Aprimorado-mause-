#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Mause X11 Simples
Controle somente do cursor e dos cliques esquerdo/direito pelo celular.
Requer Linux em sessão X11 e o programa xdotool.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "0.0.0.0"
PORT = 8765
TOKEN = secrets.token_urlsafe(24)


def xdotool(*args):
    subprocess.run(
        ["xdotool", *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=3,
    )


def local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


PAGE = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>Mause X11</title>
<style>
*{box-sizing:border-box}
body{margin:0;padding:18px;background:#111827;color:#f8fafc;font-family:system-ui,sans-serif}
main{max-width:520px;margin:auto}
h2{margin:4px 0 8px}
p{color:#cbd5e1}
#pad{height:58vh;min-height:260px;max-height:520px;border:2px dashed #64748b;border-radius:16px;background:#1e293b;display:grid;place-items:center;text-align:center;touch-action:none;user-select:none;color:#e2e8f0}
.buttons{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}
button{height:58px;border:0;border-radius:12px;background:#2563eb;color:white;font-size:16px;font-weight:700}
button:active{background:#1d4ed8}
#status{min-height:24px;font-size:14px}
</style>
</head>
<body>
<main>
<h2>Mause X11</h2>
<p>Arraste o dedo para mover a setinha.</p>
<div id="pad">Área do mouse<br>Toque e arraste</div>
<div class="buttons">
<button id="left">Clique esquerdo</button>
<button id="right">Clique direito</button>
</div>
<p id="status">Conectado ao computador.</p>
</main>
<script>
"use strict";
const pad=document.getElementById("pad");
const status=document.getElementById("status");
const api="/__TOKEN__/api/";
let active=false,pointer=null,lastX=0,lastY=0;
let dx=0,dy=0,sending=false;

async function send(action,data){
  const response=await fetch(api+action,{
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify(data),
    cache:"no-store"
  });
  if(!response.ok) throw new Error("Falha na conexão");
}

async function flush(){
  if(sending || (!dx && !dy)) return;
  const x=Math.round(dx),y=Math.round(dy);
  dx=0;dy=0;sending=true;
  try{await send("move",{dx:x,dy:y});}
  catch(e){status.textContent=e.message;}
  finally{sending=false;}
}
setInterval(flush,30);

pad.addEventListener("pointerdown",e=>{
  active=true;pointer=e.pointerId;lastX=e.clientX;lastY=e.clientY;
  pad.setPointerCapture(pointer);e.preventDefault();
});
pad.addEventListener("pointermove",e=>{
  if(!active || e.pointerId!==pointer)return;
  dx=Math.max(-350,Math.min(350,dx+e.clientX-lastX));
  dy=Math.max(-350,Math.min(350,dy+e.clientY-lastY));
  lastX=e.clientX;lastY=e.clientY;e.preventDefault();
});
function stop(e){
  if(e.pointerId!==pointer)return;
  active=false;pointer=null;flush();
}
pad.addEventListener("pointerup",stop);
pad.addEventListener("pointercancel",stop);

async function click(button){
  try{await send("click",{button});status.textContent="Clique enviado.";}
  catch(e){status.textContent=e.message;}
}
document.getElementById("left").addEventListener("click",()=>click("left"));
document.getElementById("right").addEventListener("click",()=>click("right"));
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, payload, content_type="application/json; charset=utf-8"):
        body = payload.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def authorized_path(self):
        return self.path.split("?", 1)[0].startswith("/" + TOKEN)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path != "/" + TOKEN:
            self.reply(404, '{"error":"Não encontrado"}')
            return
        self.reply(200, PAGE.replace("__TOKEN__", TOKEN), "text/html; charset=utf-8")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        prefix = "/" + TOKEN + "/api/"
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
                self.reply(400, '{"error":"Requisição inválida"}')
                return
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON inválido")

            if action == "move":
                x, y = data.get("dx"), data.get("dy")
                if type(x) not in (int, float) or type(y) not in (int, float):
                    raise ValueError("Movimento inválido")
                x = max(-250, min(250, int(x)))
                y = max(-250, min(250, int(y)))
                if x or y:
                    xdotool("mousemove_relative", "--", str(x), str(y))
            else:
                button = data.get("button")
                if button == "left":
                    xdotool("click", "1")
                elif button == "right":
                    xdotool("click", "3")
                else:
                    raise ValueError("Botão inválido")

            self.reply(200, '{"ok":true}')
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self.reply(400, '{"error":"Dados inválidos"}')
        except Exception as exc:
            print("[Mause X11] Erro:", exc, flush=True)
            self.reply(500, '{"error":"Falha ao controlar o mouse"}')

    def log_message(self, fmt, *args):
        return


def main():
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if session != "x11":
        raise SystemExit(
            "Esta versão exige uma sessão X11.\n"
            "Saia da sessão e escolha Plasma (X11) na tela de login."
        )
    if not os.environ.get("DISPLAY"):
        raise SystemExit("DISPLAY não encontrado. Abra o programa na sessão gráfica.")
    if shutil.which("xdotool") is None:
        raise SystemExit("xdotool não instalado. Instale com: sudo apt install xdotool")

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{local_ip()}:{PORT}/{TOKEN}"
    print("\nMAUSE X11 SIMPLES ONLINE")
    print("Abra este endereço no navegador do celular:")
    print(url)
    print("\nCelular e notebook precisam estar na mesma rede Wi-Fi.")
    print("Somente movimento, clique esquerdo e clique direito.")
    print("Para encerrar: Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
