# LAN Clip

Mini-serveur web sans dépendances externes pour partager le presse-papiers entre votre téléphone (Android / iPhone) et votre PC Linux sur le même réseau local.

## Prérequis

- Python 3.10+
- `wl-clipboard` (Wayland) ou `xclip` / `xsel` (X11)
- `qrencode` (optionnel, pour afficher un QR code dans le terminal)

## Lancement

```bash
python3 server.py
```

Par défaut, le serveur écoute sur le port `8765` (`--port 9000` pour changer).
Scannez le QR code affiché ou ouvrez `http://<IP-du-PC>:8765` dans le navigateur de votre téléphone.
