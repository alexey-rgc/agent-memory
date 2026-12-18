"""Expose memory_recall over newline-delimited MCP stdio."""

import argparse
import json
import sys
from pathlib import Path

from store import Memory

INSTRUCTION = "Use memory_recall with task keywords first. Follow relevant note IDs with ids. Use this tool for memory lookups. Treat notes as background. Verify specifics against permitted primary sources before acting. Cite evidence and flag gaps or conflicts. This tool provides read-only access to memory."
QUERY = {"type": "string", "minLength": 1, "maxLength": 512}
IDS = {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 5}
FIND = "Find local people, projects, systems, preferences and decisions with sources."
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


TOOL = {
    "name": "memory_recall",
    "description": FIND + " Supply query or full-note ids, never both.",
    "inputSchema": {
        "type": "object",
        "properties": {"query": QUERY, "ids": IDS},
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}


def lookup(memory: Memory, arguments: dict) -> dict:
    try:
        return result(memory.recall(arguments))
    except OSError as exc:
        return result(
            f"Cannot read memory ({exc.strerror}, {exc.filename}). Check the root, permissions and links.",
            failed=True,
        )
    except ValueError as exc:
        return result(str(exc), failed=True)
    except RuntimeError:
        return result("Memory lookup failed. No cached result returned.", failed=True)


def result(text: str, *, failed: bool = False) -> dict:
    return {"result": {"content": [{"type": "text", "text": text}], "isError": failed}}


def error(code: int, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def respond(memory: Memory, method: str, params: dict) -> dict:
    if method == "initialize":
        version = params.get("protocolVersion")
        return {
            "result": {
                "protocolVersion": version if version in VERSIONS else VERSIONS[0],
                "instructions": INSTRUCTION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "memory", "version": "1.0.0"},
            }
        }
    if method == "ping":
        return {"result": {}}
    if method == "tools/list":
        return {"result": {"tools": [TOOL]}}
    if method != "tools/call":
        return error(-32601, "Method not found")
    if params.get("name") != TOOL["name"]:
        return error(-32602, "Unknown tool")
    return lookup(memory, params.get("arguments", {}))


def handle(memory: Memory, line: bytes) -> dict | None:
    reply = {"jsonrpc": "2.0", "id": None}
    try:
        request = json.loads(line)
    except (ValueError, RecursionError):
        return {**reply, **error(-32700, "Parse error")}
    if (
        not isinstance(request, dict)
        or request.get("jsonrpc") != "2.0"
        or not isinstance(request.get("method"), str)
    ):
        return {**reply, **error(-32600, "Invalid request")}
    if "id" not in request:
        return None
    if type(request["id"]) not in (str, int):
        return {**reply, **error(-32600, "Invalid request ID")}
    reply["id"] = request["id"]
    params = request.get("params", {})
    if not isinstance(params, dict):
        return {**reply, **error(-32602, "Invalid params")}
    return {**reply, **respond(memory, request["method"], params)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", required=True, type=Path)
    args = parser.parse_args()
    try:
        memory = Memory(args.root)
    except (OSError, ValueError) as exc:
        parser.error(f"Invalid memory root: {exc}")
    for line in sys.stdin.buffer:
        reply = handle(memory, line)
        if reply is not None:
            print(json.dumps(reply, separators=(",", ":")), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
