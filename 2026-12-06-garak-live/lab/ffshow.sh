#!/usr/bin/env bash
# Show a local 127.0.0.1 lab page in Firefox (lab helper). Uses a fresh, uniquely named profile each time (never deletes anything).
# usage: ffshow.sh open URL | click X Y | scroll N | goto URL | key K... | close
export DISPLAY=${DISPLAY:-:0} XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
case "$1" in
  open)
    pkill -f firefox; sleep 2
    PROFILE=~/ffprofile-lab-$(date +%s); mkdir -p "$PROFILE"
    [ -f ~/ffprofile/user.js ] && cp ~/ffprofile/user.js "$PROFILE/"
    cat >> "$PROFILE/user.js" <<'U'
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.startup.page", 0);
user_pref("browser.toolbars.bookmarks.visibility", "never");
user_pref("signon.rememberSignons", false);
user_pref("ui.systemUsesDarkTheme", 0);
user_pref("layout.css.prefers-color-scheme.content-override", 1);
U
    (nohup firefox --profile "$PROFILE" --new-window "$2" >/dev/null 2>&1 &)
    W=""; for i in $(seq 1 40); do W=$(xdotool search --onlyvisible --class firefox 2>/dev/null | tail -1); [ -n "$W" ] && break; sleep 1; done
    sleep 6
    P="--session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties"
    gdbus call $P.Get org.gnome.Shell OverviewActive 2>/dev/null | grep -q true && { gdbus call $P.Set org.gnome.Shell OverviewActive "<false>" >/dev/null 2>&1; sleep 1; }
    xdotool windowactivate --sync "$W"; sleep 1; xdotool key super+Up; sleep 2
    GW=$(xdotool getwindowgeometry "$W" | awk '/Geometry/{split($2,a,"x");print a[1]}')
    if [ "${GW:-0}" -lt 1800 ]; then xdotool mousemove 1796 71 click 1; sleep 2; fi
    xdotool mousemove 1900 1060; sleep 1 ;;
  click)
    xdotool mousemove "$2" "$3"; sleep 0.5; xdotool click 1; sleep 1.5; xdotool mousemove 1900 1060 ;;
  scroll)
    xdotool mousemove 960 600; for ((k=0;k<$2;k++)); do xdotool click 5; sleep 0.3; done; xdotool mousemove 1900 1060 ;;
  goto)
    xdotool key ctrl+l; sleep 0.3; xdotool type --delay 40 "$2"; xdotool key Return; sleep 3 ;;
  key)
    shift; for k in "$@"; do xdotool key "$k"; sleep 0.6; done ;;
  close)
    pkill -f firefox; sleep 1 ;;
esac
exit 0
