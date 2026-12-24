# Recuperer tout MavOS sur ton MacBook (macOS)

## 1. Le code source (GitHub)
```bash
git clone https://github.com/mike-mav/mavos.git ~/mavos
cd ~/mavos
```
Verification : `ls` doit montrer README.md, build/, configs/, applications/, documentation/, testing/, tools/

## 2. Les 3 ISO (Minimal 1,2 Go / Server 1,3 Go / Desktop 3,7 Go)
Sur GitHub les ISO ne peuvent pas etre dans le depot (limite 100 Mo/fichier).
Le script telecharge automatiquement les 70 volumes de 90 Mio, les reassemble
et verifie les SHA-256 (reprise possible si interruption) :

```bash
cd ~/mavos
./tools/download-mavos-mac.sh
# Dossier de destination par defaut : ~/MavOS-20261222
# Autre dossier : ./tools/download-mavos-mac.sh ~/MavOS-ISO
```

Volume attendu : Desktop = 42 volumes (le plus long). Laissez le terminal ouvert.

## 3. Verifier (optionnel, le script le fait deja)
```bash
shasum -a 256 ~/MavOS-20261222/minimal/mavos-minimal-20261222.iso
# attendu : 9ed26c159fde1a8d3c74834fa11c44adeb2a36dee6f3a99ed2bd15b58dadac45
shasum -a 256 ~/MavOS-20261222/server/mavos-server-20261222.iso
# attendu : c8d2c0d5ade436bc76ace9b199b69b907fd063dba89283cdf68784d503e3e1d4
shasum -a 256 ~/MavOS-20261222/desktop/mavos-desktop-20261222.iso
# attendu : fe58577d44de882590f7fb83068f2e931422025ca4162e9a45cd0b3567d53934
```

## 4. Cle USB bootable avec l'ISO (macOS)
```bash
diskutil list          # reperer la cle (ex. /dev/disk4)
diskutil unmountDisk /dev/disk4
sudo dd if=~/MavOS-20261222/minimal/mavos-minimal-20261222.iso of=/dev/rdisk4 bs=4m status=progress
diskutil eject /dev/disk4
```
Attention : `dd` efface la cle. Verifie bien le numero de disque.

## Limites connues
- Les volumes tmpfiles.org sont temporaires : telecharge des que possible.
- Pour un depot GitHub Release permanent : voir LIENS-GITHUB-RELEASE.md (script tools/upload-release/).
