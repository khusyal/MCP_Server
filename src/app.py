import asyncio
import time
from uuid import uuid4

import streamlit as st
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter
from langchain.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver

from database import get_all_orders, init_db

load_dotenv()
init_db()

MCP_URL = "http://127.0.0.1:8000/mcp"
MODEL = "gemini-3.5-flash-lite"
SYSTEM_PROMPT = "you are a helpful order management assistant"

SUGGESTIONS = {
    ":blue[:material/list:] List all orders": "List all orders in the database",
    ":green[:material/add:] Create an order": "Create order ORD-100 for Alice: 2 laptops, total 2400",
    ":orange[:material/local_shipping:] Ship an order": "Mark the most recent order as shipped",
}


@st.cache_resource
def get_checkpointer() -> InMemorySaver:
    return InMemorySaver()


async def ask_agent(prompt: str, thread_id: str) -> tuple[str, list[dict]]:
    async with MCPAdapter(MCP_URL) as mcp_adapter:
        tools = await mcp_adapter.list_tools()
        agent = create_agent(
            model=ChatGoogleGenerativeAI(model=MODEL),
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            checkpointer=get_checkpointer(),
        )
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=prompt)]},
            config={"configurable": {"thread_id": thread_id}},
        )

    # Only this turn's messages: everything after the last human message
    messages = result["messages"]
    last_human = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
    steps = [
        {"label": call["name"], "detail": call["args"]}
        for message in messages[last_human:]
        for call in getattr(message, "tool_calls", [])
    ]
    return messages[-1].text, steps


def render_steps(steps: list[dict], seconds: int) -> None:
    label = f"Used {len(steps)} MCP tool call{'s' if len(steps) != 1 else ''} in {seconds}s"
    with st.status(label, type="compact", state="complete"):
        for step in steps:
            with st.status(f":material/build: {step['label']}", type="step", state="complete"):
                st.json(step["detail"], expanded=True)


st.set_page_config(page_title="MCP order handler", page_icon=":material/inventory_2:", layout="wide")

st.session_state.setdefault("messages", [])
st.session_state.setdefault("thread_id", uuid4().hex)


def new_chat() -> None:
    st.session_state.messages = []
    st.session_state.thread_id = uuid4().hex


@st.fragment
def orders_panel() -> None:
    st.button("Refresh", icon=":material/refresh:", type="tertiary")
    orders = get_all_orders()
    if orders:
        st.dataframe(
            orders,
            hide_index=True,
            column_order=["id", "order_number", "customer_name", "product_name", "quantity", "total_amount", "status"],
            column_config={"total_amount": st.column_config.NumberColumn("total", format="%.2f")},
        )
    else:
        st.caption("No orders yet.")


with st.sidebar:
    st.header("Orders")
    orders_panel()
    st.button("New chat", icon=":material/edit_square:", width="stretch", on_click=new_chat)

st.title("MCP order handler")
st.caption(f"Chat with a {MODEL} agent that manages orders through MCP tools at `{MCP_URL}`.")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg.get("steps"):
            render_steps(msg["steps"], msg["seconds"])
        st.markdown(msg["content"])

prompt = st.chat_input("Ask about orders", submit_mode="disable")

if not st.session_state.messages:
    suggestions = st.empty()
    selected = suggestions.pills("Try asking", list(SUGGESTIONS), label_visibility="collapsed")
    if selected:
        prompt = SUGGESTIONS[selected]
    if prompt:
        suggestions.empty()

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        start = time.monotonic()
        with st.status(":shimmer[Thinking]", type="compact") as status:
            try:
                answer, steps = asyncio.run(ask_agent(prompt, st.session_state.thread_id))
            except Exception as exc:
                status.update(label="Failed", state="error")
                st.error(
                    f"Could not reach the agent. Is the MCP server running on {MCP_URL}?\n\n`{exc}`",
                    title="Request failed",
                )
                st.stop()
            status.update(label="Done", state="complete")

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "steps": steps, "seconds": round(time.monotonic() - start)}
    )
    st.rerun()
