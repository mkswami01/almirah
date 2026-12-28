"""What every graph here is made with: LangGraph, kept on this computer, with each node recorded.

LangGraph brings along LangSmith, a cloud service that can record everything an agent reads and
writes. It is switched off here, before LangGraph is loaded, whatever this computer's settings
say. The steps go to the encrypted Activity page instead (activity.py). No progress is saved to disk."""
import os

for _name in [n for n in os.environ if n.startswith(("LANGSMITH_", "LANGCHAIN_", "LANGGRAPH_"))]:
    del os.environ[_name]
os.environ["LANGSMITH_TRACING"] = os.environ["LANGCHAIN_TRACING_V2"] = "false"

from langgraph.graph import END, START, StateGraph  # noqa: E402
from langsmith import tracing_context  # noqa: E402

from activity import step  # noqa: E402

__all__ = ["END", "START", "Graph"]


class Graph:
    """A StateGraph whose nodes are recorded one by one."""

    def __init__(self, state: type):
        self.graph, self.steps, self.parts = StateGraph(state), [], []

    def node(self, name: str, f) -> None:
        def run(s):
            with step(name):
                return f(s)
        self.steps.append(name)
        self.graph.add_node(name, run)

    def part(self, name: str, f) -> None:
        """A node that runs another of these graphs, which records its own steps."""
        self.parts.append(name)
        self.graph.add_node(name, f)

    def then(self, name: str, *to: str) -> None:
        """Where a node may lead. With more than one, it says which in "next"."""
        if len(to) == 1:
            self.graph.add_edge(name, to[0])
        else:
            self.graph.add_conditional_edges(name, lambda s: s["next"], list(to))

    def ready(self):
        """A function that runs it: the state to start with in, the state at the end out."""
        self.compiled = self.graph.compile()

        def run(**state) -> dict:
            with tracing_context(enabled=False):
                return self.compiled.invoke(state)
        return run
