# Evals

How well the copilot reads, decides and answers. Each eval runs the code that runs in production: the
worker's own stages, prompts, rules and checks.

## Newest results

| What was tried | Result | Report |
|---|---|---|
| The client's 20 labelled claims | 20 of 20 decisions, 20 of 20 amounts to the rupee, F1 1.000 on the five fields of the brief. ₹0.43 a claim | [claims](reports/2026-12-27-claims.md) |
| All 60 claims of the pack, against our fraud labels | 7 of 7 flags, no false alarm | the same |
| The same claims with OCR alone, no model | 15 of 20 decisions, 17 of 20 amounts, F1 0.960, 5 of 7 flags. The five decisions it misses are all "query", so an officer looks. ₹0 | the same |
| Bill lines and treatments that the pack never needs a model for, 24 made-up cases | 24 right | [wording](reports/2026-12-22-wording.md) |
| The client's change request, 13 made-up claims | 13 of 13 decisions and amounts, against 8 and 5 before the change | [OCR alone](reports/2026-12-24-cr-001.md), [with models](reports/2026-12-27-cr-001-default.md) |
| The same 13 as bad phone photos | 13 of 13 decisions and amounts with models; 11 before the model was asked for the words "day care" ([CR-001](../docs/change-requests/CR-001.md#bad-photos-27-dec)) | [bad photos](reports/2026-12-27-cr-001-bad-photos-default.md) |
| The officer chat, 12 questions that it was not improved with | 12 right with Gemini Helium; 10 with its stand-in Flash-Lite, 2 incomplete | [Helium](reports/2026-12-26-chat-unseen-gemini-helium.md), [Flash-Lite](reports/2026-12-26-chat-unseen-gemini-3.5-flash-lite.md) |
| 10 more, each with several parts, on two other claims | 10 right with Helium, 9 when first asked: the tenth showed a fault in our check ([ADR-0022](../docs/adr/0022-an-answer-names-the-parts-it-leaves-open.md)). 9 with Flash-Lite, 1 incomplete | [Helium](reports/2026-12-26-chat-parts-gemini-helium.md), [Flash-Lite](reports/2026-12-26-chat-parts-gemini-3.5-flash-lite.md) |
| The 29 questions that the chat was improved with | 29 and 26 right | [Helium](reports/2026-12-26-chat-gemini-helium.md), [Flash-Lite](reports/2026-12-26-chat-gemini-3.5-flash-lite.md) |
| Papers in Hindi, 7 made-up claims with 13 drawn pages | 7 of 7 decisions and amounts | [clear pages](reports/2026-12-27-hindi.md) |
| The same as bad phone photos | 7 of 7 decisions, 6 of 7 amounts; 8 of 134 values wrong, and all 8 marked for the officer | [bad photos](reports/2026-12-27-hindi-bad-photos.md) |
| 6 more claims in Hindi, each in a handwriting of its own | 5 of 6 decisions, 6 of 6 amounts, 1 of 2 flags. Both models read a discharge on "11/8" as "17/8", which fits the stay, so a planted wrong date passed ([ADR-0017](../docs/adr/0017-in-hindi-a-second-model-and-our-word-list-replace-ocr.md)) | [other hands](reports/2026-12-27-hindi-other-hands.md) |

The live link got the same on the pack: 20 of 20 decisions and amounts, F1 1.000 and 7 of 7 flags, at 17
seconds and ₹0.45 a claim ([how it was tried](../docs/deployment/aws.md)). The claims report also has the
amount errors, precision and recall, and the time of every step.

**What the numbers do not say.** The copilot was built with these 60 claims at hand, so new ones may well
show something that these did not. The client gave no fraud labels, so ours are used. The pages in Hindi are
drawn, and real handwriting is harder.

## Repeating them

| Command | What it does | What it needs |
|---|---|---|
| `make eval-check` | Makes the thirteen reports on made-up claims again and compares them, word for word, with those in the repo. CI does the same at every push | Tesseract 5.5, as on CI and on our server: another version can read a word differently. No key, no cost, half a minute |
| `make eval-wording`, `eval-change`, `eval-chat`, `eval-hindi` | One of these evals, with its report | The same |
| `make eval` | Scores the claims pack | The pack (`make data`). OCR alone is free. To add the models: `ARGS="--allow-spend --max-spend-inr 40"` and your own Gemini key, about ₹26 for the 60 claims |
| `make eval-live URL=https://...` | Sends the pack to a running copy through the test hook and scores the answers | The pack, and about ₹0.45 a claim if that copy uses models |

**Recorded answers.** What a model answers is kept under a hash of the model, the prompt, the schema and the
page, so asking the same again is free and gives the same answer. The answers about made-up claims are in
[`recorded/`](recorded/). Those about the claims pack are not in the repo, because they repeat what stands
in its documents.

**After a change.** A new prompt or route finds no recorded answer. Ask the models again, within a budget:
`make eval-chat ARGS="--allow-spend --max-spend-inr 60"`. Then commit the new answers and the new report
together with the change. `--allow-spend` without a budget is refused, and a run stops before it passes it.

**On another day.** A report counts the models' prices of its own day. `--date 2026-12-25` makes it as of that
day, also after a price has changed.

## Where the right answers come from

| Labels | Made by |
|---|---|
| `gold_set_20.json` in the claims pack | The client |
| [`fraud_flags.yaml`](labels/fraud_flags.yaml) | Us, from the page images of all 60 claims, before any detector existed |
| [`unfamiliar_wording.yaml`](labels/unfamiliar_wording.yaml), [`cr-001.yaml`](labels/cr-001.yaml), [`chat.yaml`](labels/chat.yaml), [`chat-unseen.yaml`](labels/chat-unseen.yaml), [`chat-parts.yaml`](labels/chat-parts.yaml), [`hindi.yaml`](labels/hindi.yaml), [`hindi-hands.yaml`](labels/hindi-hands.yaml) | Us, worked out by hand from the policy's clauses before any rule or model had seen the case. The files give the working |

The client should confirm ours. A label is never changed to make a result look better
([`AGENTS.md`](../AGENTS.md), rule 11).
