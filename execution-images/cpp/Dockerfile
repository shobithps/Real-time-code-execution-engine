FROM alpine:3.19

RUN apk add --no-cache g++ libstdc++ && \
    adduser -D -u 1000 runner

WORKDIR /sandbox
USER runner
