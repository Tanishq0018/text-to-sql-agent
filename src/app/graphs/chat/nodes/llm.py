import json
import os
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import httpx
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables.config import RunnableConfig
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.types import StreamWriter
from loguru import logger
from pydantic.json_schema import JsonSchemaValue

from app.graphs import Node
from app.utils import PromptStore

from ..state import ChatGraphState

_PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "gemini": {
        "base_url": "",
        "model": "gemini-3.5-flash-lite",
        "env_key": "GOOGLE_API_KEY",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "llama-3.3-70b-versatile",
        "env_key": "GROQ_API_KEY",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "env_key": "OPENROUTER_API_KEY",
    },
    "ollama": {
        "base_url": os.getenv(
            "OLLAMA_BASE_URL", "http://localhost:11434/v1/chat/completions"
        ),
        "model": os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b"),
        "env_key": "",
    },
    "demo": {
        "base_url": "",
        "model": "local-demo",
        "env_key": "",
    },
}


def _resolve_provider(node_config: dict[str, Any]) -> tuple[str, str, str]:
    """Resolve (provider, model_name, api_key) from config and environment."""
    provider = (node_config.get("provider") or "auto").lower()
    explicit_key = (node_config.get("llm_api_key") or "").strip()

    if provider == "auto":
        if explicit_key:
            if explicit_key.startswith("gsk_"):
                provider = "groq"
            elif explicit_key.startswith("sk-or-"):
                provider = "openrouter"
            else:
                provider = "gemini"
        elif os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
            provider = "gemini"
        elif os.getenv("GROQ_API_KEY"):
            provider = "groq"
        elif os.getenv("OPENROUTER_API_KEY"):
            provider = "openrouter"
        else:
            provider = "demo"

    meta = _PROVIDER_DEFAULTS.get(provider, _PROVIDER_DEFAULTS["demo"])
    requested_model = (node_config.get("primary_model") or "").strip()
    if provider == "gemini":
        model_name = requested_model or meta["model"]
    else:
        model_name = (
            requested_model
            if requested_model and not requested_model.startswith("gemini-")
            else meta["model"]
        )

    if explicit_key:
        api_key = explicit_key
    elif provider == "gemini":
        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
    elif meta["env_key"]:
        api_key = os.getenv(meta["env_key"], "")
    else:
        api_key = ""

    return provider, model_name, api_key


def _to_langchain_messages(
    messages: list[dict[str, Any]], system_prompt: str
) -> list[BaseMessage]:
    """Convert graph state messages into LangChain BaseMessage objects."""
    lc_messages: list[BaseMessage] = [SystemMessage(content=system_prompt)]
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content")
        if isinstance(content, str):
            if role == "user":
                lc_messages.append(HumanMessage(content=content))
            else:
                lc_messages.append(AIMessage(content=content))
            continue
        if not isinstance(content, list):
            continue

        if role == "assistant":
            text_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            for block in content:
                btype = block.get("type")
                if btype == "text":
                    text_parts.append(block.get("text", ""))
                elif btype == "tool_use":
                    tool_calls.append(
                        {
                            "id": block.get("id", f"call_{uuid.uuid4().hex[:8]}"),
                            "name": block.get("name", ""),
                            "args": block.get("input", {}),
                        }
                    )
            lc_messages.append(
                AIMessage(content="".join(text_parts), tool_calls=tool_calls)
            )
        elif role == "user":
            text_parts = []
            for block in content:
                btype = block.get("type")
                if btype == "tool_result":
                    lc_messages.append(
                        ToolMessage(
                            content=str(block.get("content", "")),
                            tool_call_id=block.get("tool_use_id", ""),
                        )
                    )
                elif btype == "text":
                    text_parts.append(block.get("text", ""))
            if text_parts:
                lc_messages.append(HumanMessage(content="".join(text_parts)))
    return lc_messages


