"""Matched candidate budgets and selection checkpoints for three optimizers."""

from math import ceil
from random import Random
from statistics import median, quantiles

from .policies import GENE_MAX, GENE_MIN, GENES, active_genes, project_genome


OPTIMIZERS = ("ga", "random", "local")


def clamp(value):
    return min(GENE_MAX, max(GENE_MIN, value))


def new_genome(rng, mode):
    values = [0.0] * len(GENES)
    for index in active_genes(mode):
        values[index] = rng.uniform(GENE_MIN, GENE_MAX)
    return project_genome(values, mode)


def genetic_candidate(population, rng, mode):
    def tournament():
        return min(rng.sample(population, min(len(population), 3)), key=lambda row: row["fitness"])["genome"]

    left, right = tournament(), tournament()
    values = list(left)
    indices = active_genes(mode)
    mutate = rng.choice(indices)
    for index in indices:
        proportion = rng.random()
        value = proportion * left[index] + (1 - proportion) * right[index]
        if index == mutate or rng.random() < 0.15:
            value += rng.gauss(0, 0.5)
        values[index] = clamp(value)
    return project_genome(values, mode)


def search(method, mode, seed, evaluations, evaluate, select, target=None):
    if method not in OPTIMIZERS or evaluations < 5:
        raise ValueError("choose ga, random, or local and use at least five candidate evaluations")
    initial_rng = Random(f"initial/{seed}")
    initial = [new_genome(initial_rng, mode) for _ in range(4)]
    rng = Random(f"{method}/{seed}")
    indices = active_genes(mode)
    checkpoints = {ceil(evaluations * fraction / 4) for fraction in range(1, 5)}
    rows, selection, population = [], [], []
    incumbent, direction, coordinate, step = None, 1, 0, 1.0
    first_hit = None
    cumulative_cost = cumulative_calls = cumulative_unknown = 0

    for number in range(1, evaluations + 1):
        if number <= len(initial):
            genome = initial[number - 1]
        elif method == "random":
            genome = new_genome(rng, mode)
        elif method == "ga":
            genome = genetic_candidate(population, rng, mode)
        else:
            genome = list(incumbent["genome"])
            index = indices[coordinate]
            proposed = genome[index] + direction * step
            # Reflect boundary steps so a perturbation always changes the coordinate.
            genome[index] = (clamp(proposed) if GENE_MIN <= proposed <= GENE_MAX
                             else clamp(genome[index] - direction * step))
            genome = project_genome(genome, mode)

        panel = evaluate(genome, number)
        row = {"evaluation": number, "genome": genome, **panel}
        cumulative_cost += panel["usage"]["known_cost"]
        cumulative_calls += panel["usage"]["calls"]
        cumulative_unknown += panel["usage"]["unreported_cost_calls"]
        improved = incumbent is None or row["fitness"] < incumbent["fitness"]
        if improved:
            incumbent = row
        if number > len(initial) and method == "local":
            if direction == -1 or improved:
                coordinate = (coordinate + 1) % len(indices)
                step = step / 2 if coordinate == 0 and step > 0.125 else step
                direction = 1
            else:
                direction = -1
        if method == "ga":
            population = sorted([*population, row], key=lambda item: item["fitness"])[:4]

        row.update(best_evaluation=incumbent["evaluation"], best_fitness=incumbent["fitness"],
                   cumulative_calls=cumulative_calls, cumulative_known_cost=cumulative_cost,
                   cumulative_unreported_cost_calls=cumulative_unknown)
        rows.append(row)
        if target is not None and first_hit is None and incumbent["fitness"] <= target:
            first_hit = {"evaluation": number, "calls": cumulative_calls, "known_cost": cumulative_cost,
                         "unreported_cost_calls": cumulative_unknown}
        if number in checkpoints:
            selection.append({"checkpoint": number, "source_evaluation": incumbent["evaluation"],
                              "genome": incumbent["genome"], **select(incumbent["genome"], number)})

    chosen = min(selection, key=lambda row: (row["fitness"], row["checkpoint"]))
    return {"optimizer": method, "mode": mode, "seed": seed, "evaluations": rows,
            "selection": selection, "chosen": chosen, "target_hit": first_hit}


def summarize_search(runs, target):
    summary = {}
    for method in OPTIMIZERS:
        matched = [run for run in runs if run["optimizer"] == method and run["mode"] == "evolved"]
        if not matched:
            continue
        points = []
        for index, selected in enumerate(matched[0]["selection"]):
            checkpoint = selected["checkpoint"]
            rows = [run["evaluations"][checkpoint - 1] for run in matched]
            selection_rows = [run["selection"][index] for run in matched]
            selection_spend = [run["selection"][:index + 1] for run in matched]
            values = [row["best_fitness"] for row in rows]
            quartiles = quantiles(values, n=4, method="inclusive") if len(values) > 1 else values * 3
            points.append({"evaluations": checkpoint, "median_fitness": median(values),
                           "fitness_iqr": [quartiles[0], quartiles[2]],
                           "median_calls": median(row["cumulative_calls"] for row in rows),
                           "median_known_cost": median(row["cumulative_known_cost"] for row in rows),
                           "median_unreported_cost_calls": median(row["cumulative_unreported_cost_calls"]
                                                                  for row in rows),
                           "median_total_known_cost": median(
                               row["cumulative_known_cost"]
                               + sum(panel["usage"]["known_cost"] for panel in selection_panels)
                               for row, selection_panels in zip(rows, selection_spend)
                           ),
                           "median_total_unreported_cost_calls": median(
                               row["cumulative_unreported_cost_calls"]
                               + sum(panel["usage"]["unreported_cost_calls"] for panel in selection_panels)
                               for row, selection_panels in zip(rows, selection_spend)
                           ),
                           "median_selection_fitness": median(row["fitness"] for row in selection_rows)})
        hits = [run["target_hit"] for run in matched if run["target_hit"] is not None]
        summary[method] = {"search_seeds": len(matched), "checkpoints": points, "target": target,
                           "fraction_hitting_target": len(hits) / len(matched) if target is not None else None,
                           "target_hits": hits}
    return summary
