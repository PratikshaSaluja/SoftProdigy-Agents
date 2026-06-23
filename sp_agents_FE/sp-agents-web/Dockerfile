# syntax=docker/dockerfile:1
# Angular 21 static SPA served by nginx. Requires API_BASE_URL and Keycloak config at build time.
FROM node:24-bookworm-slim AS build
WORKDIR /app

COPY package.json package-lock.json ./
# Avoid ETXTBSY races when multiple packages run esbuild postinstall concurrently.
RUN npm ci --ignore-scripts \
  && find node_modules -path "*/esbuild/install.js" -exec node {} \;

COPY . ./

ARG API_BASE_URL
RUN test -n "${API_BASE_URL}" || (echo "API_BASE_URL build-arg is required" && exit 1)

ARG KEYCLOAK_URL
ARG KEYCLOAK_REALM
ARG KEYCLOAK_CLIENT_ID
RUN test -n "${KEYCLOAK_URL}" || (echo "KEYCLOAK_URL build-arg is required" && exit 1) && \
    test -n "${KEYCLOAK_REALM}" || (echo "KEYCLOAK_REALM build-arg is required" && exit 1) && \
    test -n "${KEYCLOAK_CLIENT_ID}" || (echo "KEYCLOAK_CLIENT_ID build-arg is required" && exit 1)

RUN sed -i \
  -e "s|__API_BASE_URL__|${API_BASE_URL}|g" \
  -e "s|__KEYCLOAK_URL__|${KEYCLOAK_URL}|g" \
  -e "s|__KEYCLOAK_REALM__|${KEYCLOAK_REALM}|g" \
  -e "s|__KEYCLOAK_CLIENT_ID__|${KEYCLOAK_CLIENT_ID}|g" \
  src/environments/environment.production.ts

RUN npm run build

FROM nginx:alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/sp-agents-web/browser /usr/share/nginx/html

EXPOSE 80
