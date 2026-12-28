"""AUTO-GENERATED RESEARCH MODEL. NOT PRODUCTION. DO NOT IMPORT IN OOS."""
import json
from open_ended_evolution_agent import inclusion
GENERATION = 367541
GENOME = json.loads('{"alpha":0.87746,"left":{"child":{"op":"uniform"},"exponent":0.68165,"op":"power"},"op":"blend","right":{"child":{"child":{"op":"gap","scale":9.19408},"exponent":2.13531,"op":"power"},"exponent":2.06181,"op":"power"}}')
def predict_inclusion_probability(prior_history):
    return inclusion(prior_history, GENOME)
