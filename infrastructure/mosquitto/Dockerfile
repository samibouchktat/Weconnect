ARG MOSQUITTO_IMAGE=eclipse-mosquitto:2.0.22@sha256:81a6193ae693942a3231cd3ac52875b02b7e3a19da671b2fb4b55cc874c5b279
FROM ${MOSQUITTO_IMAGE} AS build
USER root
RUN apk add --no-cache build-base curl-dev openssl-dev mosquitto-dev
COPY infrastructure/mosquitto/device_auth.c /src/device_auth.c
RUN cc -O2 -fPIC -shared -Wall -Wextra -Werror -o /device_auth.so /src/device_auth.c -lcurl -lcrypto

FROM ${MOSQUITTO_IMAGE}
USER root
RUN apk add --no-cache libcurl
COPY --from=build /device_auth.so /usr/lib/weconnect/device_auth.so
