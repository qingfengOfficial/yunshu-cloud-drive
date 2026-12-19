[简体中文](../设备端配置教程.md) | **English**
> Historical document: for v2.0.0 Final deployment and device notes, see [README.en.md](../../README.en.md) and [Release Notes](RELEASE_v2.0.0.md).


![Yunshu Drive · dual-edition private cloud drive](../assets/yunshu-promo-real.png)

# Setup guide for different devices

First, deploy the server on an always-on machine, then connect using a browser or WebDAV. The defaults below are port `8088` for the Account Space edition and port `8089` for the Public Drop edition.

## 0. Check three things first

1. Install **Node.js ≥ 18** on the server machine; Node.js 22 LTS is recommended.
2. After extracting the package, you should see `一键部署.sh`, `一键部署-手机.sh`, `账户空间版/`, and `公共投递版/` in the directory.
3. Phones and other computers must be able to reach the server's LAN IP, for example `192.168.1.20`; do not use `127.0.0.1`.

Check the machine's local IP:

- Windows: `ipconfig`
- macOS / Linux: `ip addr` or `ifconfig`

## 1. Windows

### Option A: Git Bash one-click deployment (recommended)

1. Install [Node.js 22 LTS](https://nodejs.org/) and [Git for Windows](https://git-scm.com/download/win).
2. Extract `yunshu-drive-v1.0.3.zip`.
3. Right-click in an empty area of the package directory and select **Git Bash Here**.
4. Run:

```bash
bash 一键部署.sh
```

5. Note the admin token printed in the terminal, or open `运行信息.txt` in the package directory.
6. Open `http://127.0.0.1:8088/` in a browser; other devices on the same LAN should visit `http://你的电脑IP:8088/`.

### Option B: Manual startup with PowerShell

For users already familiar with Node.js. First copy the `账户空间版` directory, then run:

```powershell
cd .\账户空间版
node server.js
```

The first run generates the configuration and a random token in that directory. For production, using the one-click deployment script is still recommended to avoid missing settings during manual configuration.

### Allow the ports through the firewall

Open PowerShell as Administrator:

```powershell
New-NetFirewallRule -DisplayName "Yunshu 8088" -Direction Inbound -LocalPort 8088 -Protocol TCP -Action Allow
New-NetFirewallRule -DisplayName "Yunshu 8089" -Direction Inbound -LocalPort 8089 -Protocol TCP -Action Allow
```

## 2. macOS

1. Install Node.js:

```bash
brew install node@22
```

2. Extract the package and enter the directory:

```bash
unzip yunshu-drive-v1.0.3.zip
cd 云枢网盘-双版本
bash 一键部署.sh
```

3. Visit `http://127.0.0.1:8088/` in a browser.
4. Other devices should visit `http://Mac的局域网IP:8088/`; on first listen, macOS may prompt "Allow Node to accept incoming connections"; choose Allow.

Routine management:

```bash
bash 一键部署.sh status
bash 一键部署.sh restart
bash 一键部署.sh stop
```

## 3. Linux

```bash
node -v   # requires >= 18
unzip yunshu-drive-v1.0.3.zip
cd 云枢网盘-双版本
bash 一键部署.sh
```

Allow the ports through the firewall (using ufw as an example):

```bash
sudo ufw allow 8088/tcp
sudo ufw allow 8089/tcp
```

On a machine with root + systemd, you can install it to start automatically at boot:

```bash
sudo bash 一键部署.sh --systemd
```

On non-root machines, simply use nohup mode; do not start a regular user's data directory with `sudo`, as this can cause permission conflicts.

## 4. NAS / Docker

On a NAS, running Node 22 in Docker is recommended; mount the entire edition directory into the container. The following example uses Synology `/volume1/docker/yunshu`:

```bash
docker run -d --name yunshu-account \
  --restart unless-stopped \
  -p 8088:8088 \
  -v /volume1/docker/yunshu/account:/app \
  -w /app \
  node:22 node server.js
```

Start a separate container for the Public edition, change the port to `8089`, and mount the `public` directory:

```bash
docker run -d --name yunshu-public \
  --restart unless-stopped \
  -p 8089:8089 \
  -v /volume1/docker/yunshu/public:/app \
  -w /app \
  node:22 node server.js
```

Place the corresponding edition's `server.js`, `index.html`, and `config.json` in the mounted directory. Do not let the two containers share the same data directory.

## 5. Phones / tablets

### First, a clarification: phones are clients by default

On phones and tablets, you cannot deploy directly by double-clicking `一键部署.sh` as you can on Windows. By default, mobile devices act only as clients: access the service through a browser or a WebDAV client.

- **iPhone / iPad**: Cannot run the Node.js server and can only act as a client; do not follow the "phone deployment" steps.
- **Android**: You can run the Node.js server through **Termux**, but this is experimental; phone sleep, manufacturer power-saving policies, and Termux background restrictions may all cause the service to go offline.

### Android Termux deployment (experimental)

1. Install Termux from **F-Droid**; do not use the outdated version from Google Play.
2. Open Termux and run:

```bash
pkg update && pkg upgrade -y
pkg install nodejs-lts unzip -y
termux-wake-lock
```

3. Put the installation package in a directory the phone can access. If you need access to Downloads, run this first:

```bash
termux-setup-storage
```

4. Extract the package and enter the directory:

```bash
unzip ~/storage/downloads/yunshu-drive-v1.0.3.zip -d ~/
cd ~/云枢网盘-双版本
bash 一键部署-手机.sh
```

5. The script starts the Account edition and the Public edition and writes `运行信息-手机.txt`.
6. Other devices on the same Wi-Fi can access it at:

```text
http://手机局域网IP:8088/
```

7. Check status / restart / stop:

```bash
bash 一键部署-手机.sh status
bash 一键部署-手机.sh restart
bash 一键部署-手机.sh stop
```

Notes:

- Do not use `127.0.0.1` for access from other devices; it points to the device itself.
- Termux must stay alive in the foreground or background on the phone; disable battery optimization for Termux in the system settings.
- If a port is already in use: `bash 一键部署-手机.sh --account-port 8098 --public-port 8099`.
- Using a phone as a server is not suitable for long-term public internet use; for long-term operation, use a NAS, a software router, or a small Linux host.

### Using a phone as a client

- iPhone / iPad: Open `http://服务器IP:8088/` in Safari; Share → Add to Home Screen.
- Android: Open the same address in Chrome / Edge; menu → Add to Home screen / Install app.
- Log in with the account `admin`; the password is the admin token in `运行信息.txt`.

### WebDAV on phones

The Account Space edition supports WebDAV; the Public Drop edition does not.

| OS | Recommended client | Address |
|---|---|---|
| iOS / iPadOS | Documents by Readdle | `http://服务器IP:8088/dav/` |
| Android | Solid Explorer / FolderSync | `http://服务器IP:8088/dav/` |
| macOS | Finder → Go → Connect to Server | `http://服务器IP:8088/dav/` |
| Windows | RaiDrive / Mountain Duck | `http://服务器IP:8088/dav/` |
| Linux | rclone / davfs2 | `http://服务器IP:8088/dav/` |

WebDAV login details:

- Username: `admin` (or a member account)
- Password: admin token / member password
- Path: `/dav/`

> Windows File Explorer's direct WebDAV mapping has significant limitations with HTTP + Basic; prefer RaiDrive or Mountain Duck.

## 6. Public access and HTTPS

Do not expose `8088/8089` directly to the public internet. Recommended:

1. Use Caddy / Nginx for an HTTPS reverse proxy;
2. Proxy only the Account edition or the ports you need;
3. Use a dedicated domain for the Public Drop edition, and clearly inform users that it is an anonymous space;
4. Enable the firewall and allow only the internal addresses required by the reverse proxy.

Caddy example:

```caddyfile
yunshu.example.com {
    reverse_proxy 127.0.0.1:8088
}
```

## 7. Common issues

**Mobile deployment fails**

- iPhone / iPad cannot run the server and can only act as a client.
- Android requires Termux with `nodejs-lts` and `unzip` installed; the old Termux version from the Play Store may not support Node ≥ 18.
- If a port is in use, switch ports: `--account-port 8098 --public-port 8099`.
- Phone sleep may kill background processes; run `termux-wake-lock` first and disable battery optimization.

**Other devices cannot access it**

- Confirm that you are accessing the server's LAN IP, not `127.0.0.1`.
- Confirm that the firewall allows the ports.
- Confirm that the phone and the server are on the same Wi-Fi / VLAN.

**Port is already in use**

```bash
bash 一键部署.sh --account-port 8098 --public-port 8099
```

**Forgot the admin token**

```bash
bash 一键部署.sh token
```

**Want to start only the Account edition**

```bash
bash 一键部署.sh --no-start
cd 账户空间版
node server.js
```

**Does the Public edition require login?**

No. The Public Drop edition is an anonymous space by design, so do not put sensitive materials in it.
