# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS dependencies
WORKDIR /app
COPY package.json package-lock.json* ./
RUN --mount=type=cache,target=/root/.npm npm install

FROM dependencies AS development
COPY . .
EXPOSE 3000
CMD ["npm", "run", "dev"]

FROM dependencies AS builder
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
ARG NEXT_PUBLIC_APP_ENV=development
ARG NEXT_PUBLIC_SHOW_DEMO_EMAIL=false
ARG NEXT_PUBLIC_SHOW_DEMO_NOTICE=true
ARG NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION=false
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL \
    NEXT_PUBLIC_APP_ENV=$NEXT_PUBLIC_APP_ENV \
    NEXT_PUBLIC_SHOW_DEMO_EMAIL=$NEXT_PUBLIC_SHOW_DEMO_EMAIL \
    NEXT_PUBLIC_SHOW_DEMO_NOTICE=$NEXT_PUBLIC_SHOW_DEMO_NOTICE \
    NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION=$NEXT_PUBLIC_DEMO_ALLOW_AI_GENERATION
COPY . .
RUN npm run build

FROM node:22-alpine AS production
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
WORKDIR /app
RUN addgroup -S app -g 10001 && adduser -S app -u 10001 -G app
COPY --from=builder --chown=app:app /app/.next/standalone ./
COPY --from=builder --chown=app:app /app/.next/static ./.next/static
COPY --from=builder --chown=app:app /app/public ./public
USER app
EXPOSE 3000
CMD ["node", "server.js"]
