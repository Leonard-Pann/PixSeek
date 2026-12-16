"""Sweep the JXL multiplicative step and AVIF/HEIF additive step."""
EXPERIMENT = "optimization_step"


def variations(config, codec, mode):
    return [(value, {"step": value}) for value in config["grids"][EXPERIMENT][codec]]


if __name__ == "__main__":
    from suite import main
    raise SystemExit(main([EXPERIMENT]))
