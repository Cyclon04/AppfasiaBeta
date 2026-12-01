# Multi-stage Dockerfile for Afasia Frontend (pulse-client Expo Web)
FROM node:20-slim AS builder

WORKDIR /app

ENV NODE_ENV=production \
    NODE_OPTIONS="--max-old-space-size=4096"

# Install dependencies
COPY package*.json ./
RUN npm ci --legacy-peer-deps

# Copy app code
COPY . .

# Expo public environment variables baked at static export time
ARG EXPO_PUBLIC_API_URL=http://localhost:8000
ARG EXPO_PUBLIC_ASR_MODE=HYBRID_BACKEND_ASR
ENV EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL \
    EXPO_PUBLIC_ASR_MODE=$EXPO_PUBLIC_ASR_MODE

# Build static web bundle with single worker to prevent v8 multi-thread segfault
RUN npx expo export --platform web --output-dir dist --max-workers 1

# Production runner with Nginx
FROM nginx:alpine AS runner

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 8081

CMD ["nginx", "-g", "daemon off;"]
