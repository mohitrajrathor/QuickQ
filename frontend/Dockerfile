# QuickQ frontend.
#   dev  (default for docker-compose.yml): Vite dev server with HMR on :5173
#   prod: static build served by nginx on :8080 (Vercel is the primary host;
#         this target exists for self-hosting and the CI build check)

FROM node:22-alpine AS base
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# ---------------------------------------------------------------------------
FROM base AS dev
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# ---------------------------------------------------------------------------
FROM base AS build
ARG VITE_API_URL=http://localhost:8000
ARG VITE_DEMO_CHATBOT_ID=
ENV VITE_API_URL=${VITE_API_URL} VITE_DEMO_CHATBOT_ID=${VITE_DEMO_CHATBOT_ID}
COPY . .
RUN npm run build

# ---------------------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:1.27-alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
RUN printf '%s\n' \
  'server {' \
  '  listen 8080;' \
  '  root /usr/share/nginx/html;' \
  '  server_tokens off;' \
  '  add_header X-Content-Type-Options nosniff always;' \
  '  add_header X-Frame-Options SAMEORIGIN always;' \
  '  add_header Referrer-Policy strict-origin-when-cross-origin always;' \
  '  location /assets/ { add_header Cache-Control "public, max-age=31536000, immutable"; try_files $uri =404; }' \
  '  location / { add_header Cache-Control "no-cache"; try_files $uri $uri/ /index.html; }' \
  '}' > /etc/nginx/conf.d/default.conf
EXPOSE 8080
