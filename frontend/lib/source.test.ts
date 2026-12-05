import assert from "node:assert/strict";
import { test } from "node:test";
import { replaySource } from "./source.ts";
import recording from "./replay.json" with { type: "json" };
import type { Demo } from "./types.ts";

test("fixture replay requires approval, then separates cleared, waiting, and held replies", async () => {
  const source = replaySource(recording as Demo);
  assert.deepEqual(await source.draft(), []);
  const summary = await source.ingest();
  assert.equal((await source.gaps()).length, summary.gaps);
  await source.draft();

  await assert.rejects(source.simulateReply("q_t007"), /approved question/);
  await assert.rejects(source.approve("q_t007", "Callback"), /human accountant/);
  await source.approve("q_t007", "Tom");
  await source.simulateReply("q_t007");

  await source.approve("q_t010", "Tom");
  await source.simulateReply("q_t010");
  await source.approve("q_t011", "Tom");
  const flagged = await source.simulateReply("q_t011");

  const review = await source.review();
  assert.equal(review.cleared[0].question_id, "q_t007");
  assert.equal(review.waiting[0].question_id, "q_t010");
  assert.equal(review.held[0].money_change, true);
  await assert.rejects(source.resolve(flagged.id, "Callback", "accepted"), /human accountant/);
  await source.resolve(flagged.id, "Fiona", "rejected");
  assert.deepEqual((await source.draft()).map((question) => question.id), ["q_t011_2"]);

  await source.simulateReply("q_t010");
  assert.equal((await source.review()).waiting.length, 0);
});
