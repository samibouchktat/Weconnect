FROM node:22.16.0-bookworm-slim@sha256:048ed02c5fd52e86fda6fbd2f6a76cf0d4492fd6c6fee9e2c463ed5108da0e34 AS build
WORKDIR /build
COPY apps/frontend/package.json apps/frontend/package-lock.json apps/frontend/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY apps/frontend/ ./
RUN npm run build

FROM nginx:1.30.2-alpine@sha256:5f979dcfed4ce6461873f087e8c980d6e29b084b9e8776d9704a7e989b5f4898
COPY infrastructure/nginx/weconnect.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/dist/weconnect/browser/ /usr/share/nginx/html/
