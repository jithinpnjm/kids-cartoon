"""StoryForge core: versioned artifacts, approvals, agents and a persistent job queue.

It sits underneath the existing Studio (studio/toonlib.py) and pipeline. The repo layout
(characters/, locations/, episodes/) stays the source of truth for files; the database holds
versions, lineage, approvals, jobs and events. Entry point: `storyforge.studio.Studio`.
"""
__version__ = "0.1.0"
