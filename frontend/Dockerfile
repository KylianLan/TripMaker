FROM node:22-alpine AS build

WORKDIR /app

ARG VITE_API_URLS=""
ENV VITE_API_URLS=${VITE_API_URLS}

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM nginx:alpine AS runtime

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
