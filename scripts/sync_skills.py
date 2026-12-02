"""Instala as skills de skills-src/ no nível do USUÁRIO (disponíveis em qualquer projeto).

    python scripts/sync_skills.py

Destinos:
  ~/.claude/skills/<nome>/   → Claude Code
  ~/.codex/skills/<nome>/    → Codex
  ~/.agents/skills/<nome>/   → Codex / agentes compatíveis
A skill só age quando o usuário pede explicitamente (ver description no SKILL.md).
Edite sempre skills-src/; os destinos são sobrescritos e {{VENDEDOR_ROOT}} vira o caminho local do repositório. Também remove instalações antigas ("vendedor").
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "skills-src"
HOME = Path.home()
TARGETS = [HOME / ".claude" / "skills", HOME / ".codex" / "skills", HOME / ".agents" / "skills"]
LEGACY = [ROOT / ".claude/skills/vendedor", ROOT / ".agents/skills/vendedor",
          ROOT.parent / ".claude/skills/vendedor", ROOT.parent / ".agents/skills/vendedor"]


def main() -> None:
    for old in LEGACY:
        if old.exists():
            shutil.rmtree(old)
            print(f"removido (legado): {old}")
    for skill in sorted(p for p in SRC.iterdir() if (p / "SKILL.md").exists()):
        for base in TARGETS:
            if not base.parent.exists():
                continue  # ferramenta não instalada nesta máquina
            dest = base / skill.name
            if dest.exists():
                shutil.rmtree(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(skill, dest)
            md = dest / "SKILL.md"  # {{VENDEDOR_ROOT}} → caminho real desta instalação
            md.write_text(md.read_text(encoding="utf-8").replace("{{VENDEDOR_ROOT}}", str(ROOT)), encoding="utf-8")
            print(f"{skill.name} -> {dest}")


if __name__ == "__main__":
    main()
