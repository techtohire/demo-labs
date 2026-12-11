FROM alpine:3.21

RUN apk add --no-cache git git-daemon fcgiwrap nginx spawn-fcgi bash \
    && mkdir -p /srv/git /run/nginx

COPY nginx.conf /etc/nginx/http.d/default.conf
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 80
ENTRYPOINT ["/entrypoint.sh"]
