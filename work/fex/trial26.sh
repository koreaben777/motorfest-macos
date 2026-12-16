#!/bin/bash
# Only in a fresh t26 SteamOS disk clone. Keep the stock file for verified exchange.
set -euo pipefail
umask 077
home=$HOME/mf26
fex=$HOME/.local/share/Steam/steamapps/common/FEX-Emu/usr/bin/FEX
[[ $HOME == /home/steamos && -O $fex && ! -L $fex && -f $fex ]]
case "$1" in
  prepare)
    cd "$(dirname "$0")"
    sha256sum -c hashes >/dev/null
    [[ $(sha256sum "$fex" |cut -c1-12) == ee5822ea796f ]]
    mkdir -m700 "$home" "$home/out" "$home/cache"
    install -m600 loading.py stage.py trial26.sh "$home/"
    install -m700 freq profile "$home/"
    cd "$home"
    sha256sum "$fex" > stock
    sha256sum profile > built
    cp -p profile alternate
    python3 -IB loading.py check
    python3 -IB stage.py check
    echo "CLOCK $(./freq)"
    if ldd profile |grep -q 'not found'; then exit 1; fi
    echo READY;;
  enable|restore)
    cd "$home"
    for p in /proc/[0-9]*/exe; do [[ ! $p -ef $fex ]] || { echo BUSY; exit 1; }; done
    [[ -O alternate && ! -L alternate && -f alternate ]]
    sha256sum -c built >/dev/null
    stock=$(cut -d' ' -f1 stock)
    check() { [[ $(sha256sum "$1"|cut -d' ' -f1) == "$stock" ]] && cmp -s "$2" profile; }
    a=$fex b=alternate
    if [[ $1 == restore ]]; then a=alternate b=$fex; fi
    check "$a" "$b" || exit 1
    mv -T --exchange --no-copy "$fex" alternate
    check "$b" "$a" || exit 1
    echo "VERIFIED $1";;
  run)
    shift
    cmp -s "$fex" "$home/profile"
    if [[ ${1:-} == a || ${1:-} == b ]]; then
      mkdir "$home/$1"
      cp "$home/"{stage.py,loading.py,freq} "$home/$1/"
      ln -s ../out "$home/$1/out"
      home=$home/$1
      shift
    fi
    [[ $# -gt 0 && ! -e $home/samples && ! -e $home/status ]]
    (exec python3 -IB "$home/stage.py" watch) </dev/null >"$home/status" 2>&1 &
    exec "$@";;
  *) exit 2;;
esac
