# Accueil MavOS : une fois par connexion interactive
case $- in *i*) ;; *) return 0 2>/dev/null || exit 0 ;; esac
if [ -z "${MAVOS_GREETED:-}" ] && [ -t 1 ]; then
    export MAVOS_GREETED=1
    printf '\033[1;36mMavOS\033[0m %s — %s\n' "$(cat /etc/mavos/edition 2>/dev/null)" "$(uname -r)"
    printf 'Commande principale : \033[1mmavos\033[0m   (ex. sudo mavos security audit)\n'
fi
