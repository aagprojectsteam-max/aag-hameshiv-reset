# "המשיב" (hameshiv.com) counts its 10 free daily questions per client IP, so a
# network that already used them up cannot be reset by touching localStorage.
# Route only hameshiv.com through a SOCKS tunnel to the server; every other host
# (book downloads, updates) stays direct. Set AAG_HAMESHIV_PROXY=0 to disable.
if [[ "${AAG_HAMESHIV_PROXY:-1}" != 0 ]] && [[ -x "$HOME/scripts/hameshiv_proxy.py" ]]; then
    eval "$("$HOME/scripts/hameshiv_proxy.py" ensure 2>/dev/null)" || true
fi
