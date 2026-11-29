from core.llm import get_client

llm = get_client()
r = llm.complete(
    "Tu es un assistant concis.",
    [{"role": "user", "content": "Explique en une phrase ce qu'est un JOIN en SQL."}],
)
print(r.text)
print(f"({r.model}, {r.latency_s:.2f}s)")