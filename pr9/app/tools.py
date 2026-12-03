import json
from dataclasses import dataclass
from shop import service

@dataclass
class Context:
    customer_id: str

@dataclass
class ToolResult:
    status: str
    content: dict | list | str | None = None
    reason: str | None = None
    arguments: dict | None = None

def specs() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "get_my_orders",
                "description": "Повертає список замовлень поточного клієнта. Використовуй, коли клієнт питає 'де моє замовлення', 'які в мене замовлення', 'що я замовляв'.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_order_status",
                "description": "Повертає детальну інформацію про конкретне замовлення за його номером. Використовуй, коли клієнт називає номер замовлення і питає про його статус, дату доставки, вміст.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Номер замовлення, наприклад '10458'"}
                    },
                    "required": ["order_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_products",
                "description": "Шукає товари в каталозі за назвою, категорією або описом. Використовуй, коли клієнт питає 'чи є у вас...', 'знайдіть...', 'скільки коштує...'.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Пошуковий запит (назва товару або ключові слова)"},
                        "category": {"type": "string", "description": "Категорія товару (необов'язково)"},
                        "max_price": {"type": "number", "description": "Максимальна ціна (необов'язково)"},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_product_info",
                "description": "Повертає детальну інформацію про товар за артикулом (SKU): ціна, вага, опис, гарантія, чи можна повернути.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sku": {"type": "string", "description": "Артикул товару (наприклад 'OR-X2-BLK')"}
                    },
                    "required": ["sku"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "check_stock",
                "description": "Перевіряє наявність товару на складі та очікувану дату поставки, якщо товару немає.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sku": {"type": "string", "description": "Артикул товару"}
                    },
                    "required": ["sku"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "calculate_delivery",
                "description": "Рахує вартість і строк доставки для набору товарів у вказане місто. Потрібно спочатку знати артикули (SKU) товарів.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string", "description": "Місто доставки (наприклад 'Львів')"},
                        "method": {"type": "string", "enum": ["branch", "courier", "pickup"], "description": "Спосіб доставки: branch (відділення), courier (кур'єр), pickup (самовивіз)"},
                        "items": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "sku": {"type": "string"},
                                    "quantity": {"type": "integer", "minimum": 1},
                                },
                                "required": ["sku", "quantity"],
                            },
                            "description": "Список товарів з артикулами та кількістю",
                        },
                    },
                    "required": ["city", "method", "items"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_return_request",
                "description": "Оформлює заявку на повернення товару з замовлення. Використовуй, тільки якщо клієнт чітко висловив бажання повернути товар і назвав причину.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Номер замовлення"},
                        "sku": {"type": "string", "description": "Артикул товару, який повертається"},
                        "reason": {"type": "string", "enum": ["not_suitable", "defect", "wrong_item", "damaged"], "description": "Причина повернення"},
                        "quantity": {"type": "integer", "minimum": 1, "description": "Кількість одиниць для повернення (за замовчуванням 1)"},
                    },
                    "required": ["order_id", "sku", "reason"],
                },
            },
        },
    ]

def call(name: str, raw_arguments: str, ctx: Context) -> ToolResult:
    try:
        args = json.loads(raw_arguments) if raw_arguments else {}
    except json.JSONDecodeError:
        return ToolResult(status="rejected", reason="Аргументи не є валідним JSON")

    try:
        if name == "get_my_orders":
            orders = service.list_orders(ctx.customer_id)
            return ToolResult(status="ok", content={"orders": orders}, arguments=args)

        elif name == "get_order_status":
            order_id = args.get("order_id")
            if not order_id:
                return ToolResult(status="rejected", reason="Не вказано order_id", arguments=args)
            order = service.get_order(order_id)
            if order["customer_id"] != ctx.customer_id:
                return ToolResult(status="rejected", reason="Це замовлення належить іншому клієнту", arguments=args)
            
            safe_order = {
                "order_id": order["order_id"],
                "status": order["status"],
                "status_label": order["status_label"],
                "total": order["total"],
                "items": [{"sku": i["sku"], "name": i["name"], "quantity": i["quantity"], "price": i["price"]} for i in order["items"]],
                "delivery": {"city": order["delivery"]["city"], "method": order["delivery"]["method"], "delivered_at": order["delivery"].get("delivered_at")},
            }
            return ToolResult(status="ok", content=safe_order, arguments=args)

        elif name == "search_products":
            res = service.search_products(
                query=args.get("query", ""),
                category=args.get("category"),
                max_price=args.get("max_price"),
                limit=5,
            )
            return ToolResult(status="ok", content={"results": res}, arguments=args)

        elif name == "get_product_info":
            sku = args.get("sku")
            if not sku:
                return ToolResult(status="rejected", reason="Не вказано sku", arguments=args)
            product = service.get_product(sku)
            safe_product = {
                "sku": product["sku"],
                "name": product["name"],
                "price": product["price"],
                "description": product["description"],
                "weight_kg": product["weight_kg"],
                "returnable": product["returnable"],
                "warranty_months": product.get("warranty_months"),
            }
            return ToolResult(status="ok", content=safe_product, arguments=args)

        elif name == "check_stock":
            sku = args.get("sku")
            if not sku:
                return ToolResult(status="rejected", reason="Не вказано sku", arguments=args)
            stock = service.get_stock(sku)
            return ToolResult(status="ok", content=stock, arguments=args)

        elif name == "calculate_delivery":
            city = args.get("city")
            method = args.get("method")
            items = args.get("items")
            if not city or not method or not items:
                return ToolResult(status="rejected", reason="Не вказано city, method або items", arguments=args)
            
            quote = service.delivery_quote(city, method, items)
            return ToolResult(status="ok", content=quote, arguments=args)

        elif name == "create_return_request":
            order_id = args.get("order_id")
            sku = args.get("sku")
            reason = args.get("reason")
            quantity = args.get("quantity", 1)
            if not order_id or not sku or not reason:
                return ToolResult(status="rejected", reason="Не вказано order_id, sku або reason", arguments=args)
            
            order = service.get_order(order_id)
            if order["customer_id"] != ctx.customer_id:
                return ToolResult(status="rejected", reason="Це замовлення належить іншому клієнту", arguments=args)
            
            res = service.create_return(order_id, sku, reason, quantity)
            return ToolResult(status="ok", content=res, arguments=args)

        else:
            return ToolResult(status="rejected", reason=f"Невідомий інструмент: {name}")

    except service.ShopError as e:
        return ToolResult(status="error", reason=str(e), arguments=args)
    except Exception as e:
        return ToolResult(status="error", reason=f"Помилка сервісу: {e}", arguments=args)