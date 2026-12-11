# Шпаргалка: что делать после каждого обновления проекта

1. Перейти в папку проекта:

cd /storage/emulated/0/project

2. Проверить форматирование кода:

black --check .

Если есть ошибки:

black .

3. Проверить синтаксис всех Python-файлов:

python -m compileall .

4. Проверить качество кода:

ruff check .

Если есть ошибки:

ruff check . --fix

5. Проверяет правильность использования типов.

pyright . 

6. Проверяет весь Python-проект на наличие потенциальных уязвимостей

bandit -r . -x ./tests/

7. Проверяет типы Python-кода во всём текущем проекте

mypy .

8. Неиспользуемые функции, классы,
переменные

vulture . vulture_whitelist.py

9. Запустить тесты:

pytest

10. Проверить запуск FastAPI:

uvicorn api.main:app --reload

11.  Проверить Swagger:

http://127.0.0.1:8000/docs

Пример:
	
{
  "store_id": "99999999-9999-4999-8999-999999999999",
  "items": [
    {
      "id": "11111111-1111-4111-8111-111111111111",
      "client_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      "value": "100.00"
    },
    {
      "id": "22222222-2222-4222-8222-222222222222",
      "client_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      "value": "200.00"
    },
    {
      "id": "33333333-3333-4333-8333-333333333333",
      "client_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      "value": "150.00"
    },
    {
      "id": "44444444-4444-4444-8444-444444444444",
      "client_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      "value": "300.00"
    },
    {
      "id": "55555555-5555-4555-8555-555555555555",
      "client_id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      "value": "250.00"
    }
  ]
}

10. Проверить API вручную:

curl -X POST "http://127.0.0.1:8000/recast" \
-H "Content-Type: application/json" \
-d '{"main_list":[10,20,30,40]}'

Убедиться, что пришёл ответ:
	
{
    "result": [...]
}


11. Очистить кэш (при необходимости):

bash clean.sh

или:

find . -type d -name "__pycache__" -exec rm -rf {} +
rm -rf .pytest_cache

12. Проверить структуру проекта:

tree

13. Только после этого делать commit:

git status

14. Положить документы в папку для отправки.
git add CHECKLIST.md infrastructure/numpy_dask_distribution.py

15. Зафиксировать подготовленные документы в истории проекта.
git commit -m "Описание изменений"

16. Чтобы посмотреть коммиты, выполни команду:

git log --oneline

17. Посмотр конкретного log

git --no-pager show 9ea7688

18. Записываем проект в exampe.py
	a. chmod +x export_project.sh
	b. bash export_project.sh
	
19. Создать новую точку сохранения после успешных тестов:
	Пример: git tag v0.2-id

Если все пункты прошли успешно, значит обновление проекта можно считать завершённым.

Эту шпаргалку можно сохранить в файл "CHECKLIST.md" в корне каждого проекта и выполнять её после любого изменения кода.

radon - Сложность кода
radon mi . -s Поддерживаемости кода
lint-imports - Направление зависимостей
pydeps - Структура зависимостей
hypothesis - Автоматически генерирует данные для тестов
mutmut - Надёжность тестов
pytest-benchmark - производительность
locust - нагрузочная проверка
coverage report -m - Покрытие тестами



Команда E2E тестирования.

E2E_DATABASE_PATH="/storage/emulated/0/project/test_e2e.db" \
E2E_PURCHASE_VALUES="125,340,215,480" \
pytest -v -s tests/api/test_api.py::test_store_full_lifecycle_e2e