FROM node:24.24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.30.6-alpine
# 127.0.0.11 is Docker's own DNS server.
ENV API_URL=http://api:8000 DNS_RESOLVER=127.0.0.11 MAX_UPLOAD_SIZE=26m
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
