# Défauts MavOS, prioritaires sur /etc/xdg mais pas sur ~/.config
XDG_CONFIG_DIRS="/etc/xdg/mavos:${XDG_CONFIG_DIRS:-/etc/xdg}"
# Sans carte graphique utilisable, chaque effet est calculé par le processeur : bureau allégé
! /usr/lib/mavos/software-rendering || XDG_CONFIG_DIRS="/etc/xdg/mavos-light:$XDG_CONFIG_DIRS"
export XDG_CONFIG_DIRS
