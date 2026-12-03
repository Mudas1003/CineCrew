import time

from langchain_ollama import ChatOllama

llm = ChatOllama(
    model="qwen2.5:1.5b",
    temperature=0.4,
    num_predict=160,
    num_ctx=2048,
    keep_alive="30m"
)

start = time.perf_counter()

response = llm.invoke(
    "Act as an independent Indian film director. "
    "Suggest a low-budget romantic comedy "
    "short film concept in 80 words."
)

print("\n--- CINECREW RESPONSE ---\n")
print(response.content)

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start:.2f} seconds"
)