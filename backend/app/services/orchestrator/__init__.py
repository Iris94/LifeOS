"""Main-agent orchestration: delegation decisions and pending chat actions.

The name is deliberately neutral (``orchestrator``, not a person's agent
name): this layer routes a Neuro turn, decides which delegated actions
may apply immediately and which wait for the user's confirmation, and
applies confirmed payloads through the domain services. Memory and
briefing stay in ``services/neuro.py``.
"""
