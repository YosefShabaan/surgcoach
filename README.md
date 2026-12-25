# SurgCoach

SurgCoach helps a person review moments in a recorded laparoscopic cholecystectomy (gallbladder removal). It works on recorded video at normal speed and uses only what was already shown. It is a graduation project, not a clinical tool.

This repository holds the data engineering. The data for four tasks is finished. Scripts and AI agents checked it, and a person has not repeated that yet. **No model has been trained yet.** [Status](docs/PROJECT_STATUS.md)

"Ready" is about the data. The start of a training run needs the project lead.

| Task | You predict | Data |
| --- | --- | --- |
| `phase` | One of 7 phases | Ready |
| `tools` | Which of 7 tools are visible | Ready |
| `action` | One of 7 actions | Ready |
| `triplets` | Which of 100 instrument, verb and target sets | Ready. Many rare classes |
| Two Structures | Grade 0, 1 or 2 | Waits for a [decision](docs/DECISIONS.md#s53-two-structures-weak-labels) |

## Quick start

You need Python 3.10 or newer, about 6 GB of free disk and access to the private folder `surgcoach-model-data-1.0`. Ask SW1 for it.

**In Colab** · Open `notebooks/use_data_release.ipynb` and run it from top to bottom.

**On your machine**

```sh
git clone https://github.com/YosefShabaan/surgcoach && cd surgcoach
git fetch -q origin d80e4490fa86d1e1ddaf370b2bf9c35f79df096c && git checkout -q FETCH_HEAD   # the tested revision
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[data]"
python -m surgcoach.data.model_data <private folder> <fast local folder>
```

The last command copies the data, compares every file with the list in this repository and unpacks the images. It stops if a file is missing, changed or does not belong there. It is safe to run again.

With `--tasks tools` it copies and checks one task, and it says what it left unchecked. Add `--full` to check every byte of the package and of your folder. While you train, the loader compares each image with its digest when it reads it.

```py
from torch.utils.data import DataLoader
from surgcoach.data.model_data import open_task

train = open_task("<fast local folder>", "tools", "train")   # or "phase", "action", "triplets", and "val"
batch = next(iter(DataLoader(train, batch_size=16, shuffle=True, num_workers=0)))
print(batch["image"].shape, batch["target"].shape)           # [16, 8, 3, 256, 256] [16, 7]
```

For real runs set `num_workers` to 2 or more. In a script on Windows or macOS, put the code under `if __name__ == "__main__":` then.

| In a batch of B | Shape | Meaning |
| --- | --- | --- |
| `image` | B × 8 × 3 × 256 × 256 | Eight images, one per second, from 0 to 1. The last one is the labelled second |
| `history_mask` | B × 8 | False where a past image does not exist. Ignore that slot |
| `target` | B, or B × 7 for tools, B × 100 for triplets | Class number, or 0 and 1 for each class |
| `video_id`, `timestamp_sec` | B | Recording and second. Report scores per recording |

Before your first run, read [the data release](docs/DATA_RELEASE.md): class support, scores to beat, licence and limits. The test recordings are not in the folder, on purpose.

## Where things are

| Folder | Content |
| --- | --- |
| `src/surgcoach/data/` | The V1 and V2 data: loader, checks, split and label rules |
| `src/surgcoach/research/` | Tools for later work, such as questions and masks. The release does not use them |
| `scripts/` | Programs of the data team: build, check and package. `scripts/audits/` holds measurements behind the reports |
| `notebooks/` | One to use the data, two to rebuild it |
| `manifests/` | The frozen split, summaries and digests of each release. No data |
| `configs/` | Digests for the independent repeat (S51) and image statistics |
| `tests/` | All tests. They use made-up data and need no access |
| `docs/` | Pages below. `docs/archive/` is history |

| Page | For |
| --- | --- |
| [Project status](docs/PROJECT_STATUS.md) | What is done, blocked and next |
| [Data release](docs/DATA_RELEASE.md) | Using the data |
| [Data quality](docs/DATA_QUALITY.md) | Image and label quality, and the rules for using them |
| [Decisions](docs/DECISIONS.md) | Open decisions and the log |
| [Architecture](docs/ARCHITECTURE.md) | The product and the planned models |
| [V1 contract](docs/DATA_CONTRACT_v1.md) · [V2 contract](docs/DATA_CONTRACT_v2.md) · [Sources](docs/datasets/DATA_INTEGRATION.md) | How each file is built |
| [Task register](docs/DATA_PLAN.md) | The 32 issues |

## Change the code

```sh
pip install -e ".[data,build,dev]"
python -m pytest
```

Then read [CONTRIBUTING](CONTRIBUTING.md). AI agents start from [AGENTS](AGENTS.md).
