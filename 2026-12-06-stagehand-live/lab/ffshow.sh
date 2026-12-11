#!/usr/bin/env bash
# Show the synthetic firewall GUI in Firefox (lab helper; drives only the local 127.0.0.1 lab page).
# usage: ffshow.sh open URL | login USER PASS | click X Y | goto URL | close
export DISPLAY=${DISPLAY:-:0} XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
PROFILE=~/ffprofile-lab
case "$1" in
  open)
    pkill -f firefox; sleep 2
    rm -rf "$PROFILE"; mkdir -p "$PROFILE"
    [ -f ~/ffprofile/user.js ] && cp ~/ffprofile/user.js "$PROFILE/"
    cat >> "$PROFILE/user.js" <<'U'
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.startup.page", 0);
user_pref("browser.toolbars.bookmarks.visibility", "never");
user_pref("signon.rememberSignons", false);
user_pref("ui.systemUsesDarkTheme", 0);
U
    (nohup firefox --profile "$PROFILE" --new-window "$2" >/dev/null 2>&1 &)
    W=""; for i in $(seq 1 40); do W=$(xdotool search --onlyvisible --class firefox 2>/dev/null | tail -1); [ -n "$W" ] && break; sleep 1; done
    sleep 6; xdotool windowactivate --sync "$W"; sleep 1; xdotool key super+Up; sleep 2
    GW=$(xdotool getwindowgeometry "$W" | awk '/Geometry/{split($2,a,"x");print a[1]}')
    if [ "${GW:-0}" -lt 1800 ]; then xdotool mousemove 1796 71 click 1; sleep 2; fi
    xdotool mousemove 1900 1060; sleep 1 ;;
  login)
    xdotool mousemove "$4" "$5" click 1; sleep 0.6
    xdotool type --delay 90 "$2"; sleep 0.4; xdotool key Tab; sleep 0.4
    xdotool type --delay 90 "$3"; sleep 0.8; xdotool key Return; sleep 2; xdotool mousemove 1900 1060 ;;
  click)
    xdotool mousemove "$2" "$3"; sleep 0.5; xdotool click 1; sleep 1.5; xdotool mousemove 1900 1060 ;;
  goto)
    xdotool key ctrl+l; sleep 0.3; xdotool type --delay 40 "$2"; xdotool key Return; sleep 2 ;;
  close)
    pkill -f firefox; sleep 1 ;;
esac
exit 0
