from pathlib import Path

# 1. Добавляем store_id в RecastRequest.
path = Path("application/dto/purchase_dto.py")
content = path.read_text()

old = "class RecastRequest(BaseModel):\n    items: list[PurchaseRequest]"
new = (
    "class RecastRequest(BaseModel):\n"
    "    store_id: UUID\n"
    "    items: list[PurchaseRequest]"
)

if old not in content:
    raise SystemExit("ОШИБКА: RecastRequest не найден или уже изменён.")

path.write_text(content.replace(old, new, 1))

# 2. Обновляем тест DTO.
path = Path("tests/application/test_purchase_dto.py")
content = path.read_text()

content = content.replace(
    "    client_id = uuid4()",
    "    client_id = uuid4()\n    store_id = uuid4()",
    1,
)

content = content.replace(
    "    request = RecastRequest(\n        items=[",
    "    request = RecastRequest(\n" "        store_id=store_id,\n" "        items=[",
    1,
)

content = content.replace(
    "    assert len(request.items) == 1",
    "    assert request.store_id == store_id\n" "    assert len(request.items) == 1",
    1,
)

path.write_text(content)

# 3. Обновляем API и интеграционные тесты.
for filename in (
    "tests/api/test_api.py",
    "tests/integration/test_recast_flow.py",
):
    path = Path(filename)
    content = path.read_text()

    content = content.replace(
        '"items": [',
        '"store_id": str(uuid4()),\n            "items": [',
    )

    path.write_text(content)

print("Изменения внесены.")
