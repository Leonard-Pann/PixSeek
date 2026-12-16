"""Sweep the initial JXL distance / AVIF quality / HEIF quality."""
EXPERIMENT = "initial_quality"


def variations(config, codec, mode):
    return [(value, {"initial": value}) for value in config["grids"][EXPERIMENT][codec][mode]]


if __name__ == "__main__":
    from suite import main
    raise SystemExit(main([EXPERIMENT]))
