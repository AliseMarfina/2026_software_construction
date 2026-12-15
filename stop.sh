#!/bin/bash

echo "Stopping Calorie Tracker MVP..."
docker compose down

echo ""
echo "Containers are stoppedы."
echo "Data is saved in volume."
echo ""
echo "For data-remove: docker compose down -v"
