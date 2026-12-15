FROM node:20-alpine
WORKDIR /app

# Copy dependencies
COPY package*.json ./
RUN npm install

# Copy source files
COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
