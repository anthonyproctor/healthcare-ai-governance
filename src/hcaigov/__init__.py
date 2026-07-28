"""hcaigov: healthcare AI governance triage.

Deterministic rules in frameworks/*.yaml decide; nothing else does.
"""
from .frameworks import load_frameworks, Framework, Rule, evaluate
from .assess import UseCase, Assessment, assess
from .dossier import render

__all__ = [
    "load_frameworks", "Framework", "Rule", "evaluate",
    "UseCase", "Assessment", "assess", "render",
]
__version__ = "0.1.0"
