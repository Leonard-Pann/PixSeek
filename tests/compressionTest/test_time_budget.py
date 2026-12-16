"""Sweep the soft per-image budget; all timed stages are executed afresh."""
EXPERIMENT = "time_budget"


def variations(config, codec, mode):
    return [(value, {"budget_seconds": value}) for value in config["grids"][EXPERIMENT]]


if __name__ == "__main__":
    from suite import main
    raise SystemExit(main([EXPERIMENT]))
