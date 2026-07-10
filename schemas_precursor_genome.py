#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on March 30, 2026
@author: lauren
Description: Data structures for the Refinement Repository Ledger — v4.
v3: Restructured SampleEntry with synthesis + characterization hierarchy.
    Added WorkflowStep, SynthesisData, OutcomeEntry, XRDCharacterization,
    CharacterizationEntry. AnalysisVerification gains human_quality_score.
    RefinementCase gains flexible qc store. ScanEntry drops qc_notes.
v4: AnalysisVerification gains quality_score_history; human_quality_score
    is now a computed property (mode of history) rather than a stored field.
    ScanEntry gains update_active_case() — quality-score-aware selection.
    SampleEntry gains update_active_scan() and best_refinement property.
    OutcomeEntry gains phases field. outcome moved to XRDCharacterization and
    SampleEntry (removed from CharacterizationEntry).
    SemCharacterization and EdsCharacterization added to CharacterizationEntry.
"""

from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, computed_field, field_validator
from typing import List, Optional, Dict, Any
from enum import Enum

# --- ENUMS ---

class ScanStatus(str, Enum):
    VALID = "valid"
    BAD_MANUAL = "bad_manual"
    BAD_HARDWARE = "bad_hardware"
    FAILED_AUTO = "failed_auto"
    SUPERSEDED = "superseded"

class VerificationMethod(str, Enum):
    MANUAL = "manual"
    AUTOMATED = "automated"
    PENDING = "pending"

# --- REUSABLE AUDIT MODEL ---

class VerificationBase(BaseModel):
    """Combined QC fields used by both Scan and Refinement levels."""
    editor_id: str = "system"

class PrepVerification(VerificationBase):
    is_prep_good: bool = True
    method: VerificationMethod = VerificationMethod.PENDING

class AnalysisVerification(VerificationBase):
    """1=perfect, 2=mostly good, 3=questionable.
    Optional, not required for all projects."""
    is_accepted: bool = False
    method: VerificationMethod = VerificationMethod.MANUAL

    # All quality scores ever assigned — human_quality_score is derived from this
    quality_score_history: List[int] = Field(default_factory=list)

    @computed_field
    @property
    def human_quality_score(self) -> Optional[int]:
        """Mode of quality_score_history; None if no scores recorded."""
        if not self.quality_score_history:
            return None
        from collections import Counter
        return Counter(self.quality_score_history).most_common(1)[0][0]

    def add_quality_score(self, score: int) -> None:
        """Append score to history (1–3 only); human_quality_score updates automatically."""
        if 1 <= score <= 3:
            self.quality_score_history.append(score)

# --- XRD PATTERN REFINEMENT ---

class RefinementCase(BaseModel):
    rank: int
    rwp: float
    phase_weights: Dict[str, float]
    cif_names: List[str] = Field(default_factory=list)
    pkl_path: str = ""
    html_path: str = ""
    image_path: str = ""
    origin: str = "automated"

    # --- ADDITION: Verification for this specific fit ---
    verification: Optional[AnalysisVerification] = None

    @property
    def file_paths(self) -> List[str]:
        return ["pkl_path", "html_path", "image_path"]

class ScanEntry(BaseModel):
    filename: str
    scan_index: int
    temperature: Optional[float] = None
    xrd_settings: Dict[str, Any] = Field(
        default_factory=lambda: {
            "source": "Cu",
            "instrument_profile": "Aeris-fds-Pixcel1d-Medipix3",
            "range_2theta": [10.0, 100.0],
            "scan_time_minutes": 8.0
        }
    )

    # Status & Quality Control
    status: ScanStatus = ScanStatus.VALID
    is_active: bool = True

    # --- ADDITION: Verification for the physical sample/prep ---
    prep_verification: Optional[PrepVerification] = None

    # Analysis History
    automated_attempted: bool = False
    active_case_index: Optional[int] = 0
    refinement_cases: List[RefinementCase] = Field(default_factory=list)

    @property
    def active_case(self) -> Optional[RefinementCase]:
        if self.active_case_index is not None and 0 <= self.active_case_index < len(self.refinement_cases):
            return self.refinement_cases[self.active_case_index]
        return None

    def update_active_case(self) -> None:
        """Update active_case_index to the best refinement case.

        Priority:
          1. Manual case (rank == -1) — always preferred; first one wins if multiple exist.
          2. Among automated cases: better human_quality_score wins (1 > 2 > 3 > None),
             then lower rwp breaks ties.
        """
        if not self.refinement_cases:
            self.active_case_index = None
            return

        manual_indices = [i for i, c in enumerate(self.refinement_cases) if c.rank == -1]
        if manual_indices:
            self.active_case_index = manual_indices[0]
            return

        best_idx = 0
        best = self.refinement_cases[0]
        for i, case in enumerate(self.refinement_cases[1:], 1):
            best_q = best.verification.human_quality_score if best.verification else None
            case_q = case.verification.human_quality_score if case.verification else None
            if case_q is not None and (best_q is None or case_q < best_q):
                best_idx, best = i, case
            elif case_q == best_q and case.rwp < best.rwp:
                best_idx, best = i, case
        self.active_case_index = best_idx

# --- WORKFLOW SPECIFICATION ---

class WorkflowStep(BaseModel):
    """A single step in the standard experimental workflow.
    nominal_parameters mirrors the field names used in SynthesisData
    so the two can be compared directly."""
    step: int
    action: str
    description: str
    nominal_parameters: Dict[str, Any] = Field(default_factory=dict)

class WorkflowSpec(BaseModel):
    """Project-level workflow specification.
    Describes the standard protocol — the reference against which
    individual SampleEntry.synthesis records can be compared.
    Does not store data paths or per-sample values."""
    name: str
    description: Optional[str] = None
    steps: List[WorkflowStep] = Field(default_factory=list)
    notes: Optional[str] = None

# --- SYNTHESIS DATA ---

class SynthesisData(BaseModel):
    """Core experimental synthesis data.
    Not metadata — this is the primary record
    of how the sample was made."""
    heating_temperature: Optional[float] = None
    heating_time: Optional[float] = None
    furnace_name: Optional[str] = None
    temperature_profile: Optional[Dict] = None
    precursor_target_masses: Optional[List[Dict]] = None
    precursor_actual_masses: Optional[List[Dict]] = None
    mass_recovered_mg: Optional[float] = None
    mass_for_xrd_mg: Optional[float] = None
    met_target_mass: Optional[bool] = None
    target_compound: Optional[str] = None
    elements_present: Optional[List[str]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

# --- CHARACTERIZATION HIERARCHY ---

class OutcomeEntry(BaseModel):
    reaction_category: Optional[str] = None
    category_notes: Optional[str] = None
    # Phase composition snapshot from best refinement case
    # [{"name": "Ag2O_224_(icsd_173984)-0", "weight_percent": 45.2}, ...]
    phases: List[Dict[str, Any]] = Field(default_factory=list)
    phases_unavailable_reason: Optional[str] = None

class XRDCharacterization(BaseModel):
    scans: List[ScanEntry] = Field(default_factory=list)
    # XRD-level outcome: phases only. reaction_category and category_notes
    # belong at the sample level and should remain null here.
    outcome: Optional[OutcomeEntry] = None

class SemCharacterization(BaseModel):
    images: List[str] = Field(default_factory=list)
    outcome: Optional[OutcomeEntry] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    preparation_notes: Optional[str] = None

class EdsCharacterization(BaseModel):
    images: List[str] = Field(default_factory=list)
    csv_files: List[str] = Field(default_factory=list)    # quantification tables
    emsa_files: List[str] = Field(default_factory=list)   # raw spectra
    outcome: Optional[OutcomeEntry] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    preparation_notes: Optional[str] = None

class CharacterizationEntry(BaseModel):
    xrd: Optional[XRDCharacterization] = None
    sem: Optional[SemCharacterization] = None
    eds: Optional[EdsCharacterization] = None

# --- PRECURSOR ---

class Precursor(BaseModel):
    """A precursor material used in synthesis.
    Only formula is required — all other fields are
    optional for portability across projects."""
    formula: str
    name: Optional[str] = None
    formula_clean: Optional[str] = None
    cas_number: Optional[str] = None
    melting_point_c: Optional[float] = None
    sa_product_number: Optional[str] = None
    sa_purity: Optional[float] = None
    characterization: Optional[CharacterizationEntry] = None
    preparation_notes: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

# --- PHYSICAL FAILURE ---

class PhysicalFailure(BaseModel):
    """Documents physical/mechanical failure of a sample.
    source: 'manual', 'latex_table', or 'automated'"""
    observation: str
    source: str = "manual"
    timestamp: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

# --- THE PHYSICAL SAMPLE ---

class SampleEntry(BaseModel):
    sample_id: str
    description: Optional[str] = None
    precursors: Optional[List[Precursor]] = None
    target_compound: Optional[str] = None
    target_stoichiometry: Optional[str] = None
    reaction_energy_ev_per_atom: Optional[float] = None
    active_scan_index: Optional[int] = None
    physical_failure: Optional[PhysicalFailure] = None
    synthesis: Optional[SynthesisData] = None
    outcome: Optional[OutcomeEntry] = None  # sample-level outcome (set by categorization)
    characterization: CharacterizationEntry = Field(default_factory=CharacterizationEntry)

    @property
    def best_refinement(self) -> Optional[RefinementCase]:
        """Return the canonical best refinement case for this sample."""
        if self.active_scan_index is None or self.characterization.xrd is None:
            return None
        scans = self.characterization.xrd.scans
        if not (0 <= self.active_scan_index < len(scans)):
            return None
        return scans[self.active_scan_index].active_case

    def populate_outcome_from_best_refinement(self) -> Optional[OutcomeEntry]:
        """Build an OutcomeEntry from the best refinement case's phase data.

        Does not write to self.outcome — caller decides where to store the result.
        Returns None if no best refinement or phase_weights is empty.
        """
        best_case = self.best_refinement
        if not best_case or not best_case.phase_weights:
            return None
        phases = [
            {"name": cif_name, "weight_percent": weight}
            for cif_name, weight in best_case.phase_weights.items()
        ]
        return OutcomeEntry(phases=phases)

    def update_active_scan(self) -> None:
        """Update active_scan_index to the scan with the best overall refinement.

        Each scan's active case is refreshed first via update_active_case().
        Scan comparison uses the same (human_quality_score, rwp) priority as
        update_active_case: better quality wins, then lower rwp breaks ties.
        """
        if self.characterization.xrd is None or not self.characterization.xrd.scans:
            self.active_scan_index = None
            return

        candidates = [
            (i, scan) for i, scan in enumerate(self.characterization.xrd.scans)
            if scan.refinement_cases
        ]
        if not candidates:
            self.active_scan_index = None
            return

        for _, scan in candidates:
            scan.update_active_case()

        best_idx, best_scan = candidates[0]
        best_case = best_scan.active_case

        for scan_idx, scan in candidates[1:]:
            case = scan.active_case
            if case is None:
                continue
            best_is_manual = best_case.rank == -1
            case_is_manual = case.rank == -1
            # Manual beats automated unconditionally
            if case_is_manual and not best_is_manual:
                best_idx, best_scan, best_case = scan_idx, scan, case
            elif best_is_manual and not case_is_manual:
                pass  # keep current best
            else:
                # Both manual or both automated — use quality then rwp
                best_q = best_case.verification.human_quality_score if best_case.verification else None
                case_q = case.verification.human_quality_score if case.verification else None
                if case_q is not None and (best_q is None or case_q < best_q):
                    best_idx, best_scan, best_case = scan_idx, scan, case
                elif case_q == best_q and case.rwp < best_case.rwp:
                    best_idx, best_scan, best_case = scan_idx, scan, case

        self.active_scan_index = best_idx

# --- THE MASTER REPOSITORY LEDGER ---

class ExperimentRepositoryLedger(BaseModel):
    repository_name: str
    sample_dir: Path
    xrd_settings: Dict[str, Any] = Field(
        default_factory=lambda: {
            "source": "Cu",
            "instrument_profile": "Aeris-fds-Pixcel1d-Medipix3",
            "range_2theta": [10.0, 100.0],
            "scan_time_minutes": 8.0
        }
    )
    workflow_spec: Optional[WorkflowSpec] = None
    samples: List[SampleEntry] = Field(default_factory=list)
    model_config = ConfigDict(arbitrary_types_allowed=True)
