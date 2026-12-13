# syntax=docker/dockerfile:1
# Development image: runs the Vite dev server. The public deployment builds static
# assets with `npm run build` and serves `dist/` from Cloudflare Pages (see docs/DEPLOYMENT.md).
FROM node:24-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
