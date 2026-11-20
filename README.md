> تحديث التنفيذ: العمل موزع الآن على شخصين P1/P2. راجع [دليل الشخصين](docs/project/TEAM_WORKFLOW_AR.md). تصنيفات A/B/C/ALL اختصاصات تاريخية؛ التوزيع الحالي في execution_role.


# MenuAR AI

[تنسيق الفريق](https://github.com/Ayham823/MenuAR-AI/issues/1) | [تقسيم العمل](docs/project/TEAM_WORKFLOW_AR.md) | [فهرس المهام](docs/project/TASK_INDEX_AR.md) | [المراحل](https://github.com/Ayham823/MenuAR-AI/milestones)

**AI-Driven Food-to-3D Generation & Augmented Reality**

## Project Overview

MenuAR AI is a research-driven system that transforms a single food image into a 3D model using Artificial Intelligence.

The system allows users to view generated 3D models through a web browser and, on supported devices, in Augmented Reality (AR).

## Project Objectives

1. Generate 3D models from single food images.
2. Fine-tune a pretrained Image-to-3D model for food reconstruction.
3. Develop FAAR (Food-Aware Adaptive 3D Reconstruction).
4. Evaluate and compare reconstruction methods using scientific experiments.
5. Build a web application for image uploading, 3D visualization, and AR viewing.

## Planned Technology Stack

- **AI & Deep Learning:** Python, PyTorch
- **Backend:** FastAPI
- **Frontend:** Next.js, TypeScript
- **Database:** PostgreSQL
- **3D & AR:** GLB, glTF, WebAR
- **DevOps:** Docker, GitHub Actions

## Research Focus

The primary research objective is to evaluate whether FAAR-based adaptive sampling improves food-specific 3D reconstruction compared to standard fine-tuning under comparable experimental conditions.

### Planned Experiments

- **E0:** Pretrained model baseline
- **E1:** Standard fine-tuning
- **E1-F:** FAAR adaptive fine-tuning
- **E2:** Preprocessing and segmentation evaluation
- **E3:** FAAR ablation study

## Project Status

**Current Phase: G0 — Project Initialization**

The project is in its initial development phase.

Model training, feasibility testing, and experimental evaluation have not yet been completed.

## Development Principles

- Documentation First
- Research First
- Reproducibility First
- Evidence First

## Documentation Policy

Every source code file must have a corresponding Markdown documentation file explaining:

- Purpose and responsibilities
- Main functions and components
- Inputs and outputs
- Dependencies
- Execution instructions
- Testing and validation

## Academic Project

Computer Science Graduation Project

**Team:** Three students

**Development Approach:** Built from scratch in a new repository.


## Start working

The existing repository now has local G0 foundation files. Start with the
[Arabic work guide](docs/README.md), [G0 actions](docs/project/G0_START_AR.md)
and [observed environment](docs/evidence/ENVIRONMENT_2026-11-20.md).
The [backlog](docs/project/backlog.csv) preserves the 125 source task IDs and
749 estimated person-hours. No research result or academic approval is implied.

```bash
source .venv/bin/activate
python scripts/check_code_docs.py
python -m unittest discover -s tests/unit -p 'test_check_code_docs.py' -v
python -m pytest -q
```

The initial GitHub workflow runs source-documentation checks and their stdlib
tests without installing model dependencies. The existing CPU PyTorch smoke test
is checked locally. Hosted CI passed for the publication commit; see the
[GitHub evidence](docs/evidence/GITHUB_ORGANIZATION_2026-11-20.md).
Branch protection still needs team review and configuration.
Read [CONTRIBUTING](CONTRIBUTING.md) before making further changes.

[طلب مراجعة التأسيس #127](https://github.com/Ayham823/MenuAR-AI/pull/127) مفتوح لمراجعة الفريق.

[تشغيل مسار الرفع والـWorker التجريبي محليًا](backend/README.md). الناتج مكعب محاكاة ثابت.

تحديث الأطباق: [دليل الدخول والمراجعة والنشر](backend/README.md). الرفع وقراءة المهام الخاصة أصبحا يتطلبان مفتاح مالك؛ لا توجد مفاتيح افتراضية.
