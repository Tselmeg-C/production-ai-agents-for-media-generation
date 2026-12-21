# Homework 3: Factory Scale Challenge, working folder

Status: **prepared, not run.** The four answers need a live Nebius run (200 illustrations, one interruption, judge reviews). Nothing here has been submitted to Nebius, and no answer below is measured yet.

## What is in this folder

| File | Purpose |
|---|---|
| `prepare_orders.py` | Splits the 200 orders into eight groups of 25, writes the resume list after an interruption, and computes the redraw count. Standard library only. |
| `orders/all-200.csv` | All 200 orders with `id,name,age,wishlist,wish,greeting,prompt`. |
| `orders/group-01.csv` ... `group-08.csv` | The eight groups of 25. Run them one at a time with one available Spot GPU. |
| `orders/group-NN-resume.csv` | Created by `resume` for the interrupted group. Not yet generated. |
| `summary.json` | The homework template with the known values filled in. Null fields need your run. |

## Why the orders come from `assets/kids.csv`

The homework links to `examples/mediafactory/data/kids.csv`, which has only `id,name,age,wishlist`. The worker needs `wish`, `greeting` and `prompt` (`KidProfile` in `01-.../code/batch_inference.py`). The prepared `01-consistent-media-generation-on-serverless-gpus/assets/kids.csv` has all three for the same 200 IDs, so `prepare_orders.py` uses it. Its illustration prompts are Christmas scenes. If you want your own storybook idea (homework step 1), edit the `prompt` column in `orders/all-200.csv` before submitting, and keep the IDs.

## Commands

```bash
cd 03-batch-media-generation-at-scale/homework3
python3 prepare_orders.py split                      # already done
# After cancelling an interrupted group, list the IDs with a complete, readable PNG in saved-group-02.txt, one per line:
python3 prepare_orders.py resume --group 2 --saved saved-group-02.txt
# Feed the replacement Job orders/group-02-resume.csv. After it finishes, list the IDs it drew (from its illustration timings) in drawn-group-02-resume.txt:
python3 prepare_orders.py check --saved saved-group-02.txt --drawn drawn-group-02-resume.txt
```

The `saved-*.txt` and `drawn-*.txt` files are yours to create from the bucket and the worker's `metrics_batch.json`. They are not in this folder yet.

## Decisions to make before launch

These are your calls. The homework asks you to justify them.

1. **Minimum judge pass rate.** Lesson 3.3 passed 12 of 25 pictures (48%). The 70% floor used in 3.4 would stop a run like that early. Pick a value you can defend and say why.
2. **Budget and deadline.** Set both before the first submission, using the rate for your region and the lesson 3.4 check (`run_limits.py`). I have no measured per-picture time for this run, so I have not chosen numbers.
3. **Parallelism.** With one Spot GPU, run groups in sequence (`--preemptible --follows-spot-price`, a timeout on every Job, and the same limit for the replacement Job).
4. **Judge brief.** The homework brief says "Storybook scene" but the bundled prompts are Christmas scenes. Adjust the brief or the prompts so the judge checks what you actually generated.

## Steps for the live run

1. Run the 3.1 notebook setup (`uv sync --extra notebooks`, `uv run jupyter lab`) and **Check your account**. The judge key goes in `02-multi-agent-media-workflows/code/.env`.
2. Submit group 01 with `--step text --step illustration`, then group 02, and so on. Keep the same run name, project and bucket throughout.
3. Interrupt one group after a few pictures reach the bucket, using `nebius ai job cancel <job_ID>`. Wait for the Job to stop. Save the complete-PNG IDs.
4. Run `prepare_orders.py resume` for that group, submit the replacement Job on its resume CSV, and then run `check` against the IDs it drew.
5. Verify the original pictures still have their SHA-256 fingerprints (lesson 3.2).
6. Review each saved picture with `review_picture` from `batch_costs.py`, passing `brief=`.
7. Cancel leftover Jobs and stop any Endpoints when done.

## Answers (fill after the run)

| Question | Answer | Source |
|---|---|---|
| Q1. Minutes from first submission to the end of the run | TBD | Timing receipts, `created` of the first Job to last `finished` |
| Q2. Highest number of Spot Jobs running at once | TBD | Job list during the run; 1 if run one at a time |
| Q3. Estimated illustration-run cost, USD, including recovery and reviews | TBD | GPU time for every attempt × Spot rate, plus judge token cost |
| Q4. Saved pictures the replacement Job drew again | TBD | `prepare_orders.py check` output |

## Limits of this preparation

- No Nebius Job was submitted, and no GPU time was spent.
- No judge call was made, so `accepted_illustrations` and `reviewed_illustrations` are unknown.
- The Q1 to Q4 values above are blank on purpose. Any number I wrote now would be invented.
