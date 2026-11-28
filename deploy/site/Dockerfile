# Segunda hospedagem do site no Railway (o Vercel continua valendo).
# Contexto de build: a raiz do repositório. No serviço "site" do Railway:
#   RAILWAY_DOCKERFILE_PATH=deploy/site/Dockerfile
FROM node:22-slim
WORKDIR /app
COPY V1_Site/site ./site
COPY deploy/site/servidor.mjs ./servidor.mjs
ENV SITE_DIR=/app/site PORT=8080
USER node
EXPOSE 8080
CMD ["node", "servidor.mjs"]
