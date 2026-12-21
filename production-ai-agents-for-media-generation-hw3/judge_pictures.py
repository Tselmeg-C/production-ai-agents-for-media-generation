"""Review every saved illustration against the storybook brief and record the verdicts.

Pictures come from the bucket into pictures/<id>/illustration.png (already local for groups
02 and 03). The judge is the Module 2 helper (google/gemma-3-27b-it on Token Factory), created
once and reused. Results go to reviews.json with per-review token counts.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from PIL import Image

HW3 = Path(__file__).resolve().parent
HW2 = HW3.parent / "production-ai-agents-for-media-generation-hw2"
COURSE = HW3.parent
sys.path.insert(0, str(COURSE / "03-batch-media-generation-at-scale" / "code"))

os.environ["NEBIUS_API_KEY"] = dotenv_values(HW2 / ".env")["NEBIUS_API_KEY"]

import module2  # noqa: E402
# The Module 2 code/.env holds a placeholder key that the helper would read first; use the
# key from this homework's environment instead.
module2.MODULE2_CODE = Path("/nonexistent-module2-code")
from batch_costs import validate_png  # noqa: E402  (course validator for the worker's PNG)

AWS = os.path.expanduser("~/.local/bin/aws")
BUCKET = "media-gen-course-hw2"
PREFIX = "runs/03-batch-media-generation-at-scale/hw3-factory-scale"
ENDPOINT = dotenv_values(HW2 / ".env")["S3_ENDPOINT_URL"]
PRICE = {"input_per_m": 0.1, "output_per_m": 0.3}  # from the lesson's judge price list
RUN_TAG = "hw3-factory-scale"


def storybook_brief(order: dict) -> str:
    return (
        f"Storybook scene: {order['prompt']}\n"
        f"Must show: a child using this gift: {order['wishlist']}.\n"
        "Must not show: lettering or logos."
    )


def judge_agent():
    """The Module 2 judge without a system message: Token Factory's Gemma rejects system roles
    ("Conversation roles must alternate"), so the instructions travel in the user message instead."""
    from pydantic_ai import Agent
    from pydantic_ai.output import PromptedOutput

    response_format = {
        "type": "json_schema",
        "json_schema": {"name": "review", "schema": module2.Review.model_json_schema()},
    }
    return Agent(
        module2.judge_model(),
        output_type=PromptedOutput(module2.Review),
        model_settings={"temperature": 0, "extra_body": {"response_format": response_format}},
    )


def review_brief(order: dict) -> str:
    return module2.INSTRUCTIONS + "\n\n" + storybook_brief(order)


def fetch_missing(order_ids_by_group: dict[str, list[str]]) -> None:
    """Download any picture not yet local, from the group folder it was drawn in."""
    for group, ids in order_ids_by_group.items():
        for order_id in ids:
            target = HW3 / "pictures" / order_id / "illustration.png"
            if target.exists():
                continue
            key = f"{PREFIX}/{group}/cards/{order_id}/illustration.png"
            data = subprocess.run(
                [AWS, "s3", "cp", f"s3://{BUCKET}/{key}", "-", "--endpoint-url", ENDPOINT],
                capture_output=True, stdin=subprocess.DEVNULL, check=True,
            ).stdout
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


async def main() -> None:
    orders = list(csv.DictReader((HW3 / "orders" / "all-200.csv").open(newline="", encoding="utf-8")))
    group_of = {}
    for n in range(1, 9):
        for row in csv.DictReader((HW3 / "orders" / f"group-{n:02d}.csv").open(newline="", encoding="utf-8")):
            group_of[row["id"]] = f"group-{n:02d}"
    # group-03 pictures: the 13 saved ones are in group-03; the 12 resumed ones are also group-03
    by_group: dict[str, list[str]] = {}
    for order in orders:
        by_group.setdefault(group_of[order["id"]], []).append(order["id"])
    fetch_missing(by_group)

    await module2.check_judge_account()
    judge = judge_agent()
    traces = module2.TRACES / RUN_TAG
    sem = asyncio.Semaphore(8)
    reviews_file = HW3 / "reviews.json"
    results = {}

    async def review(order: dict):
        async with sem:
            path = HW3 / "pictures" / order["id"] / "illustration.png"
            data = path.read_bytes()
            try:
                validate_png(data)
            except (OSError, ValueError) as error:
                return order["id"], {"verdict": "INVALID", "reasons": [str(error)], "tokens_in": 0, "tokens_out": 0}
            verdict = await module2.review_once(judge, review_brief(order), data, traces / f"{order['id']}.jsonl")
            return order["id"], verdict

    tasks = [review(order) for order in orders]
    for done in asyncio.as_completed(tasks):
        order_id, verdict = await done
        results[order_id] = verdict
        if len(results) % 25 == 0:
            print(f"reviewed {len(results)}/{len(orders)}", flush=True)
            reviews_file.write_text(json.dumps(results, indent=2) + "\n")

    reviews_file.write_text(json.dumps(results, indent=2) + "\n")
    from collections import Counter
    print("verdicts:", dict(Counter(v["verdict"] for v in results.values())))


if __name__ == "__main__":
    asyncio.run(main())
