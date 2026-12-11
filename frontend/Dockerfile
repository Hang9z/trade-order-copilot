# Multi-stage Dockerfile for Smart Trade Order Assistant Frontend
FROM node:20-alpine AS builder

ARG NPM_REGISTRY=https://registry.npmjs.org
WORKDIR /build

COPY package*.json ./
RUN npm config set registry "${NPM_REGISTRY}" && npm ci

COPY . .
RUN npm run build


FROM nginx:1.27-alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /build/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
