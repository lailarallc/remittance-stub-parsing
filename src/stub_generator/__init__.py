"""Synthetic remittance stub generators for four retailer formats."""

from pathlib import Path

from .costco import CostcoStubGenerator
from .keHE import KeheStubGenerator
from .unfi import UnfiStubGenerator
from .walmart import WalmartStubGenerator


def generate_all_stubs(output_dir: Path) -> list[Path]:
    """Run all four retailer generators and return all output file paths."""
    output_dir.mkdir(parents=True, exist_ok=True)
    all_paths = []

    generators = [
        WalmartStubGenerator(),
        CostcoStubGenerator(),
        UnfiStubGenerator(),
        KeheStubGenerator(),
    ]

    for generator in generators:
        paths = generator.generate(output_dir)
        all_paths.extend(paths)

    return all_paths


def generate_stubs_with_truth(output_dir: Path) -> dict[str, "RemittanceStub"]:
    """Write the same seeded demo stubs and return the record each one was made
    from, keyed by file name. Field scoring uses these as the correct answers."""
    output_dir.mkdir(parents=True, exist_ok=True)
    truth = {}
    for generator in (
        WalmartStubGenerator(),
        CostcoStubGenerator(),
        UnfiStubGenerator(),
        KeheStubGenerator(),
    ):
        generator.generate(output_dir)
        truth.update(generator.truth)
    return truth
