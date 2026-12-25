from pathlib import Path

from core.sermon.doctrine_vocabulary import DENOMINATION_PROFILE


def test_sermon_system_alignment():
    models = Path(__file__).resolve().parents[1] / "resources" / "models"
    profiles = [
        (models / f"Modelfile.theology-bot-v{version}").read_text().split('"""')[1]
        for version in (2, 3, 4)
    ]
    assert len(set(profiles)) == 1
    for phrase in (DENOMINATION_PROFILE, "역사적·문법적", "중심 명제", "칭의와 성화",
                   "회중", "지어내지 마세요", "강단", "출처"):
        assert phrase in profiles[0]
