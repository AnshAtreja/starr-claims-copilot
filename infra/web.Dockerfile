# The built workbench, and the web server (Caddy) that serves it and passes /api on to the API.
# Build from the repo root: docker build --file infra/web.Dockerfile .

FROM node:22.23.5-trixie-slim AS build
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
WORKDIR /web
RUN corepack enable
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web ./
RUN pnpm run build

FROM caddy:2.11.9-alpine
RUN apk upgrade --no-cache # Alpine's fixes since that image was made
COPY infra/Caddyfile /etc/caddy/Caddyfile
RUN caddy validate --config /etc/caddy/Caddyfile
COPY --from=build /web/dist /srv
USER 10001
