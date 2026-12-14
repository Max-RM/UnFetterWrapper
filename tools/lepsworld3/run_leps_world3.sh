#!/bin/bash
# Installed on the test phone as /home/MaxRM/WinTest/scripts/leps-world3.sh.
set -eu

mode=software
case "${1:-}" in
    --gpu) mode=gpu; shift ;;
    --software) shift ;;
    -h|--help)
        printf '%s\n' \
            'Usage: leps-world3.sh [--software|--gpu]' \
            '  default: desktop :1, VNC port 5901, software OpenGL' \
            '  --gpu:   desktop :2, VNC port 5902, Mesa KGSL / Adreno 640' \
            'Controls: Left/A, Right/D; Space/Up/W = jump; Ctrl/X = throw; Esc = pause.'
        exit 0 ;;
    '') ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
esac
if [ "$#" -ne 0 ]; then
    printf 'Usage: leps-world3.sh [--software|--gpu]\n' >&2
    exit 2
fi

export XAUTHORITY="$HOME/.Xauthority"
export WINEPREFIX="$HOME/.wine11"
export WINEARCH=win32
export WINEDEBUG=${WINEDEBUG:--all}
export WINEDLLOVERRIDES='mscoree,mshtml=;msvcr110,msvcp110,vccorlib110=n'
export PULSE_SERVER=${PULSE_SERVER:-tcp:127.0.0.1:4713}
export WINE_X11_NO_POINTER_GRAB=1
export PATH="$HOME/opt/wine11/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export TMPDIR=/tmp

unset LIBGL_ALWAYS_SOFTWARE GALLIUM_DRIVER LIBGL_ALWAYS_INDIRECT
if [ "$mode" = gpu ]; then
    use_egl=Y
    export DISPLAY=${LEPS_DISPLAY:-:2}
    mesa="$HOME/opt/mesa-kgsl"
    if [ ! -r "$mesa/lib/libEGL.so.1" ] || [ ! -r "$mesa/lib/dri/kgsl_dri.so" ]; then
        printf 'Mesa KGSL was not found in %s\n' "$mesa" >&2
        exit 1
    fi
    export LD_LIBRARY_PATH="$mesa/lib"
    export LIBGL_DRIVERS_PATH="$mesa/lib/dri"
    export MESA_LOADER_DRIVER_OVERRIDE=kgsl
    export MESA_DRI3_DISABLE_PRESENT_WAIT_FENCE=1
    printf 'Lep\047s World 3: GPU, DISPLAY=%s (normally VNC port 5902).\n' "$DISPLAY"
else
    use_egl=N
    export DISPLAY=${LEPS_DISPLAY:-:1}
    unset LD_LIBRARY_PATH LIBGL_DRIVERS_PATH MESA_DRI3_DISABLE_PRESENT_WAIT_FENCE
    export MESA_LOADER_DRIVER_OVERRIDE=swrast
    printf 'Lep\047s World 3: software OpenGL, DISPLAY=%s (normally VNC port 5901).\n' "$DISPLAY"
fi

game_dir=${LEPS_GAME_DIR:-"$HOME/WinTest/LepsWorld3_1.1.0.0_ARM32_UnFetterWrapper"}
cd "$game_dir"
for file in UnFetterWrapper.LepsWorld3.exe UnFetterWrapper.DLL PhoneAppModelHost.dll LepsWorld3Component.dll msvcr110.dll msvcp110.dll vccorlib110.dll; do
    if [ ! -r "$file" ]; then
        printf '%s was not found in %s\n' "$file" "$game_dir" >&2
        exit 1
    fi
done
if ! timeout -k 1s 3s xdpyinfo >/dev/null 2>&1; then
    printf 'Cannot connect to display %s. Start its desktop/VNC session first.\n' "$DISPLAY" >&2
    exit 1
fi
mkdir -p logs
exec 9>"$WINEPREFIX/.unfetterwrapper-leps.lock"
if ! flock -n 9; then
    printf 'Lep\047s World 3 is already running. Close its window before starting again.\n' >&2
    exit 1
fi
log_file="logs/run-$(date +%Y%m%d-%H%M%S)-$mode-$$.txt"
printf 'Log: %s/%s\n' "$game_dir" "$log_file"
printf '%s\n' 'Controls: Left/A, Right/D; Space/Up/W = jump; Ctrl/X = throw; Esc = pause.'
# Builtin VC110 can leave this game's settings empty. Keep the failed file so
# the native runtime can create defaults, without replacing any nonempty save.
save="$WINEPREFIX/drive_c/users/$USER/AppData/Local/LepsWorld3/UserDefault.xml"
if [ -f "$save" ] && [ ! -s "$save" ]; then
    backup="$save.empty-$(date +%Y%m%d-%H%M%S)-$$"
    mv -- "$save" "$backup"
    printf 'Backed up empty settings: %s\n' "$backup"
fi
# Wine's desktop must use GLX on both displays, including a first GPU launch.
if ! timeout -k 1s 10s wine reg add \
    'HKCU\Software\Wine\AppDefaults\explorer.exe\X11 Driver' \
    /v UseEGL /t REG_SZ /d N /f 9>&- >"$log_file" 2>&1; then
    printf 'Could not configure Wine desktop OpenGL. See %s/%s\n' "$game_dir" "$log_file" >&2
    exit 1
fi
# This Wine build defaults to EGL. Xvfb :1 needs GLX; Xwayland :2 uses EGL.
if ! timeout -k 1s 10s wine reg add \
    'HKCU\Software\Wine\AppDefaults\UnFetterWrapper.LepsWorld3.exe\X11 Driver' \
    /v UseEGL /t REG_SZ /d "$use_egl" /f 9>&- >>"$log_file" 2>&1; then
    printf 'Could not configure Wine OpenGL. See %s/%s\n' "$game_dir" "$log_file" >&2
    exit 1
fi
# Keep the lock in this shell only; Wine starts long-lived desktop/server
# processes which must not inherit it after the game closes.
status=0
wine ./UnFetterWrapper.LepsWorld3.exe 9>&- >>"$log_file" 2>&1 || status=$?
exit "$status"