def _to_openai_messages(
    messages: list[dict[str, Any]], system_prompt: str
) -> list[dict[str, Any]]:
    """Convert graph state messages into OpenAI-compatible chat messages."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content")
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        if not isinstance(content, list):
            continue

        if role == "assistant":
            text_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            for block in content:
                btype = block.get("type")
                if btype == "text":
                    text_parts.append(block.get("text", ""))
                elif btype == "tool_use":
                    tool_calls.append(
                        {
                            "id": block.get("id", f"call_{uuid.uuid4().hex[:8]}"),
                            "type": "function",
                            "function": {
                                "name": block.get("name", ""),
                                "arguments": json.dumps(block.get("input", {})),
                            },
                        }
                    )
            entry: dict[str, Any] = {
                "role": "assistant",
                "content": "".join(text_parts) or None,
            }
            if tool_calls:
                entry["tool_calls"] = tool_calls
            out.append(entry)
        elif role == "user":
            text_parts = []
            for block in content:
                btype = block.get("type")
                if btype == "tool_result":
                    out.append(
                        {
                            "role": "tool",
                            "tool_call_id": block.get("tool_use_id", ""),
                            "content": str(block.get("content", "")),
                        }
                    )
                elif btype == "text":
                    text_parts.append(block.get("text", ""))
            if text_parts:
                out.append({"role": "user", "content": "".join(text_parts)})
    return out


def _to_openai_tools(
    tool_schemas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert tool schemas to OpenAI function-calling tool definitions."""
    return [
        {
            "type": "function",
            "function": {
                "name": schema["name"],
                "description": schema.get("description", ""),
                "parameters": schema.get("input_schema", {"type": "object"}),
            },
        }
        for schema in tool_schemas
    ]


def _parse_tables_from_xml(tables_xml: str) -> list[dict[str, Any]]:
    """Parse table and column metadata from XML schema string."""
    if not tables_xml:
        return []
    try:
        root = ET.fromstring(tables_xml)
        tables: list[dict[str, Any]] = []
        for tbl in root.findall(".//table"):
            name = tbl.attrib.get("name", "")
            cols = [
                {
                    "name": c.attrib.get("name", ""),
                    "type": c.attrib.get("data_type", ""),
                }
                for c in tbl.findall("column")
            ]
            if name:
                tables.append({"name": name, "columns": cols})
        return tables
    except Exception:
        return []


def _build_demo_sql(question: str, tables: list[dict[str, Any]]) -> str:
    """Build a reasonable read-only SQL query for local demo mode."""
    if not tables:
        return "SELECT 1 AS status;"

    q = question.lower()
    best_table = tables[0]
    for t in tables:
        t_words = t["name"].lower().split("_")
        if any(w in q for w in t_words if len(w) > 2):
            best_table = t
            break

    tname = best_table["name"]
    cols = best_table["columns"]
    col_names = [c["name"] for c in cols]
    numeric_cols = [
        c["name"]
        for c in cols
        if any(
            k in c["type"].upper()
            for k in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "NUMERIC", "BIGINT")
        )
        and not c["name"].lower().endswith("_id")
        and c["name"].lower() != "id"
    ]
    text_cols = [
        c["name"]
        for c in cols
        if any(k in c["type"].upper() for k in ("VARCHAR", "TEXT", "CHAR", "STRING"))
    ]

    if any(k in q for k in ("count", "how many", "total number")):
        if text_cols and ("by " in q or "per " in q or "each " in q):
            grp = text_cols[0]
            return (
                f"SELECT {grp}, COUNT(*) AS total_count "
                f"FROM {tname} GROUP BY {grp} ORDER BY total_count DESC LIMIT 10"
            )
        return f"SELECT COUNT(*) AS total_rows FROM {tname}"

    if any(k in q for k in ("top", "highest", "revenue", "sum", "total", "sales")):
        if text_cols and numeric_cols:
            grp = text_cols[0]
            val = numeric_cols[0]
            return (
                f"SELECT {grp}, ROUND(SUM({val}), 2) AS total_{val}, "
                f"COUNT(*) AS record_count "
                f"FROM {tname} GROUP BY {grp} "
                f"ORDER BY total_{val} DESC LIMIT 10"
            )
        if numeric_cols:
            val = numeric_cols[0]
            return f"SELECT * FROM {tname} ORDER BY {val} DESC LIMIT 10"

    if any(k in q for k in ("avg", "average", "mean")):
        if numeric_cols:
            aggs = ", ".join(
                f"ROUND(AVG({c}), 2) AS avg_{c}" for c in numeric_cols[:4]
            )
            return f"SELECT {aggs} FROM {tname}"

    selected = ", ".join(col_names[:8]) if col_names else "*"
    return f"SELECT {selected} FROM {tname} LIMIT 15"


