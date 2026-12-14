# MouseQR

Controle o mouse do computador Linux pelo navegador do celular Android, usando a mesma rede Wi-Fi.

## Requisitos

- Linux Mint ou Ubuntu com ambiente gráfico X11.
- Python 3 e suporte a ambientes virtuais.
- Celular e computador conectados à mesma rede local.
- O computador precisa estar com a sessão gráfica aberta.

## Instalação e execução

No terminal, dentro da pasta do projeto:

```bash
chmod +x start.sh
./start.sh
```

Na primeira execução, o iniciador cria o ambiente isolado `.mouseqr-venv` e instala as dependências. Se a criação do ambiente virtual falhar no Linux Mint/Ubuntu:

```bash
sudo apt update
sudo apt install python3-venv python3-tk scrot
./start.sh
```

O programa mostra o endereço local e gera `mouseqr.png`. Abra o endereço no navegador do celular ou escaneie a imagem. Os dois dispositivos precisam estar na mesma rede Wi-Fi.

## Controles

- Arrastar o dedo no touchpad: mover o cursor.
- Tocar sem arrastar: clique esquerdo.
- Botões na página: clique esquerdo, direito, do meio e rolagem.
- Ctrl+C no computador: encerrar o servidor.

## Segurança

O endereço inclui um identificador aleatório de sessão. Trate o endereço e o QR Code como uma senha: não compartilhe com terceiros. O servidor escuta na porta TCP 8765 e deve ser usado somente em uma rede confiável. Não exponha essa porta diretamente à internet.

## Solução de problemas

**Erro ao criar venv:** instale `python3-venv` conforme indicado acima.

**Erro de display ou mouse não se move:** confirme que o Linux está em uma sessão gráfica X11. O PyAutoGUI pode não funcionar corretamente em sessões Wayland.

**Celular não conecta:** confirme que os dois dispositivos estão no mesmo Wi-Fi, que o roteador permite comunicação entre clientes e que a porta TCP 8765 não está bloqueada pelo firewall.

**Porta ocupada:** encerre outra instância antes de iniciar.

## Arquivos

- `MouseQR.py`: servidor e interface web.
- `start.sh`: cria o ambiente e inicia o servidor.
- `requirements.txt`: dependências Python.
- `mouseqr.png`: QR Code temporário, gerado durante a execução e não versionado.

Os scripts antigos foram preservados. Use `./start.sh` como forma recomendada de iniciar.
