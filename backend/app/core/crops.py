"""Crop catalog: names, bay category, how perishable a crop is, and how fast it unloads."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Crop:
    key: str
    en: str
    hi: str
    category: str  # grain | oilseed | pulse | fibre | vegetable | fruit | cash
    perishability: str  # low | medium | high
    minutes_per_quintal: float


CATALOG: dict[str, Crop] = {crop.key: crop for crop in [
    Crop("wheat", "Wheat", "गेहूं", "grain", "low", 0.11),
    Crop("rice", "Rice / Paddy", "धान", "grain", "low", 0.12),
    Crop("maize", "Maize", "मक्का", "grain", "low", 0.11),
    Crop("bajra", "Bajra", "बाजरा", "grain", "low", 0.11),
    Crop("jowar", "Jowar", "ज्वार", "grain", "low", 0.11),
    Crop("mustard", "Mustard", "सरसों", "oilseed", "low", 0.10),
    Crop("soybean", "Soybean", "सोयाबीन", "oilseed", "low", 0.10),
    Crop("sunflower", "Sunflower", "सूरजमुखी", "oilseed", "low", 0.10),
    Crop("gram", "Gram", "चना", "pulse", "low", 0.10),
    Crop("moong", "Moong", "मूंग", "pulse", "low", 0.10),
    Crop("cotton", "Cotton", "कपास", "fibre", "low", 0.16),
    Crop("jute", "Jute", "जूट", "fibre", "low", 0.16),
    Crop("sugarcane", "Sugarcane", "गन्ना", "cash", "medium", 0.14),
    Crop("tomato", "Tomato", "टमाटर", "vegetable", "high", 0.20),
    Crop("onion", "Onion", "प्याज", "vegetable", "medium", 0.14),
    Crop("potato", "Potato", "आलू", "vegetable", "medium", 0.13),
    Crop("cabbage", "Cabbage", "पत्ता गोभी", "vegetable", "high", 0.20),
    Crop("cauliflower", "Cauliflower", "फूलगोभी", "vegetable", "high", 0.20),
    Crop("chilli", "Chilli", "मिर्च", "vegetable", "high", 0.20),
    Crop("capsicum", "Capsicum", "शिमला मिर्च", "vegetable", "high", 0.20),
    Crop("brinjal", "Brinjal", "बैंगन", "vegetable", "high", 0.20),
    Crop("peas", "Peas", "मटर", "vegetable", "high", 0.20),
    Crop("cucumber", "Cucumber", "खीरा", "vegetable", "high", 0.20),
    Crop("garlic", "Garlic", "लहसुन", "vegetable", "low", 0.12),
    Crop("ginger", "Ginger", "अदरक", "vegetable", "medium", 0.13),
    Crop("banana", "Banana", "केला", "fruit", "high", 0.20),
    Crop("mango", "Mango", "आम", "fruit", "high", 0.20),
    Crop("pomegranate", "Pomegranate", "अनार", "fruit", "medium", 0.16),
]}

DEFAULT_CROP = Crop("other", "Other", "अन्य", "other", "medium", 0.14)
GRADE_FACTORS = {"Good": 1.0, "Medium": 0.92, "Poor": 0.8}


def get_crop(name: str | None) -> Crop:
    return CATALOG.get((name or "").strip().casefold(), DEFAULT_CROP)


def crop_label(name: str | None) -> str:
    crop = get_crop(name)
    return name.strip().title() if crop is DEFAULT_CROP and name else crop.en
