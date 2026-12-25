# SurgCoach model data 1.0

Training and validation data for four tasks: phase, tools, action and triplets. No test recording is included.

## Use it

1. Clone https://github.com/YosefShabaan/surgcoach and run `pip install -e ".[data]"`.
2. Copy and check the data on a fast local disk. Do not train from a mounted drive.

```sh
python -m surgcoach.data.model_data <this folder> <local folder>
```

3. Open a task.

```py
from torch.utils.data import DataLoader
from surgcoach.data.model_data import open_task

train = open_task("<local folder>", "tools", "train")
batch = next(iter(DataLoader(train, batch_size=16, shuffle=True, num_workers=2)))
```

Or run `notebooks/use_data_release.ipynb` from the repository. Limits, class support and scores to beat are in `docs/DATA_RELEASE.md` there.

## What is here

| Item | Content |
| --- | --- |
| `tables/` | One table per task, plus counts |
| `cholec80/` | 62 recordings, one 256×256 image per second. For phase, tools and action |
| `cholect50/` | 36 recordings, one 256×256 image per second. For triplets |
| `release_manifest.json` | Every file with its SHA-256. The program trusts the copy in the repository, not this one |

## Rules

- **Non-commercial research only.** Cholec80 and CholecT50 are CC BY-NC-SA 4.0. For Cross-CholeAct labels follow the stricter of its published terms. Cite all three.
- Access to CholecT50 is granted per person. Each user needs their own approval from the authors.
- Keep the files inside the team. They show real operations.
- Do not add, rename or edit a file here. The program refuses a changed folder.
- Two Structures labels are not here. They wait for a decision of the project lead.
