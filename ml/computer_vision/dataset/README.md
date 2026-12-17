# WheatVision dataset

Images were organized from the user-provided `WheatVision  A Dataset of Wheat Seed Quality Asses.zip`. The archive contains separate `train.zip`, `valid.zip`, and `test.zip` source splits. These existing partitions were preserved (`valid` is named `validation` here); images were not randomly reshuffled.

## Important: these folder splits leak

Do not use the `train`, `validation` and `test` folders as they stand. Each of the 1,491 source photos appears as three
augmented copies, and 954 of those photos have copies in more than one split. A model evaluated on these folders is
partly tested on images it trained on, so its accuracy would look better than it is.

`prepare_data.py` in the parent folder avoids this by grouping every copy of a photo into a single split, and
`train_vision.py` refuses to run if any group crosses a split. The earlier check missed this because it only compared
exact file hashes, and augmented copies have different hashes.

## Provisional label mapping

| Source label | Project class | Decision |
| --- | --- | --- |
| `healthy`, `healthy-50-40`, `healthy-70-60` | `good` | Included |
| `damage` | `medium` | Included |
| `insectdamage`, `staindamage`, `shriveledseed` | `poor` | Included |
| `unknown`, `objects` | — | Excluded; quality is ambiguous |

This is a starting mapping, not a validated grading standard. Have domain reviewers apply a written, consistent quality rubric and verify labels before treating predictions as grading decisions.

## Organized image counts

| Split | Good | Medium | Poor | Total |
| --- | ---: | ---: | ---: | ---: |
| Train | 2,170 | 930 | 29 | 3,129 |
| Validation | 310 | 133 | 4 | 447 |
| Test | 621 | 266 | 9 | 896 |
| **Total** | **3,101** | **1,329** | **42** | **4,472** |

Poor is severely underrepresented (42 images total, including just 4 for validation and 9 for test). Metrics on this split would be unstable and should not be treated as evidence of reliable poor-quality detection. Do not rebalance by copying images across splits; collect and label more independent examples.

## Scope and next steps

WheatVision images show individual seeds, while the mandi application receives photos of crop samples or batches. This domain gap can cause poor real-world performance even if seed-image evaluation appears strong. Collect additional farmer-like batch photographs with the intended phones, lighting, backgrounds, and capture workflow. Keep images from the same physical sample/session in a single split to prevent leakage.

One exact train/test duplicate was found and removed from train, keeping the test copy. See `ml/MODEL_CARD.md` for the model trained from this data and its limits. After label review and additional data collection, use the training and evaluation instructions in the repository `README.md`. Run `python validate_dataset.py` from this directory's parent in an environment with Pillow installed to verify image decoding and exact-image split leakage.
