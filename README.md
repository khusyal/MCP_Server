# MCP Order Handler

MCP Order Handler is a local order-management application built with the **Model Context Protocol (MCP)**. It demonstrates how an AI-enabled MCP client can discover typed tools, ask an MCP server to execute order operations, and persist the results in SQLite.

**Author:** Khusyal Singh

## Overview

The project has four main layers:

1. **MCP host or client**: VS Code or the LangChain application initiates MCP operations.
2. **MCP server**: FastMCP exposes order operations as tools over HTTP.
3. **Database layer**: Python SQLite functions execute SQL against `data/orders.db`.
4. **LLM layer**: Google Gemini receives natural-language prompts and decides when to use the MCP tools.

The server currently listens at:

```text
http://127.0.0.1:8000/mcp
```

`127.0.0.1` is a local loopback address. It is not exposed to other machines.

## Complete Architecture

```mermaid
flowchart TD
    User["User<br/>Natural-language request"]

    subgraph HostLayer["MCP Host Layer"]
        VSCode["VS Code MCP Host<br/>Reads .mcp.json"]
        LangChain["LangChain MCP Client<br/>src/langchain_client.py"]
    end

    subgraph LLM["LLM Layer"]
        Gemini["Google Gemini 3.5 Flash Lite<br/>Generates responses and tool decisions"]
    end

    subgraph Transport["MCP Transport"]
        HTTP["Streamable HTTP<br/>127.0.0.1:8000/mcp"]
    end

    subgraph Server["MCP Server Layer"]
        FastMCP["FastMCP 4<br/>MCP Order Handler"]
        Discovery["Tool Discovery<br/>tools/list"]
        Call["Tool Invocation<br/>tools/call"]
        Models["Pydantic Models<br/>Order / OperationError / OperationMessage"]
        Middleware["Schema Middleware<br/>Removes unsupported schema keys"]

        subgraph Tools["Exposed MCP Tools"]
            Create["create_order"]
            List["list_orders"]
            Update["update_order_status"]
            Delete["delete_order"]
            DeleteAll["delete_all_orders"]
        end
    end

    subgraph Business["Database Access Layer"]
        Database["src/database.py<br/>SQLite connection functions"]
    end

    subgraph Persistence["Persistence Layer"]
        SQLite[("SQLite Database<br/>data/orders.db")]
        OrdersTable["orders table<br/>id, order_number, customer_name,<br/>product_name, quantity,<br/>total_amount, status, created_at"]
    end

    User -->|"Create, list, update, or delete an order"| VSCode
    User -->|"Ask in terminal"| LangChain

    VSCode -->|"MCP JSON-RPC 2.0"| HTTP
    LangChain -->|"MCPAdapter discovery and calls"| HTTP
    LangChain -->|"Prompt and tool definitions"| Gemini
    Gemini -->|"Tool-selection decision"| LangChain

    HTTP --> FastMCP
    FastMCP --> Discovery
    FastMCP --> Call
    FastMCP --> Middleware
    Middleware --> Models
    Discovery --> Tools
    Call --> Tools

    Create --> Database
    List --> Database
    Update --> Database
    Delete --> Database
    DeleteAll --> Database

    Database -->|"SQL INSERT / SELECT / UPDATE / DELETE"| SQLite
    SQLite --> OrdersTable

    Database -->|"Structured result or error"| Tools
    Tools --> HTTP
    HTTP -->|"MCP response"| VSCode
    HTTP -->|"MCP response"| LangChain
    LangChain -->|"Final natural-language answer"| User
```

## Component Responsibilities

### MCP Host

An MCP host manages the connection between the user and MCP servers. In this project, VS Code can act as the host by reading [.mcp.json](.mcp.json).

The host:

- Starts or connects to the MCP server using the configured HTTP URL.
- Discovers available tools.
- Presents tool names and schemas to the user or AI.
- Sends approved tool calls to the server.
- Displays structured tool results or errors.

### MCP Client

[langchain_client.py](src/langchain_client.py) is a LangChain MCP client. It uses `MCPAdapter` to connect to `http://127.0.0.1:8000/mcp`.

The client:

- Lists tools exposed by the MCP server.
- Converts discovered MCP tools for LangChain.
- Sends a system prompt and user prompt to Gemini.
- Receives Gemini's tool-selection decisions.
- Executes selected MCP tools.
- Sends tool output back through the agent.
- Prints the final response or maintains conversation context with `InMemorySaver`.

The client runs in interactive mode by default. Enter `q` to end it.

### MCP Server

[server.py](src/server.py) creates the FastMCP server named **MCP Order Handler**.

The server:

- Runs over Streamable HTTP on port `8000`.
- Initializes the SQLite database at startup.
- Registers five order-management tools.
- Validates function parameters and Pydantic response models.
- Removes unsupported `additionalProperties` keys from exposed tool schemas.
- Converts database results into MCP structured responses.

### Database

[database.py](src/database.py) implements the persistence layer. It:

- Resolves the database path relative to the repository root.
- Creates `data/orders.db` if it does not exist.
- Creates the `orders` table if it does not exist.
- Opens and closes SQLite connections for each operation.
- Uses parameterized SQL to prevent SQL injection.
- Returns dictionaries or operation messages that the MCP server validates.

