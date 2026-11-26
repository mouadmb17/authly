FROM node:20-slim
WORKDIR /engine
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
COPY server.js .
EXPOSE 8181
CMD ["node", "server.js"]
