"""tagpipe — local music library retag & rename pipeline.

Implements TAGGING_PLAN.md as runnable stages:

    audit -> backup -> verify -> plan -> art -> lyrics -> retag -> check

Artifacts live in <folder>/_pipeline/ ; quarantined files in <folder>/_Unverified/.
"""

__version__ = "0.1.0"