### LLM

The optional LangChain client uses **Google Gemini 3.5 Flash Lite** through `ChatGoogleGenerativeAI`.

The LLM:

- Understands natural-language order requests.
- Reviews the discovered MCP tool names and schemas.
- Decides whether a tool call is required.
- Extracts values for required parameters.
- Calls the MCP tool through LangChain.
- Uses the tool response to produce a final user-facing answer.

The LLM does not connect directly to SQLite. It can only access order data through the MCP tools.

## MCP Tools

### `create_order`

Creates a new order and stores it in SQLite.

| Parameter | Type | Required | Default | Description |
|---|---|---:|---|---|
| `order_number` | string | Yes | - | Unique order identifier, for example `ORD-001`. |
| `customer_name` | string | Yes | - | Name of the customer. |
| `product_name` | string | Yes | - | Name or identifier of the purchased product. |
| `quantity` | integer | No | `1` | Number of units; must be at least `1`. |
| `total_amount` | number | No | `0.0` | Total order amount; must not be negative. |

**Database behavior**

- Sets `status` to `pending`.
- Generates `id` using SQLite auto-increment.
- Generates `created_at` using SQLite's current timestamp.
- Rejects duplicate `order_number` values.
- Returns an `Order` model or an `OperationError` model.

**Example input**

```json
{
  "order_number": "ORD-001",
  "customer_name": "Ada",
  "product_name": "Keyboard",
  "quantity": 2,
  "total_amount": 99.50
}
```

**Example result**

```json
{
  "id": 1,
  "order_number": "ORD-001",
  "customer_name": "Ada",
  "product_name": "Keyboard",
  "quantity": 2,
  "total_amount": 99.5,
  "status": "pending",
  "created_at": "2026-12-14 11:30:17"
}
```

### `list_orders`

Returns every order in ascending numeric ID order.

| Parameter | Type | Description |
|---|---|---|
| None | - | No parameters are required. |

**Database behavior**

- Executes `SELECT * FROM orders ORDER BY id`.
- Converts each SQLite row into an `Order` model.
- Returns an empty array when no orders exist.

**Example result**

```json
[
  {
    "id": 1,
    "order_number": "ORD-001",
    "customer_name": "Ada",
    "product_name": "Keyboard",
    "quantity": 2,
    "total_amount": 99.5,
    "status": "pending",
    "created_at": "2026-12-14 11:30:17"
  }
]
```

### `update_order_status`

Updates the status of an existing order.

| Parameter | Type | Required | Description |
|---|---|---:|---|
| `order_id` | integer | Yes | Numeric `id` returned by `create_order` or `list_orders`. |
| `status` | enum string | Yes | One of the supported order statuses below. |

Allowed statuses:

```text
pending -> processing -> shipped -> delivered
                             
cancelled
```

The server restricts status values to:

- `pending`
- `processing`
- `shipped`
- `delivered`
- `cancelled`

**Database behavior**

- Executes `UPDATE orders SET status = ? WHERE id = ?`.
- Returns the complete updated order.
- Returns `{"error": "the order id <id> does not exist"}` when the ID is unknown.

**Example input**

```json
{
  "order_id": 1,
  "status": "processing"
}
```

### `delete_order`

Permanently deletes one order by its numeric ID.

| Parameter | Type | Required | Description |
|---|---|---:|---|
| `order_id` | integer | Yes | Numeric `id` of the order to delete. |

**Database behavior**

- Finds the order first.
- Deletes it only if the ID exists.
- Returns a success message when deleted.
- Returns `{"error": "the order id <id> does not exist"}` for an unknown ID.

**Example result**

```json
{
  "message": "Order with id 1 has been deleted successfully."
}
```

### `delete_all_orders`

Permanently deletes every row in the `orders` table.

| Parameter | Type | Description |
|---|---|---|
| None | - | No parameters are required. |

**Database behavior**

- Executes `DELETE FROM orders`.
- Commits the transaction.
- Returns a success message.
- Is destructive and should only be called after explicit confirmation.

**Example result**

```json
{
  "message": "All orders have been deleted successfully."
}
```

## SQLite Database Model

The database is stored at [data/orders.db](data/orders.db).

```sql
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT NOT NULL UNIQUE,
    customer_name TEXT NOT NULL,
    product_name TEXT NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    total_amount REAL NOT NULL,
    status TEXT DEFAULT 'pending',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

| Column | Constraints | Purpose |
|---|---|---|
| `id` | Integer primary key, auto-increment | Internal unique order ID used by update and delete tools. |
| `order_number` | Text, not null, unique | External order identifier. |
| `customer_name` | Text, not null | Customer associated with the order. |
| `product_name` | Text, not null | Purchased product. |
| `quantity` | Integer, not null, default `1` | Number of units. |
| `total_amount` | Real, not null | Total amount for the order. |
| `status` | Text, default `pending` | Current order lifecycle status. |
| `created_at` | Datetime, default current timestamp | Order creation time. |

## Request Flow

### Direct MCP Host Request

1. A user asks VS Code to perform an order operation.
2. The VS Code MCP host reads [.mcp.json](.mcp.json).
3. The host connects to `http://127.0.0.1:8000/mcp`.
4. The host requests the tool list from FastMCP.
5. The host sends an approved tool call with typed arguments.
6. The FastMCP server calls the matching Python function.
7. The function calls the SQLite database layer.
8. SQLite executes SQL and commits changes when required.
9. The server validates and returns the structured result.
10. The host displays the result to the user.