class LLM(Node[ChatGraphState]):
    """Interacts with Google Gemini (via langchain-google-genai) or free OpenAI-compatible providers."""

    name = "llm"

    def __init__(
        self,
        tool_schemas: dict[str, dict[str, str | JsonSchemaValue]],
        prompt_store: PromptStore,
    ) -> None:
        self.prompt_store = prompt_store
        self.tool_schemas = [dict(s) for s in tool_schemas.values()]

    def _validate_config(self, config: RunnableConfig) -> dict[str, Any]:
        node_config = config.get("configurable", {}).get(self.name)
        if not node_config:
            raise KeyError(
                f"Configuration for node '{self.name}' is missing in 'configurable'."
            )
        return node_config

    def _render_system_prompt(self, node_config: dict[str, Any]) -> str:
        mode = node_config.get("mode", "generate")
        tables = node_config.get("tables", "")
        rendered = self.prompt_store.get_prompt("system.jinja2").render(
            tables=tables, mode=mode
        )
        return (
            f"<current_date>{datetime.now(timezone.utc).date()}</current_date>\n"
            f"{rendered}"
        )

    async def _execute_gemini(
        self,
        model_name: str,
        api_key: str,
        node_config: dict[str, Any],
        state: ChatGraphState,
        writer: StreamWriter,
    ) -> ChatGraphState:
        """Stream response and tool calls from Google Gemini via langchain-google-genai."""
        if not api_key:
            raise RuntimeError(
                "GOOGLE_API_KEY is not set. Add a free key from https://aistudio.google.com/apikey"
            )

        llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            max_output_tokens=node_config.get("max_tokens", 8_192),
            temperature=0,
        )

        mode = node_config.get("mode", "generate")
        if self.tool_schemas and mode == "generate":
            openai_tools = _to_openai_tools(self.tool_schemas)
            runnable = llm.bind_tools(openai_tools)
        else:
            runnable = llm

        system_prompt = self._render_system_prompt(node_config)
        lc_messages = _to_langchain_messages(state.messages, system_prompt)

        text_buffer = ""
        text_started = False
        aggregated: Any = None

        async for chunk in runnable.astream(lc_messages):
            aggregated = chunk if aggregated is None else aggregated + chunk

            chunk_content = chunk.content
            delta_text = ""
            if isinstance(chunk_content, str):
                delta_text = chunk_content
            elif isinstance(chunk_content, list):
                for part in chunk_content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        delta_text += part.get("text", "")
                    elif isinstance(part, str):
                        delta_text += part

            if delta_text:
                if not text_started:
                    writer({"block-start": "text"})
                    text_started = True
                text_buffer += delta_text
                writer({"text": delta_text})

        if text_started:
            writer({"block-end": "text"})

        content: list[dict[str, Any]] = []
        if text_buffer:
            content.append({"type": "text", "text": text_buffer})

        tool_calls = getattr(aggregated, "tool_calls", None) or []
        if tool_calls:
            for tc in tool_calls:
                tc_id = tc.get("id") or f"call_{uuid.uuid4().hex[:8]}"
                tc_name = tc.get("name", "query_executor")
                tc_args = tc.get("args", {})
                writer({"block-start": "tool-input"})
                writer({"tool-input": json.dumps(tc_args)})
                writer({"block-end": "tool-input"})
                content.append(
                    {
                        "type": "tool_use",
                        "id": tc_id,
                        "name": tc_name,
                        "input": tc_args,
                    }
                )
            stop_reason = "tool_use"
        else:
            stop_reason = "end_turn"

        return ChatGraphState(
            messages=[{"role": "assistant", "content": content}],
            stop_reason=stop_reason,
            interrupt_policy=state.interrupt_policy,
        )

    async def _execute_openai_compat(
        self,
        provider: str,
        model_name: str,
        api_key: str,
        node_config: dict[str, Any],
        state: ChatGraphState,
        writer: StreamWriter,
    ) -> ChatGraphState:
        meta = _PROVIDER_DEFAULTS[provider]
        base_url = meta["base_url"]
        system_prompt = self._render_system_prompt(node_config)
        messages = _to_openai_messages(state.messages, system_prompt)
        tools = _to_openai_tools(self.tool_schemas)

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "max_tokens": node_config.get("max_tokens", 8_192),
            "stream": True,
        }
        if tools and node_config.get("mode", "generate") == "generate":
            payload["tools"] = tools

        text_buffer = ""
        text_started = False
        tool_calls_acc: dict[int, dict[str, str]] = {}
        finish_reason = "stop"

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST", base_url, headers=headers, json=payload
            ) as resp:
                if resp.status_code >= 400:
                    err_body = await resp.aread()
                    raise RuntimeError(
                        f"{provider} API error ({resp.status_code}): "
                        f"{err_body.decode(errors='ignore')[:400]}"
                    )

                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if choice.get("finish_reason"):
                        finish_reason = choice["finish_reason"]

                    delta = choice.get("delta") or {}
                    delta_text = delta.get("content")
                    if delta_text:
                        if not text_started:
                            writer({"block-start": "text"})
                            text_started = True
                        text_buffer += delta_text
                        writer({"text": delta_text})

                    for tc in delta.get("tool_calls") or []:
                        idx = tc.get("index", 0)
                        if idx not in tool_calls_acc:
                            tool_calls_acc[idx] = {
                                "id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                                "name": tc.get("function", {}).get("name", ""),
                                "arguments": "",
                            }
                            if text_started:
                                writer({"block-end": "text"})
                                text_started = False
                            writer({"block-start": "tool-input"})
                        else:
                            if tc.get("id"):
                                tool_calls_acc[idx]["id"] = tc["id"]
                            fn_name = tc.get("function", {}).get("name")
                            if fn_name:
                                tool_calls_acc[idx]["name"] = fn_name

                        arg_delta = tc.get("function", {}).get("arguments", "")
                        if arg_delta:
                            tool_calls_acc[idx]["arguments"] += arg_delta
                            writer({"tool-input": arg_delta})

        if text_started:
            writer({"block-end": "text"})

        content: list[dict[str, Any]] = []
        if text_buffer:
            content.append({"type": "text", "text": text_buffer})

        if tool_calls_acc:
            for idx in sorted(tool_calls_acc.keys()):
                tc = tool_calls_acc[idx]
                writer({"block-end": "tool-input"})
                try:
                    parsed_args = json.loads(tc["arguments"] or "{}")
                except json.JSONDecodeError:
                    parsed_args = {"purpose": "final", "query": tc["arguments"]}
                content.append(
                    {
                        "type": "tool_use",
                        "id": tc["id"],
                        "name": tc["name"] or "query_executor",
                        "input": parsed_args,
                    }
                )
            stop_reason = "tool_use"
        else:
            stop_reason = "tool_use" if finish_reason == "tool_calls" else "end_turn"

        return ChatGraphState(
            messages=[{"role": "assistant", "content": content}],
            stop_reason=stop_reason,
            interrupt_policy=state.interrupt_policy,
        )

    async def _execute_demo(
        self,
        node_config: dict[str, Any],
        state: ChatGraphState,
        writer: StreamWriter,
    ) -> ChatGraphState:
        """Built-in free local mode: generates & runs real SQL on DuckDB/DB without an API key."""
        mode = node_config.get("mode", "generate")
        last_msg = state.messages[-1]
        last_content = last_msg.get("content")

        if isinstance(last_content, list) and any(
            b.get("type") == "tool_result" for b in last_content
        ):
            tool_out_raw = next(
                (b.get("content", "") for b in last_content if b.get("type") == "tool_result"),
                "{}",
            )
            try:
                parsed = json.loads(tool_out_raw)
            except Exception:
                parsed = {"raw": tool_out_raw}

            if "error" in parsed:
                reply = (
                    f"The query returned an error: `{parsed.get('message') or parsed.get('error')}`.\n\n"
                    "Try rephrasing or add a free **Google Gemini** (`GOOGLE_API_KEY`) key for full AI reasoning."
                )
            else:
                rows = parsed.get("results", [])
                row_count = len(rows)
                reply = (
                    f"Executed the SQL query and returned **{row_count} row{'s' if row_count != 1 else ''}**.\n\n"
                    "> Running in **Free Local Demo Mode** (no LLM API key needed). "
                    "Add a free **Google Gemini** (`GOOGLE_API_KEY`) or **Groq** key in `.env` or the sidebar for full AI reasoning."
                )

            writer({"block-start": "text"})
            writer({"text": reply})
            writer({"block-end": "text"})
            return ChatGraphState(
                messages=[{"role": "assistant", "content": [{"type": "text", "text": reply}]}],
                stop_reason="end_turn",
                interrupt_policy=state.interrupt_policy,
            )

        user_text = last_content if isinstance(last_content, str) else ""
        tables = _parse_tables_from_xml(node_config.get("tables", ""))

        if mode == "explain":
            reply = (
                "### SQL Explanation (Local Demo Mode)\n\n"
                f"Your query:\n```sql\n{user_text}\n```\n\n"
                "- **SELECT / FROM**: Specifies the columns to project and the source table(s).\n"
                "- **Filters & Aggregation**: Any `WHERE`, `GROUP BY`, `ORDER BY`, and `LIMIT` clauses narrow, group, and sort the result set.\n\n"
                "> Tip: Add a free `GOOGLE_API_KEY` for deep clause-by-clause AI explanations."
            )
            writer({"block-start": "text"})
            writer({"text": reply})
            writer({"block-end": "text"})
            return ChatGraphState(
                messages=[{"role": "assistant", "content": [{"type": "text", "text": reply}]}],
                stop_reason="end_turn",
                interrupt_policy=state.interrupt_policy,
            )

        if mode == "optimize":
            reply = (
                "### SQL Optimization Tips (Local Demo Mode)\n\n"
                "1. **Avoid `SELECT *`** — project only the columns you need.\n"
                "2. **Filter early** — push selective predicates into `WHERE` before joins or aggregations.\n"
                "3. **Index join & filter columns** — ensure foreign keys and `WHERE` columns are indexed.\n"
                "4. **Bound results** — add `LIMIT` when exploring large tables.\n\n"
                "> Tip: Add a free `GOOGLE_API_KEY` for tailored query rewrites."
            )
            writer({"block-start": "text"})
            writer({"text": reply})
            writer({"block-end": "text"})
            return ChatGraphState(
                messages=[{"role": "assistant", "content": [{"type": "text", "text": reply}]}],
                stop_reason="end_turn",
                interrupt_policy=state.interrupt_policy,
            )

        sql = _build_demo_sql(user_text, tables)
        tool_input = {"purpose": "final", "query": sql}
        tool_id = f"demo_{uuid.uuid4().hex[:8]}"

        writer({"block-start": "tool-input"})
        writer({"tool-input": json.dumps(tool_input)})
        writer({"block-end": "tool-input"})

        return ChatGraphState(
            messages=[
                {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": tool_id,
                            "name": "query_executor",
                            "input": tool_input,
                        }
                    ],
                }
            ],
            stop_reason="tool_use",
            interrupt_policy=state.interrupt_policy,
        )

    async def __call__(
        self,
        state: ChatGraphState,
        config: RunnableConfig,
        writer: StreamWriter,
    ) -> ChatGraphState:
        node_config = self._validate_config(config=config)
        provider, model_name, api_key = _resolve_provider(node_config)
        logger.info("LLM node invoking provider={p} model={m}", p=provider, m=model_name)

        if provider == "demo":
            return await self._execute_demo(
                node_config=node_config, state=state, writer=writer
            )

        if provider == "gemini":
            return await self._execute_gemini(
                model_name=model_name,
                api_key=api_key,
                node_config=node_config,
                state=state,
                writer=writer,
            )

        return await self._execute_openai_compat(
            provider=provider,
            model_name=model_name,
            api_key=api_key,
            node_config=node_config,
            state=state,
            writer=writer,
        )
