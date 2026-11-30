FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
WORKDIR /opt/agents
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund && node_modules/.bin/codex --version && node_modules/.bin/claude --version
COPY worker.mjs ./
ENV HOME=/tmp/participant
USER node
WORKDIR /tmp
ENTRYPOINT ["node","/opt/agents/worker.mjs"]
