#!/bin/bash

echo "Starting Calorie Tracker"

if ! docker info > /dev/null 2>&1; then
    echo "Docker didn't start. Try again."
    exit 1
fi

if [ ! -f .env ]; then
    echo "Didn't find .env file. Creating from .env.example..."
    cp .env.example .env
fi

# Starting
echo "Starting containers...."
docker compose up -d --build


echo "Waiting for DB initialisation..."
sleep 10

# Status
echo ""
echo "Status of containers:"
docker compose ps

echo ""
echo "App is started!"
echo "   Frontend: http://localhost:${FRONTEND_PORT:-5173}"
echo "   Backend:  http://localhost:${BACKEND_PORT:-8081}"
echo "   Database: localhost:${DB_PORT:-5434}"
echo ""
echo "For stop: docker compose down"
echo "For log checking: docker compose logs -f"
