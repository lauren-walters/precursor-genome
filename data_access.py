"""
Shared helper for notebooks that read large binary files under data/
(raw XRD scans, refinement pkls, plots). data/ is archived on Zenodo,
not bundled in the GitHub repository, due to size.
"""

from pathlib import Path

ZENODO_DOI = "https://doi.org/10.5281/zenodo.21285545"  # Live Zenodo deposit (currently restricted access)


def data_missing_message(relative_path) -> str:
    """Human-readable explanation for a data/ file that isn't present locally."""
    return (
        f"⚠️  Not found locally: {relative_path}\n"
        f"    This repository's data/ directory (raw XRD scans, refinement objects,\n"
        f"    and plots) is archived on Zenodo rather than bundled on GitHub, due to size.\n"
        f"    Zenodo archive: {ZENODO_DOI}\n"
        f"    Ledger metadata for this entry (rwp, phase weights, quality score, etc.)\n"
        f"    is unaffected and available above/in the DataFrame."
    )


def data_dir_available(repo_root: Path) -> bool:
    """Quick informational check — does data/xrd/raw_scans exist at all?
    Purely informational; callers should still check individual files themselves."""
    return (Path(repo_root) / "data" / "xrd" / "raw_scans").exists()
