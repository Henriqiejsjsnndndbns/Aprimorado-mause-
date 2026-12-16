# Aprimorado-mause-

Projeto de controle do cursor do computador pelo navegador do celular.

## Kali Linux: versão recomendada

Use o arquivo **Mause_Kali.py**. Ele detecta automaticamente a sessão gráfica:

- **X11:** instala `xdotool` automaticamente se estiver faltando.
- **Wayland:** instala `ydotool` automaticamente se estiver faltando e prepara o daemon `ydotoold`.
- Não precisa instalar bibliotecas Python externas.
- O servidor web roda como usuário normal. No Wayland, o sudo é solicitado somente para preparar `uinput` e iniciar o daemon.

### Baixar e executar

Abra um terminal dentro da sessão gráfica do Kali e execute:

```bash
cd ~/Downloads
wget -O Mause_Kali.py https://raw.githubusercontent.com/Henriqiejsjsnndndbns/Aprimorado-mause-/main/Mause_Kali.py
python3 Mause_Kali.py
```

Se não tiver `wget`, use:

```bash
curl -L -o Mause_Kali.py https://raw.githubusercontent.com/Henriqiejsjsnndndbns/Aprimorado-mause-/main/Mause_Kali.py
python3 Mause_Kali.py
```

Na primeira execução, o script pode pedir a senha do sudo para instalar os pacotes necessários. No Wayland, também pode pedir autorização para iniciar `ydotoold`.

Depois, ele mostrará um endereço parecido com `http://192.168.x.x:8765/...`. Abra esse endereço no navegador do celular. O celular e o notebook precisam estar na mesma rede Wi-Fi.

### Controles

- Arrastar o dedo na área grande: mover o cursor.
- Clique esquerdo: botão esquerdo.
- Clique direito: botão direito.
- No terminal do notebook, pressione **Ctrl+C** para encerrar.

### Segurança e limitações

- O endereço contém um token aleatório que muda a cada execução. Não compartilhe esse link.
- Use somente em uma rede Wi-Fi privada e confiável. O tráfego HTTP não é criptografado.
- Não exponha a porta 8765 à internet nem configure redirecionamento de portas no roteador.
- Wayland depende do suporte do kernel a `/dev/uinput`. Se esse dispositivo não existir ou o daemon não iniciar, o script informa o erro sem alterar permissões globais.
- Se a porta 8765 já estiver ocupada, execute com outra porta: `MAUSE_PORT=8766 python3 Mause_Kali.py`.

## Outras versões

- `Mause_Universal.py`: versão universal anterior, com detecção X11/Wayland.
- `Mause_X11_Simples.py`: versão simples exclusiva para X11.
- `Mause.py` e `MouseQR.py`: implementações anteriores; não são a primeira escolha para o Kali Wayland.

## Diagnóstico

Para conferir a sessão gráfica:

```bash
echo "$XDG_SESSION_TYPE"
echo "$DISPLAY"
echo "$WAYLAND_DISPLAY"
```

Para ver se os comandos estão instalados:

```bash
command -v xdotool
command -v ydotool
command -v ydotoold
ls -l /dev/uinput
```
