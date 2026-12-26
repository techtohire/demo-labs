set -eu
url=https://saas-app/api
request() {
  curl -sS --max-time 8 -w '\nHTTP %{response_code}\n' "$@"
}
case "$1" in
  ca) echo "$HTTPS_PROXY"; openssl x509 -in /usr/local/share/ca-certificates/gateway.crt -noout -subject -dates ;;
  direct|read|spoof)
    case "$1" in
      direct) set -- --noproxy '*' ;;
      spoof) set -- -H 'Restrict-Access-To-Tenants: other.example' ;;
      read) set -- ;;
    esac
    curl -fsS "$@" "$url/files" -w '\n{"status":%{response_code}}\n' | jq . ;;
  tls|origin|leaf)
    case "$1" in origin) set -- --noproxy '*' ;; *) set -- ;; esac
    curl -sv "$@" "$url/files" 2>&1 | grep -Ei 'CONNECT saas-app|SSL connection|subject:|issuer:|verify ok|< HTTP' ;;
  upload|replace)
    mode=$1; shift
    if [ "$#" -gt 0 ]; then set -- --noproxy '*'; fi
    if [ "$mode" = upload ]; then request "$@" -d sample "$url/upload"
    else request "$@" -X PUT -d sample "$url/files/notes"; fi ;;
  post) request --json "$(jq -nc --arg text "$2" '{text:$text}')" "$url/messages" ;;
  pin|reject)
    target=https://pinned-app/api/files
    pin=$(openssl x509 -in /public/pinned-app.crt -pubkey -noout | openssl pkey -pubin -outform der | openssl dgst -sha256 -binary | openssl base64)
    if [ "$1" = reject ]; then
      request --capath /public --cacert /public/pinned-app.crt "$target"
    else
      request --pinnedpubkey "sha256//$pin" "$target"
    fi ;;
  offline) HTTPS_PROXY=http://localhost:1 request "$url/files" ;;
  *) exit 2 ;;
esac
