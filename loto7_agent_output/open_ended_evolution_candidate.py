"""AUTO-GENERATED RESEARCH MODEL. NOT PRODUCTION. DO NOT IMPORT IN OOS."""
import json
from open_ended_evolution_agent import inclusion
GENERATION = 327013
GENOME = json.loads('{"alpha":0.95134,"left":{"alpha":0.78511,"left":{"child":{"alpha":0.10189,"left":{"op":"gap","scale":48.9008},"op":"blend","right":{"op":"uniform"}},"exponent":0.47627,"op":"power"},"op":"blend","right":{"op":"gap","scale":2.37083}},"op":"blend","right":{"child":{"child":{"op":"uniform"},"exponent":1.70985,"op":"power"},"exponent":1.8291,"op":"power"}}')
def predict_inclusion_probability(prior_history):
    return inclusion(prior_history, GENOME)
