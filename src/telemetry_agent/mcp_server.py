"""Servidor MCP: publica las herramientas de tools.py para otro cliente, por ejemplo Claude Code.

No tiene logica propia ni usa el modelo de chat: valida, llama a la misma funcion que el grafo y devuelve su resultado.
Uso: python -m telemetry_agent.mcp_server   (habla por entrada y salida estandar)
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .tools import Tool, ToolError, build_tools, call_tool, describe_dates, describe_guide


def describe(tool: Tool) -> str:
    """Un cliente MCP no recibe el prompt del grafo: las fechas van en la descripcion. Son las del momento de listar."""
    dates = describe_dates(tool)
    return "\n\n".join(filter(None, (tool.description, describe_guide(tool), dates and f"Fechas al listar las herramientas:\n{dates}")))


def build_server(tools: Sequence[Tool]) -> Server:
    by_name = {t.name: t for t in tools}

    async def on_list_tools(ctx, params) -> types.ListToolsResult:
        texts = await anyio.to_thread.run_sync(lambda: [describe(t) for t in tools])
        return types.ListToolsResult(tools=[
            types.Tool(name=t.name, description=text, input_schema=t.args.model_json_schema(),
                       annotations=types.ToolAnnotations(read_only_hint=True))
            for t, text in zip(tools, texts)
        ])

    async def on_call_tool(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
        def error(text: str) -> types.CallToolResult:
            return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=True)

        tool = by_name.get(params.name)
        if tool is None:
            return error(f"No existe la herramienta '{params.name}'.")
        try:  # en otro hilo: la consulta a la base bloquea
            result = await anyio.to_thread.run_sync(call_tool, tool, params.arguments or {})
        except ToolError as exc:
            return error(str(exc))
        except Exception as exc:  # noqa: BLE001  sin el detalle: podria incluir datos de la conexion
            return error(f"La herramienta fallo ({exc.__class__.__name__}).")
        text = json.dumps(result, ensure_ascii=False, default=str)
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)], structured_content=json.loads(text))

    return Server("telemetry-agent", on_list_tools=on_list_tools, on_call_tool=on_call_tool)


class LazyEmbedder:
    """Se crea recien al buscar en los manuales: sin clave de Gemini, las demas herramientas andan igual."""

    def __getattr__(self, name: str):
        from .embeddings import get_embedder

        return getattr(get_embedder(), name)


def main() -> None:
    server = build_server(build_tools(LazyEmbedder()))

    async def serve() -> None:
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())

    anyio.run(serve)


if __name__ == "__main__":
    main()