### LangChain and LLM Request

1. The user enters a natural-language request in the LangChain terminal.
2. `MCPAdapter` discovers the MCP tools.
3. LangChain sends the prompt and tool definitions to Gemini.
4. Gemini decides whether to answer directly or call an MCP tool.
5. LangChain forwards the tool call to the MCP server.
6. FastMCP executes the function and database operation.
7. The server returns the structured MCP result.
8. LangChain sends the result back to Gemini.
9. Gemini produces a final natural-language response.

## VS Code MCP Configuration

[.mcp.json](.mcp.json) registers the server with VS Code-compatible MCP hosts:

```json
{
  "mcpServers": {
    "mcp_order_handler": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

After changing server tools or schemas, restart the MCP server and reload or restart the MCP host connection.

## Installation

Requirements:

- Windows, Linux, or macOS
- Python 3.12 or newer
- [`uv`](https://docs.astral.sh/uv/getting-started/installation/)
- An optional Google Gemini API key for the LangChain client

Install dependencies:

```powershell
uv sync --locked
```

## Run the MCP Server

Initialize and start the server:

```powershell
uv run python src/server.py
```

The server is ready when Uvicorn reports:

```text
Uvicorn running on http://127.0.0.1:8000
```

Stop it with `Ctrl+C`.

## Run the LangChain Client

Copy the environment template and configure the Gemini credential:

```powershell
Copy-Item .env.example .env
```

Add the API key to `.env`:

```env
GOOGLE_API_KEY=your_google_api_key
```

With the MCP server running, start the interactive client:

```powershell
uv run python src/langchain_client.py
```

Example prompts:

```text
Create an order for customer Ada with product Keyboard, quantity 2, and total 99.50.
```

```text
List all orders, then set order 1 to processing.
```

```text
Delete order 1 after I confirm it.
```

## Run the Web UI

A Streamlit chat interface (`src/app.py`) lets you talk to the same Gemini agent in the browser. The sidebar shows the live orders table, and each answer lists the MCP tool calls the agent made.

Start the MCP server and the UI together in the background (Git Bash):

```bash
./start.sh
```

Then open http://localhost:8501. Logs are written to `logs/server.log` and `logs/ui.log`. Stop both with:

```bash
./stop.sh
```

To run only the UI in the foreground (with the MCP server already running):

```bash
uv run streamlit run src/app.py
```

The port is set in `.streamlit/config.toml` (default `8501`).

### How `app.py` runs

`app.py` has no `main()` function. Streamlit executes the whole script top to bottom, and runs it again on every interaction (sending a message, clicking a button or suggestion). Each run goes through these stages:

1. **Setup:** imports, `load_dotenv()`, `init_db()` and helper function definitions.
2. **Page layout:** starts at `st.set_page_config(...)`. Initializes session state (chat history and conversation thread ID), then draws the sidebar orders table, the title and the chat history.
3. **Input:** `st.chat_input(...)` returns the user's message, or `None` when nothing was sent in this run.
4. **Agent call:** under `if prompt:`, the app calls `asyncio.run(ask_agent(...))`, stores the reply and calls `st.rerun()` to redraw the page with the updated orders.

`ask_agent()` is the core function, equivalent to `main2()` in `langchain_client.py`. It connects to the MCP server, builds the Gemini agent with the MCP tools and sends the prompt. It returns the answer and the list of tool calls shown under each reply. Conversation memory is kept by an `InMemorySaver` checkpointer, keyed by the chat's thread ID.

Because Streamlit apps are started with `streamlit run`, the UI has no script entry in `pyproject.toml`.

## Security and Operational Notes

- The server is local and does not implement authentication or authorization.
- Do not expose port `8000` to an untrusted network without adding authentication and transport security.
- Delete operations are permanent.
- `order_number` is unique; duplicate values are rejected.
- Gemini API keys must remain in `.env` and must not be committed.
- SQLite is suitable for local demonstration and single-process use.
- Concurrent processes can access SQLite, but this project does not implement migrations or distributed transactions.

## Repository Structure

```text
src/server.py          FastMCP server, tool definitions, Pydantic models
src/database.py        SQLite initialization and CRUD operations
src/langchain_client.py LangChain MCP client and Gemini integration
src/app.py             Streamlit chat UI for the agent
start.sh / stop.sh     Start/stop MCP server and UI in the background
data/orders.db         Persistent SQLite order database
.mcp.json               VS Code MCP host configuration
pyproject.toml          Package metadata and dependencies
README.md               Project documentation
LICENSE                 GNU GPL v3 license
```

## License

Copyright (C) 2026 Khusyal Singh

This project is licensed under the GNU General Public License v3.0.
