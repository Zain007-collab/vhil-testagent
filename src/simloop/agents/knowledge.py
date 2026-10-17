"""Knowledge Retrieval Agent — stub for Asif's implementation.

Responsibility: retrieve relevant datasheets, peripheral API documentation,
and code examples from a vector store or structured KB, then populate
AgentState.knowledge_context to inform code generation and repair.

TODO (Asif): implement this module in your commits.
"""

from __future__ import annotations

from simloop.state import AgentState


def run(state: AgentState) -> AgentState:
    """Populate state.knowledge_context from external knowledge sources.

    Inputs:  state.task_spec (platform, components, requirements)
    Outputs: state.knowledge_context  (dict with keys: docs, examples, api_refs)
    """
    raise NotImplementedError("KnowledgeAgent not yet implemented — assigned to Asif")
