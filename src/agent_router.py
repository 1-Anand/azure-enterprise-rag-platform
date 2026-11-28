import os
import json
import urllib.request
from datetime import datetime, timezone
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential

try:
    from src.rag_app import hybrid_search
except ImportError:
    from rag_app import hybrid_search

load_dotenv()

AOAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
AOAI_KEY = os.getenv("AZURE_OPENAI_KEY")
CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-5-mini")

# 1. Define Tool Schemas exposed to the LLM Agent
AGENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": "Searches internal company policies and cloud runbooks in Azure AI Search.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for company policies or SOPs."}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_incident_ticket",
            "description": "Creates an engineering incident ticket when a user reports a production outage or failure.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "Short incident title"},
                    "severity": {"type": "string", "enum": ["P1", "P2", "P3"]}
                },
                "required": ["summary", "severity"]
            }
        }
    }
]

def _get_aoai_headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if AOAI_KEY:
        headers["api-key"] = AOAI_KEY
    else:
        token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
        headers["Authorization"] = f"Bearer {token}"
    return headers

def _call_chat_completions(messages: list[dict], use_tools: bool = True) -> dict:
    url = f"{AOAI_ENDPOINT}/openai/deployments/{CHAT_DEPLOYMENT}/chat/completions?api-version=2025-01-01-preview"
    payload = {"messages": messages}
    if use_tools:
        payload["tools"] = AGENT_TOOLS
        payload["tool_choice"] = "auto"

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_get_aoai_headers(),
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))

def execute_tool(name: str, args: dict) -> str:
    """Executes the local or Azure tool selected by the LLM."""
    if name == "search_knowledge_base":
        chunks = hybrid_search(args["query"], top_k=2)
        return json.dumps([{"id": c["id"], "title": c["title"], "content": c["content"]} for c in chunks])
    if name == "create_incident_ticket":
        ticket_id = f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}"
        return json.dumps({
            "ticket_id": ticket_id,
            "status": "OPEN",
            "severity": args["severity"],
            "summary": args["summary"]
        })
    return json.dumps({"error": f"Unknown tool: {name}"})

def run_agent(user_message: str) -> dict:
    messages = [
        {
            "role": "system",
            "content": (
                "You are an Enterprise Platform Operations Agent. "
                "Use search_knowledge_base for policy/budget/SOP questions, and "
                "use create_incident_ticket if the user reports a live production outage. "
                "Always cite source IDs or ticket IDs in your final answer."
            )
        },
        {"role": "user", "content": user_message}
    ]

    # Turn 1: Ask LLM which tool(s) to invoke
    first = _call_chat_completions(messages, use_tools=True)
    assistant_msg = first["choices"][0]["message"]
    tool_calls = assistant_msg.get("tool_calls", [])

    if not tool_calls:
        return {"tools_invoked": [], "answer": assistant_msg.get("content", "")}

    messages.append(assistant_msg)
    invoked = []
    for call in tool_calls:
        fn_name = call["function"]["name"]
        fn_args = json.loads(call["function"]["arguments"])
        tool_output = execute_tool(fn_name, fn_args)
        invoked.append({"tool": fn_name, "arguments": fn_args})
        messages.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "content": tool_output
        })

    # Turn 2: Feed tool outputs back to LLM for the grounded final response
    final = _call_chat_completions(messages, use_tools=False)
    return {
        "tools_invoked": invoked,
        "answer": final["choices"][0]["message"]["content"]
    }

if __name__ == "__main__":
    print("--- AGENT TEST 1 (Should autonomously choose search_knowledge_base) ---")
    print(json.dumps(run_agent("What does our company budget policy say about approvals?"), indent=2))

    print("\n--- AGENT TEST 2 (Should autonomously choose create_incident_ticket) ---")
    print(json.dumps(run_agent("Production payment gateway is returning 502 errors right now! Open a P1 incident."), indent=2))