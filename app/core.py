"""Bridge between the finreport engine and the Streamlit UI.

The UI holds no embedded figures: every number is recomputed from the selected dataset by the engine itself
(pipeline.run, QAEngine, kpi). Switching to another dataset recomputes every screen.

This module is the single import for the screens (import core as C). The code lives in four modules:
  presentation  colours, labels, metric metadata, number formatting
  dataset       find/upload/fingerprint a dataset, run_all, what-if
  decision_log  analyst decisions and unrecognised questions
  variants      rerun the pipeline with edited thresholds or inputs
"""
from __future__ import annotations

from presentation import *  # noqa: F401,F403
from dataset import *  # noqa: F401,F403
from decision_log import *  # noqa: F401,F403
from variants import *  # noqa: F401,F403
from finreport import ask as A  # noqa: F401
from finreport import chatbot as CB  # noqa: F401  (re-export: C.CB.ChatBot)
from finreport import kpi as KP  # noqa: F401
from finreport import metrics as M  # noqa: F401
from finreport import pipeline as P  # noqa: F401
from finreport import qa as QA  # noqa: F401
from finreport import signals as S  # noqa: F401
from presentation import ROOT  # noqa: F401
