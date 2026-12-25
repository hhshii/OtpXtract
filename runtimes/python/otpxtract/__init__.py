"""OtpXtract: Ultra-lightweight, zero-dependency, deterministic on-device OTP extraction."""

from .engine import (
    Analysis,
    CandidateAnalysis,
    Escalation,
    ExtractResult,
    Extractor,
    Options,
    Span,
    analyze,
    analyze_html,
    create_extractor,
    extract,
    extract_code,
    extract_html,
)
from .model import OtpModel, load_model

__all__ = [
    "Analysis",
    "CandidateAnalysis",
    "Escalation",
    "ExtractResult",
    "Extractor",
    "Options",
    "OtpModel",
    "Span",
    "analyze",
    "analyze_html",
    "create_extractor",
    "extract",
    "extract_code",
    "extract_html",
    "load_model",
]

__version__ = "0.0.1"
