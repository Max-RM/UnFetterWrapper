#!/system/bin/sh
# Run on Android as root, before entering Debian. Uses the installed Termux PulseAudio.
set -eu

prefix=/data/data/com.termux/files/usr
termux_home=/data/data/com.termux/files/home
if [ "$(id -u)" != 0 ]; then
    printf '%s\n' 'Run with: su -c "sh /data/local/tmp/start-unfetterwrapper-audio.sh"' >&2
    exit 1
fi
if [ ! -x "$prefix/bin/pulseaudio" ] || [ ! -x "$prefix/bin/pactl" ]; then
    printf '%s\n' 'Install pulseaudio in Termux first: pkg install pulseaudio' >&2
    exit 1
fi
termux_uid=$(stat -c %u "$termux_home")
termux_env="HOME=$termux_home TMPDIR=$prefix/tmp PATH=$prefix/bin:/system/bin LD_LIBRARY_PATH=$prefix/lib PULSE_SERVER=tcp:127.0.0.1:4713"
if su "$termux_uid" -c "env $termux_env $prefix/bin/pactl info" >/dev/null 2>&1; then
    printf '%s\n' 'Android audio is already available on 127.0.0.1:4713.'
    exit 0
fi
if su "$termux_uid" -c "env $termux_env $prefix/bin/pulseaudio --check" >/dev/null 2>&1; then
    # Keep a user's existing server and add only the localhost transport.
    su "$termux_uid" -c "env $termux_env PULSE_SERVER= $prefix/bin/pactl load-module module-native-protocol-tcp listen=127.0.0.1 auth-ip-acl=127.0.0.1 auth-anonymous=1"
else
    su "$termux_uid" -c "env $termux_env $prefix/bin/pulseaudio --daemonize=yes --exit-idle-time=-1 --log-target=file:$prefix/tmp/unfetterwrapper-pulse.log -n -L module-aaudio-sink -L 'module-native-protocol-tcp listen=127.0.0.1 auth-ip-acl=127.0.0.1 auth-anonymous=1'"
fi
su "$termux_uid" -c "env $termux_env $prefix/bin/pactl list short sinks"
printf '%s\n' 'Wine: PULSE_SERVER=tcp:127.0.0.1:4713. Android media volume controls the speaker.'
