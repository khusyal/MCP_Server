from typing import Literal

from fastmcp import FastMCP
from fastmcp.server.middleware import Middleware, MiddlewareContext
from pydantic import BaseModel

from database import (
    delete_all_orders_from_db,
    delete_order_from_db,
    get_all_orders,
    init_db,
    save_order,
    update_order_status_in_db,
)


class RemoveUnsupportedSchemaKeysMiddleware(Middleware):
    @staticmethod
    def remove_additional_properties(schema: object) -> object:
        if isinstance(schema, dict):
            schema.pop("additionalProperties", None)
            for value in schema.values():
                RemoveUnsupportedSchemaKeysMiddleware.remove_additional_properties(value)
        elif isinstance(schema, list):
            for value in schema:
                RemoveUnsupportedSchemaKeysMiddleware.remove_additional_properties(value)
        return schema

    async def on_list_tools(self, context: MiddlewareContext, call_next):
        tools = await call_next(context)
        for tool in tools:
            tool.parameters = self.remove_additional_properties(tool.parameters)
            if tool.output_schema is not None:
                tool.output_schema = self.remove_additional_properties(tool.output_schema)
        return tools


mcp = FastMCP(
    "MCP Order Handler",
    middleware=[RemoveUnsupportedSchemaKeysMiddleware()],
)
init_db()


class Order(BaseModel):
    id: int
    order_number: str
    customer_name: str
    product_name: str
    quantity: int
    total_amount: float
    status: str
    created_at: str


class OperationError(BaseModel):
    error: str


class OperationMessage(BaseModel):
    message: str


@mcp.tool(name="create_order", description="Create a new order")
def create_order(
    order_number: str,
    customer_name: str,
    product_name: str,
    quantity: int = 1,
    total_amount: float = 0.0,
) -> Order | OperationError:
    if quantity < 1:
        return OperationError(error="quantity must be at least 1")
    if total_amount < 0:
        return OperationError(error="total_amount must not be negative")

    order = {
        "order_number": order_number,
        "customer_name": customer_name,
        "product_name": product_name,
        "quantity": quantity,
        "total_amount": total_amount,
        "status": "pending",
    }
    result = save_order(order)
    if "error" in result:
        return OperationError.model_validate(result)
    return Order.model_validate(result)


@mcp.tool(name="list_orders", description="List all orders")
def list_orders() -> list[Order]:
    return [Order.model_validate(order) for order in get_all_orders()]


@mcp.tool(
    name="update_order_status",
    description="Update the status of an order by its numeric ID",
)
def update_order_status(
    order_id: int,
    status: Literal[
        "pending",
        "processing",
        "shipped",
        "delivered",
        "cancelled",
    ],
) -> Order | OperationError:
    result = update_order_status_in_db(order_id, status)
    if "error" in result:
        return OperationError.model_validate(result)
    return Order.model_validate(result)


@mcp.tool(name="delete_order", description="Delete an order by its numeric ID")
def delete_order(order_id: int) -> OperationMessage | OperationError:
    result = delete_order_from_db(order_id)
    if "error" in result:
        return OperationError.model_validate(result)
    return OperationMessage.model_validate(result)


@mcp.tool(name="delete_all_orders", description="Delete all orders")
def delete_all_orders() -> OperationMessage:
    return OperationMessage.model_validate(delete_all_orders_from_db())


def main() -> None:
    mcp.run(transport="http", port=8000)


if __name__ == "__main__":
    main()
