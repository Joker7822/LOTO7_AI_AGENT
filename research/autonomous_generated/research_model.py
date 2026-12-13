# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: 8c9cbd09b7602d51321b28265addcf082154d7277deeb4e5f80d1df219ec1b81
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '40ba57d79c21a7e040c3'
SOURCE_STATE_SHA256 = '1f173ff620c9f661c7cb8c96493e76ccaac05aac2205072ee49ba90004e606ab'
DRAW_HISTORY_SHA256 = '8c9cbd09b7602d51321b28265addcf082154d7277deeb4e5f80d1df219ec1b81'
CONFIG = {"blend":0.25,"prior":100,"window":30}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
