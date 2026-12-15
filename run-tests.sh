#!/bin/bash

echo "🧪 =========================================="
echo "   Запуск всех тестов Calorie Tracker"
echo "   $(date '+%Y-%m-%d %H:%M:%S')"
echo "=========================================="
echo ""

# 1. Unit-тесты backend
echo "📦 [1/3] Unit-тесты Backend (Maven)..."
cd backend
./mvnw test -q 2>&1 | tail -20
UNIT_EXIT=${PIPESTATUS[0]}
cd ..

if [ $UNIT_EXIT -eq 0 ]; then
    echo "✅ Unit-тесты: PASS"
else
    echo "❌ Unit-тесты: FAIL (exit code: $UNIT_EXIT)"
fi
echo ""

# 2. Интеграционные тесты
echo "🔗 [2/3] Интеграционные тесты..."
cd tests/integration
if [ -f run.sh ]; then
    chmod +x run.sh
    ./run.sh
    INT_EXIT=$?
else
    echo "⚠️  run.sh не найден, пропускаем"
    INT_EXIT=0
fi
cd ../..

if [ $INT_EXIT -eq 0 ]; then
    echo "✅ Интеграционные тесты: PASS"
else
    echo "❌ Интеграционные тесты: FAIL (exit code: $INT_EXIT)"
fi
echo ""

# 3. Нагрузочные тесты
echo "⚡ [3/3] Нагрузочные тесты..."
cd tests/load
if [ -f run.sh ]; then
    chmod +x run.sh
    ./run.sh
    LOAD_EXIT=$?
else
    echo "⚠️  run.sh не найден, пропускаем"
    LOAD_EXIT=0
fi
cd ../..

if [ $LOAD_EXIT -eq 0 ]; then
    echo " Нагрузочные тесты: PASS"
else
    echo " Нагрузочные тесты: FAIL (exit code: $LOAD_EXIT)"
fi
echo ""

# Сводка
echo "=========================================="
echo " СВОДКА РЕЗУЛЬТАТОВ"
echo "=========================================="
echo "  Unit-тесты:           $([ $UNIT_EXIT -eq 0 ] && echo ' PASS' || echo ' FAIL')"
echo "  Интеграционные:       $([ $INT_EXIT -eq 0 ] && echo ' PASS' || echo ' FAIL')"
echo "  Нагрузочные:          $([ $LOAD_EXIT -eq 0 ] && echo ' PASS' || echo ' FAIL')"
echo "=========================================="

TOTAL=$((UNIT_EXIT + INT_EXIT + LOAD_EXIT))
if [ $TOTAL -eq 0 ]; then
    echo " ВСЕ ТЕСТЫ ПРОЙДЕНЫ!"
else
    echo " Есть упавшие тесты. Проверь логи выше."
fi

exit $TOTAL
