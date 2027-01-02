FROM node:22-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .
ARG MODE=production
RUN npm run build -- --mode "$MODE"

FROM nginx:stable-alpine
RUN addgroup -g 10001 artifacts && addgroup nginx artifacts
COPY --from=build /web/dist /usr/share/nginx/html
