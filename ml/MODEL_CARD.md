# Model card

## Crop identification and wheat-seed grading

`backend/app/ml_models/mandi_vision.onnx` (12 MB). One MobileNetV3-Large (ImageNet weights, last blocks fine-tuned) with
two heads, trained on Apple MPS for 14 epochs.

### Data

| Source | Used for | License |
| --- | --- | --- |
| Fruits and Vegetables Image Recognition (Kaggle) | Vegetables, fruit, maize, soybean | CC0 |
| Agricultural Crops Image Classification (Kaggle) | Field crops such as bajra, jowar, gram, moong, mustard | Check the dataset page before commercial use |
| Agriculture crop images (Kaggle) | Wheat, rice, maize, sugarcane, jute | Check the dataset page before commercial use |
| WheatVision (supplied with this project) | Grain close-ups for wheat; all grading data | As supplied |
| Imagenette | The `not_crop` class, so vehicles and scenes are rejected | Check the dataset page before commercial use |

**Leak prevention.** The supplied folder splits were not used, because 954 of 1,491 source photos had augmented copies
in more than one split. Every copy of a photo stays in one split, near-duplicates across datasets are grouped with a
flip-and-rotation-invariant perceptual hash, and training stops if any group crosses a split.

### Crop identification results

Held-out test set of 445 images, 28 crops plus `not_crop`. The same score was reproduced by running the exported ONNX
model through the application's own preprocessing.

| Measure | Result |
| --- | --- |
| Accuracy | **88.3%** |
| Macro F1 | 0.865 |
| `not_crop` F1 | 0.987 |
| Real crops wrongly rejected as `not_crop` | 1 of 370 |

The app only returns an identified crop when confidence reaches 70%; otherwise the farmer can choose manually:

| Threshold | Photos answered | Correct when answering |
| --- | ---: | ---: |
| 30% | 90% | 92.5% |
| 40% | 82% | 95.0% |
| 50% | 72% | 97.2% |
| 60% | 60% | 98.5% |
| **70% (used)** | **47%** | **100%** |

These are held-out dataset results; the confidence score is not a guarantee for photos taken at a real mandi.

**Weak spots**

- **Wheat is confused with maize (8 of 48 test images) and rice (5).** It is the largest class, and this is the most
  common error. Wheat F1 is 0.83.
- **Moong has an F1 of 0.46**, though from only 3 test images.
- **Several crops have very few test images** (gram, moong, mustard, sunflower 3 each; cotton, jowar 4 each), so their
  individual scores are unreliable.

### Wheat-seed grading results

Held-out test set of 669 images, grouped by source photo.

| Class | Precision | Recall | Test images |
| --- | ---: | ---: | ---: |
| Good | 0.983 | 0.877 | 465 |
| Medium | 0.752 | 0.965 | 198 |
| **Poor** | **0.000** | **0.000** | 6 |

Accuracy is 89.5% and macro F1 is 0.59.

**The grader cannot detect Poor seeds.** It missed all 6 test images, because only 42 of the 4,472 images are Poor. The
headline accuracy hides this. Treat the output as a Good versus Medium hint, and do not use it for grading decisions.
The app runs it only on photos identified as wheat, labels it as a hint, and always lets the inspector's grade override
it. Fixing this needs more real Poor samples.

The source→class label mapping is provisional and has not been reviewed by a grading expert.

### Limits

- **Not validated in the field.** Most training images are web photos or studio shots. Results on phone photos of grain
  heaps, sacks or trailers at a real mandi are unknown and likely to be lower.
- **The demo sample photos are not representative.** They are held-out images chosen because the model identifies them
  correctly. A first random set included a maize photo called bajra.
- **Only 28 crops are recognised.** Other crops can be declared by the farmer but stay unverified.
- **Moisture cannot be read from an image.**
- **Decisions stay with people.** A mismatch only holds back the perishable bonus until an inspector confirms the crop.

## Unloading time

`backend/app/ml_models/unloading_duration.onnx` (0.7 MB). Random Forest, 60 trees.

**Trained on synthetic data only.** Its held-out MAE of 2.9 minutes against 8.4 for a mean baseline shows that the
pipeline works, not that it predicts a real mandi. The app records this source on every prediction and corrects its
estimates using real finished unloads. Retrain with `ml/regression/train.py --csv` once real data exists.
