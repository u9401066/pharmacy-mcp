"""Audit built release artifacts for packaging hygiene."""

from __future__ import annotations

import argparse
import stat
import sys
import tarfile
import tomllib
import zipfile
from email.parser import Parser
from hashlib import sha256
from pathlib import Path

FORBIDDEN_PARTS = {
    ".cache",
    "worklist.json",
    "local-audit.json",
    "authorized-pages",
    "verified_pages",
    "renal_adjustments.json",
    ".env",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".uv-cache",
    ".venv",
    "__pycache__",
    "dist",
    ".env.local",
    "htmlcov",
    "daily_update.py",
    "his_mock.py",
    "langgraph_prescription",
    "prescription_integration.md",
    "order_result.py",
    "test_prescription.py",
    "daily_update.zip",
    "fetch_data_wcf.py",
    "fetch_data_wcf.zip",
}

FORBIDDEN_PREFIXES = (
    ".asset-aware-mcp/",
    ".claude/",
    ".cline/",
    ".clinerules/",
    ".codex/",
    ".github/",
    "data/.uv-cache/",
    "data/exports/",
    "data/jobs/",
    "data/tables/",
    "scripts/hooks/",
)

REQUIRED_WHEEL_SUFFIXES = (
    "pharmacy_mcp/data/formulas/trusted_pk_ddi.json",
    "pharmacy_mcp/data/formulary.json",
    "pharmacy_mcp/data/tw_profiles.json",
    "pharmacy_mcp/data/tw_azole_history_20261214.json",
    "pharmacy_mcp/data/tw_registration_20261215.json",
    "pharmacy_mcp/data/tw_fields_20261215.json",
    "pharmacy_mcp/data/tw_antibiotic_names.json",
    "pharmacy_mcp/data/tw_antibiotic_names_20261214.json",
    "pharmacy_mcp/data/antibiotic_atc.json",
    "pharmacy_mcp/data/tw_vials.json",
    "pharmacy_mcp/data/tw_tablets_20261214.json",
    "pharmacy_mcp/data/tw_vial_equivalents.json",
    "pharmacy_mcp/data/tw_package_conflicts_20261215.json",
    "pharmacy_mcp/data/ddi_statin_table_20261215.json",
    "pharmacy_mcp/data/tw_antibiotic_followup_20261215.json",
    "pharmacy_mcp/data/tw_vials_panels_20261215.json",
    "pharmacy_mcp/data/tw_vials_hydrate_20261215.json",
    "pharmacy_mcp/data/tw_vials_20261215.json",
    "pharmacy_mcp/data/tw_antibiotic_names_20261215.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214g.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214h.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214i.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214j.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214k.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214l.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214m.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214n.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214o.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214p.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214q.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214r.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214s.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214t.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214u.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214v.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214w.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214x.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214y.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214z.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aa.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ab.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ac.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ad.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ae.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214af.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ag.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ah.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ai.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aj.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ak.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214al.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214am.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214an.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ao.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ap.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aq.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ar.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214as.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214at.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214au.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214av.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214aw.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ax.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ay.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214az.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214ba.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bb.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bc.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bd.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214be.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bf.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bg.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bh.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bi.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bj.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261214bk.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z08-psychomotor.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z09-licorice.json",
    "pharmacy_mcp/data/ddi_batches/20261215-azole-statin.json",
    "pharmacy_mcp/data/ddi_batches/20261231-c10a.json",
    "pharmacy_mcp/data/ddi_batches/20261231-glycemia-base.json",
    "pharmacy_mcp/data/ddi_batches/20261231-glycemia-contrast.json",
    "pharmacy_mcp/data/ddi_batches/20261231-glycemia-review.json",
    "pharmacy_mcp/data/ddi_batches/20261231-pk1.json",
    "pharmacy_mcp/data/ddi_batches/20261231-pk2.json",
    "pharmacy_mcp/data/ddi_batches/20261231-q3.json",
    "pharmacy_mcp/data/ddi_batches/20261231-q3b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r1.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r1b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r2.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r3.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r4.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r5.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r5b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r6.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r7.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r7b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r7c.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r8.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r8b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r9.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r9b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-r9c.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s10.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s10b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s11.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s11b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s11c.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s12.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s13.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s13b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s14.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s14b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s15.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s15b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s16.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s16b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s17.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s17b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s18.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s18b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s19.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s19b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s20.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s20b.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s21.json",
    "pharmacy_mcp/data/ddi_batches/20261231-s21b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s22.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s22b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s23.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s23b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s24.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s24b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s25.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s25b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s26.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s26b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s27.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s27b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s28.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s28b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s29.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s29b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s30.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s30b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s31.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s31b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s32.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s32b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s33.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s33b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s34.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s34b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s35b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s36.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s36b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s37.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s37b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s38.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s38b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s39.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s39b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s41b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s42b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s43b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s44b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s45b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s46b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s47b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s48b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s49b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s50b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s51b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s52b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s53b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s54b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s55b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s57b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s60b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s62b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s66a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s66b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s68b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s70b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s73a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s73b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s75a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s75b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s76a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s76b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s78a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s78b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s80a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s80b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s82b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s84a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s84b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s86a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s86b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s88a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s88aa.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s88b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s90a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s90b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s92b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s94a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s94b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s96b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s98b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-s99b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t01b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t03a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t03b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t05a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t05b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t07a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t07b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t09a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t09b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t11a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t11b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t13a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t13b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t15a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t15b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t17a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t17b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t19a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t19b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t21b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t22a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t22b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t24a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t24b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t26a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t26ab.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t26b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t28a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t28ab.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t28b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t35a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t35ab.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t35b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t37b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t40b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t41a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t41b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t42a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t42ab.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t42b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t46a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t46b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t49b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t51a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t51ab.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t51b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t52b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t55b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t60a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t60b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t63b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t66b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t71a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t71ab.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t71b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t74b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t76b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t78a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t78b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t82b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t84b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t85b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t88b.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t89a.json",
    "pharmacy_mcp/data/ddi_batches/20270101-t89b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-t91b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-t95b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-t97b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-t99b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u02a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u02b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u06b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u08b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u14a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u14b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u15a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u15b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u17a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u17b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u19b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u21b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u23b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u24a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u24b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u26b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u28b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u30b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u31b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u33b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u35b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u37b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u41b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u43b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u45b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u49b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u51b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u53b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u56a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u56b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u63b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u66b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u71a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u71b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u75a.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u75b.json",
    "pharmacy_mcp/data/ddi_batches/20270102-u84b.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z07-formulation.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z06-tramadol.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z04-kinetics.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z05-cocktail.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z03-probes.json",
    "pharmacy_mcp/data/tw_profile_repeats_20261214.json",
    "pharmacy_mcp/data/tw_profile_repeats_20261214b.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214v.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214w.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214x.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214y.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214z.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214aa.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214b.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214c.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214d.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214e.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214f.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214g.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214h.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214i.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214j.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214k.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214l.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214m.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214n.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214o.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214p.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214q.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214r.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214s.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214t.json",
    "pharmacy_mcp/data/tw_profile_formulations_20261214u.json",
    "pharmacy_mcp/data/tw_profile_mechanisms_20261213.json",
    "pharmacy_mcp/data/ddi_evidence.json",
    "pharmacy_mcp/data/ddi_case_reports.json",
    "pharmacy_mcp/data/ddi_posted.json",
    "pharmacy_mcp/data/ddi_exposure_20270102.json",
    "pharmacy_mcp/data/ddi_deposit_20270102.json",
    "pharmacy_mcp/data/ddi_publisher_20270102.json",
    "pharmacy_mcp/data/ddi_overlap_20270102.json",
    "pharmacy_mcp/data/ddi_jstage_20270102.json",
    "pharmacy_mcp/data/ddi_registry.json",
    "pharmacy_mcp/data/ddi_scope.json",
    "pharmacy_mcp/data/ddi_batches/20261214-warfarin-inr.json",
    "pharmacy_mcp/data/ddi_batches/20261214-warfarin-trials.json",
    "pharmacy_mcp/data/ddi_batches/20261214-xanthine-arms.json",
    "pharmacy_mcp/data/ddi_batches/20261214-xanthine-trials.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z01-ablation.json",
    "pharmacy_mcp/data/ddi_batches/20261214-z02-ufh.json",
    "pharmacy_mcp/data/ddi_roles.json",
    "pharmacy_mcp/data/ddi_comparisons.json",
    "pharmacy_mcp/data/ddi_regulatory.json",
    "pharmacy_mcp/data/ddi_aciphex.json",
    "pharmacy_mcp/data/ddi_regulatory_20261214.json",
    "pharmacy_mcp/data/ddi_regulatory_20270101.json",
    "pharmacy_mcp/data/ddi_regulatory_20270101_wakix.json",
    "pharmacy_mcp/data/ddi_pk_tables.json",
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_NAME = "pharmacy-mcp"
ARTIFACT_STEM = "pharmacy_mcp"


def _verify_data(files: dict[str, bytes], root: Path) -> list[str]:
    """Compare package data against the staged checkout, including every addendum."""
    expected = {
        path.relative_to(root).as_posix(): path
        for path in (root / "pharmacy_mcp/data").rglob("*.json")
        if path != root / "pharmacy_mcp/data/renal_adjustments.json"
    }
    errors = []
    for name in sorted(expected.keys() | files.keys()):
        if (
            name not in files
            or name not in expected
            or sha256(files[name]).digest()
            != sha256(expected[name].read_bytes()).digest()
        ):
            errors.append(f"Package data mismatch: {name}")
    return errors


def _dependency(message):
    return [
        line
        for line in message.get_all("Requires-Dist", [])
        if line.lower().replace("_", "-").startswith("pharmacy-mcp-evidence")
    ]


def _check_pair(metadata, names, version, errors):
    if metadata.get("evidence_pins") != [f"pharmacy-mcp-evidence=={version}"]:
        errors.append("Missing or ambiguous evidence dependency")
    if any("pharmacy_mcp/data/" in n or "pharmacy_mcp_evidence/" in n for n in names):
        errors.append("Mixed evidence and application artifacts")


def _check_evidence(source, wheel, codec, errors):
    version = codec["EVIDENCE_VERSION"]
    stem = "pharmacy_mcp_evidence-" + version
    bundle = "pharmacy_mcp_evidence/" + codec["ARCHIVE"]
    info = stem + ".dist-info/"
    allowed = {bundle, info + "METADATA", info + "WHEEL", info + "RECORD"}
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if sorted(names) != sorted(allowed) or any(
            stat.S_ISLNK(entry.external_attr >> 16)
            or entry.file_size > codec["MAX_BYTES"]
            for entry in archive.infolist()
        ):
            raise ValueError("Invalid data wheel members")
        packed = archive.read(bundle)
        metadata = _read_wheel_metadata(archive, names)
    prefix = stem + "/"
    allowed = {
        prefix + n
        for n in (bundle, "PKG-INFO", "README.md", "hatch_build.py", "pyproject.toml")
    }
    with tarfile.open(source) as tar:
        names = tar.getnames()
        if sorted(names) != sorted(allowed) or any(
            not entry.isfile() or entry.size > codec["MAX_BYTES"]
            for entry in tar.getmembers()
        ):
            raise ValueError("Invalid data sdist members")
        for filename in ("README.md", "hatch_build.py", "pyproject.toml"):
            if (
                tar.extractfile(prefix + filename).read()
                != (PROJECT_ROOT / "evidence" / filename).read_bytes()
            ):
                errors.append("Changed data source: " + filename)
        if packed != tar.extractfile(prefix + bundle).read():
            errors.append("Wheel and sdist evidence archives differ")
        source_metadata = _read_sdist_metadata(tar, names)
    for record in (metadata, source_metadata):
        if (
            record.get("Name") != "pharmacy-mcp-evidence"
            or record.get("Version") != version
            or "Requires-Dist" in record
        ):
            errors.append("Invalid evidence package metadata")
    logical = {
        "pharmacy_mcp/data/" + name: body
        for name, body in codec["verify_payload"](version, packed).items()
    }
    errors.extend(_verify_data(logical, PROJECT_ROOT / "src"))
    return logical


def main() -> int:
    """Run the artifact audit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist_dir", type=Path, nargs="?", default=Path("dist"))
    parser.add_argument("--max-sdist-bytes", type=int, default=1_000_000)
    parser.add_argument("--max-wheel-bytes", type=int, default=500_000)
    args = parser.parse_args()

    from tw_gap_history import (
        COMPRESSED,
        LEDGER_ARCHIVE,
        LEDGERS,
        REPORTS,
        ledger_bytes,
        unpack_history,
        unpack_ledgers,
        verify,
    )

    expected_version = _expected_project_version()
    dist_dir = args.dist_dir
    errors: list[str] = []

    import runpy

    codec = runpy.run_path(
        str(
            PROJECT_ROOT
            / "src/pharmacy_mcp/infrastructure/storage/tw_profile_archive.py"
        )
    )
    version = codec["EVIDENCE_VERSION"]
    stems = (f"{ARTIFACT_STEM}-{expected_version}", f"pharmacy_mcp_evidence-{version}")
    sdists = [dist_dir / (stem + ".tar.gz") for stem in stems]
    wheels = [dist_dir / (stem + "-py3-none-any.whl") for stem in stems]
    if set(dist_dir.glob("*.tar.gz")) != set(sdists) or set(
        dist_dir.glob("*.whl")
    ) != set(wheels):
        print(
            "Expected exactly the pinned application and evidence pairs",
            file=sys.stderr,
        )
        return 1
    if any(p.stat().st_size > args.max_sdist_bytes for p in sdists) or any(
        p.stat().st_size > args.max_wheel_bytes for p in wheels
    ):
        print("Oversized release artifact", file=sys.stderr)
        return 1
    logical = _check_evidence(sdists[1], wheels[1], codec, errors)
    sdist, wheel = sdists[0], wheels[0]
    with tarfile.open(sdist) as archive:
        names = archive.getnames()
        metadata = _read_sdist_metadata(archive, names)
        audits = f"{ARTIFACT_STEM}-{expected_version}/docs/architecture/audits/"
        for file in (
            "tw-20261214-cases-delta-r12-v94.json",
            "tw-20261214-endpoints-r12-v94.json",
            "tw-20261215-vial-selection.json",
            "tw-antibiotics-r12-v4.json",
            "tw-vials-r12-v4.json",
            "tw-vials-r12-v5.json",
            "tw-antibiotics-r12-v5.json",
            "tw-antibiotic-followup-r12.json",
            "tw-profile-followup-r12.json",
            "tw-profile-materials-r12.json",
        ):
            if (
                names.count(audits + file) != 1
                or not (stream := archive.extractfile(audits + file))
                or stream.read()
                != (PROJECT_ROOT / "docs/architecture/audits" / file).read_bytes()
            ):
                errors.append(f"Missing or changed audit baseline: {file}")
        # The private worklist must be reproducible without shipping it.
        for file in (
            "curation.py",
            "ddi_ablation_replay.py",
            "ddi_ufh_replay.py",
            "ddi_statin_replay.py",
            "tw_antibiotic_handoff.py",
            "tw_antibiotic_followup.py",
            "tw_antibiotic_replay.py",
            "tw_tablets_replay.py",
            "tw_vial_replay.py",
            "tw_small_products.py",
            "tw_insert_history.py",
            "tw_leads.py",
            "ddi_label_history.py",
            "tw_azole_history.py",
            "tw_gap_history.py",
            "tw_completeness.py",
            "tw_profile_gaps.py",
            "tw_profile_followup.py",
            "tw_profile_materials.py",
            "tw_profile_replay.py",
            "tw_profile_verify.py",
            "tw_profile_precautions.py",
            "tw_prescription_tables.py",
            "tw_source_dates.py",
            "tw_field_replay.py",
            "tw_registration.py",
            "tw_refresh.py",
            "tw_target_diff.py",
            "tw_endpoint_replay.py",
            "tw_probe_replay.py",
        ):
            path = f"{ARTIFACT_STEM}-{expected_version}/scripts/{file}"
            expected = (PROJECT_ROOT / "scripts" / file).read_bytes()
            if (
                names.count(path) != 1
                or not (script := archive.getmember(path)).isfile()
                or script.size != len(expected)
                or not (source := archive.extractfile(script))
                or source.read() != expected
            ):
                errors.append(f"Missing or changed reconciliation script: {file}")
        ledgers = audits + LEDGER_ARCHIVE
        if names.count(ledgers) != 1 or any(audits + n in names for n in LEDGERS):
            errors.append("Missing or redundant formulation ledgers")
        else:
            member = archive.getmember(ledgers)
            if (
                not member.isfile()
                or not (stream := archive.extractfile(member))
                or unpack_ledgers(stream.read())
                != ledger_bytes(PROJECT_ROOT / "docs/architecture/audits")
            ):
                errors.append("Invalid formulation ledgers")
        histories = [n for n in names if n.startswith(audits + "tw-gap-history-")]
        if histories != [audits + COMPRESSED] or any(
            audits + n in names for n in REPORTS
        ):
            errors.append("Missing or redundant gap history")
        else:
            archived = archive.getmember(audits + COMPRESSED)
            if not archived.isfile() or not (stream := archive.extractfile(archived)):
                errors.append("Invalid history member")
            else:
                verify(
                    unpack_history(stream.read()),
                    PROJECT_ROOT / "docs/architecture/audits",
                )
        _check_pair(metadata, names, version, errors)
    errors.extend(_forbidden_name_errors(sdist.name, names, strip_root=True))
    errors.extend(_metadata_errors(sdist.name, metadata, expected_version))

    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        metadata = _read_wheel_metadata(archive, names)
        # A stale provider can change the frozen material payload even if the data match.
        for module in (
            "pharmacy_mcp/domain/models/tw_profile.py",
            "pharmacy_mcp/domain/models/tw_profile_followup.py",
            "pharmacy_mcp/infrastructure/providers/tw_profile.py",
        ):
            if (
                names.count(module) != 1
                or archive.read(module) != (PROJECT_ROOT / "src" / module).read_bytes()
            ):
                errors.append(f"Missing or changed profile module: {module}")
        _check_pair(metadata, names, version, errors)
    errors.extend(_forbidden_name_errors(wheel.name, names, strip_root=False))
    errors.extend(_metadata_errors(wheel.name, metadata, expected_version))
    batch_dir = PROJECT_ROOT / "src/pharmacy_mcp/data/ddi_batches"
    batches = [
        p.relative_to(PROJECT_ROOT / "src").as_posix() for p in batch_dir.glob("*.json")
    ]
    if not batches:
        errors.append("Missing DDI evidence batches")
    for suffix in (*REQUIRED_WHEEL_SUFFIXES, *batches):
        if suffix not in logical and suffix not in names:
            errors.append(f"wheel missing required package data: {suffix}")

    if errors:
        for error in errors:
            print(f"artifact audit error: {error}", file=sys.stderr)
        return 1

    print("Release artifact audit passed")
    for artifact, limit in [
        (sdists[0], args.max_sdist_bytes),
        (wheels[0], args.max_wheel_bytes),
        (sdists[1], args.max_sdist_bytes),
        (wheels[1], args.max_wheel_bytes),
    ]:
        size = artifact.stat().st_size
        print(f"{artifact.name} {size}/{limit} bytes ({limit - size} available)")
    print(
        "Combined bytes (wheels, sdists)",
        sum(w.stat().st_size for w in wheels),
        sum(p.stat().st_size for p in sdists),
    )
    return 0


def _expected_project_version() -> str:
    """Read the package version from pyproject.toml."""
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
        data = tomllib.load(file)
    return str(data["project"]["version"])


def _read_sdist_metadata(
    archive: tarfile.TarFile,
    names: list[str],
) -> dict[str, str | list[str]]:
    """Read package metadata from an sdist PKG-INFO file."""
    candidates = [name for name in names if name.endswith("/PKG-INFO")]
    if len(candidates) != 1:
        return {}
    member = archive.extractfile(candidates[0])
    if member is None:
        return {}
    message = Parser().parsestr(member.read().decode("utf-8"))
    return {**dict(message.items()), "evidence_pins": _dependency(message)}


def _read_wheel_metadata(
    archive: zipfile.ZipFile,
    names: list[str],
) -> dict[str, str | list[str]]:
    """Read package metadata from a wheel METADATA file."""
    candidates = [name for name in names if name.endswith(".dist-info/METADATA")]
    if len(candidates) != 1:
        return {}
    message = Parser().parsestr(archive.read(candidates[0]).decode("utf-8"))
    return {**dict(message.items()), "evidence_pins": _dependency(message)}


def _metadata_errors(
    artifact_name: str,
    metadata: dict[str, str | list[str]],
    expected_version: str,
) -> list[str]:
    """Return package name/version metadata findings."""
    errors: list[str] = []
    if not metadata:
        return [f"{artifact_name} missing package metadata"]
    if metadata.get("Name") != PROJECT_NAME:
        errors.append(f"{artifact_name} metadata name mismatch: {metadata.get('Name')}")
    if metadata.get("Version") != expected_version:
        errors.append(
            f"{artifact_name} metadata version mismatch: "
            f"{metadata.get('Version')} != {expected_version}"
        )
    return errors


def _forbidden_name_errors(
    artifact_name: str,
    names: list[str],
    *,
    strip_root: bool,
) -> list[str]:
    """Return forbidden path findings for an archive."""
    errors: list[str] = []
    for name in names:
        normalized = name.replace("\\", "/")
        if strip_root and "/" in normalized:
            normalized = normalized.split("/", 1)[1]
        parts = set(normalized.split("/"))
        if {
            part.lower() for part in parts
        } & FORBIDDEN_PARTS or normalized.lower().endswith(
            (".db", ".sqlite", ".sqlite3", ".pdf", ".jsonl")
        ):
            errors.append(f"{artifact_name} contains forbidden path: {name}")
            continue
        if normalized.removeprefix("src/") in {
            "pharmacy_mcp/application/services/prescription.py",
            "pharmacy_mcp/domain/entities/order.py",
        }:
            errors.append(f"{artifact_name} contains retired order module: {name}")
        if normalized.startswith(FORBIDDEN_PREFIXES):
            errors.append(f"{artifact_name} contains non-runtime asset: {name}")
    return errors


if __name__ == "__main__":
    raise SystemExit(main())
