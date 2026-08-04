# Шпаргалка: что делать после каждого обновления проекта

1. Перейти в папку проекта:

cd /storage/emulated/0/project_duble

2. Проверить форматирование кода:

black --check .

Если есть ошибки:

black .

3. Проверить качество кода:

ruff check .

Если есть ошибки:

ruff check . --fix

4. Запустить тесты:

pytest

5. Проверить запуск FastAPI:

uvicorn api.main:app --reload

6. Проверить Swagger:

http://127.0.0.1:8000/docs

7. Проверить API вручную:

curl -X POST "http://127.0.0.1:8000/recast" \
-H "Content-Type: application/json" \
-d '{"main_list":[10,20,30,40]}'

Убедиться, что пришёл ответ:
	
{
    "result": [...]
}


8. Очистить кэш (при необходимости):

bash clean.sh

или:

find . -type d -name "__pycache__" -exec rm -rf {} +
rm -rf .pytest_cache

9. Проверить структуру проекта:

tree

10. Только после этого делать commit:

git status
git add .
git commit -m "Описание изменений"

11. Записываем проект в exampe.py
	a. chmod +x export_project.sh
	b. bash export_project.sh
	
12. Копируем весь проект:
cp -r /storage/emulated/0/project_duble /storage/emulated/0/project	

Если все 11 пунктов прошли успешно, значит обновление проекта можно считать завершённым.

Эту шпаргалку можно сохранить в файл "CHECKLIST.md" в корне каждого проекта и выполнять её после любого изменения кода.
