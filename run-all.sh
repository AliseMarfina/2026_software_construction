
#!/bin/bash

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Запуск Calorie Tracker в отдельных окнах..."

# Окно 1: Приложение
gnome-terminal --title=" Приложение" -- bash -c "
    cd '$PROJECT_DIR'
    echo '=== Запуск приложения ==='
    ./start.sh
    echo ''
    echo 'Нажми Enter для выхода...'
    read
"

# Ждём БД
sleep 15

# Окно 2: Тесты
gnome-terminal --title=" Тесты" -- bash -c "
    cd '$PROJECT_DIR'
    echo '=== Запуск тестов ==='
    ./run-tests.sh
    echo ''
    echo 'Нажми Enter для выхода...'
    read
"

# Окно 3: Логи (опционально)
gnome-terminal --title=" Логи" -- bash -c "
    cd '$PROJECT_DIR'
    docker compose logs -f
"

echo ""
echo " Открыто 3 окна:"
echo "    Приложение — docker compose"
echo "    Тесты       — unit + integration + load"
echo "    Логи        — live-вывод всех сервисов"
echo ""
echo "Закрой главное окно терминала — дочерние продолжат работать."
