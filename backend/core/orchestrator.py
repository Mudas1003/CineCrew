from langgraph.graph import StateGraph, START, END

from schemas import ProductionState

from agents.screenwriter import screenwriter_agent
from agents.director import director_agent
from agents.cinematographer import cinematographer_agent
from agents.producer import producer_agent


def review_production(state):

    return "finish"


workflow = StateGraph(ProductionState)

workflow.add_node("screenwriter", screenwriter_agent)
workflow.add_node("director", director_agent)
workflow.add_node("cinematographer", cinematographer_agent)
workflow.add_node("producer", producer_agent)

workflow.add_edge(START, "screenwriter")

workflow.add_edge("screenwriter", "director")

workflow.add_edge("director", "cinematographer")

workflow.add_edge("cinematographer", "producer")

workflow.add_conditional_edges(
    "producer",
    review_production,
    {
        "cinematographer": "cinematographer",
        "finish": END
    }
)

production_graph = workflow.compile()