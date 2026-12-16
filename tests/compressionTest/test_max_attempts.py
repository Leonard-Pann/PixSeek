"""Sweep the maximum number of complete parameter evaluations."""
EXPERIMENT = "max_attempts"


def variations(config, codec, mode):
    return [(value, {"max_attempts": value}) for value in config["grids"][EXPERIMENT]]


if __name__ == "__main__":
    from suite import main
    raise SystemExit(main([EXPERIMENT]))
