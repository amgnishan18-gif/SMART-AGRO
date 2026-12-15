"""Global crop image catalogue for SmartAgro AI. Images are resolved from Wikimedia Commons at runtime."""
import re

CROP_NAMES = ['Rice', 'Wheat', 'Maize', 'Ragi', 'Jowar', 'Pearl millet', 'Foxtail millet', 'Little millet', 'Kodo millet', 'Barnyard millet', 'Proso millet', 'Finger millet', 'Sorghum', 'Barley', 'Oats', 'Bajra', 'Pigeon pea', 'Chickpea', 'Green gram', 'Black gram', 'Lentil', 'Field pea', 'Cowpea', 'Horse gram', 'Moth bean', 'Rajma', 'Soybean', 'Groundnut', 'Sesame', 'Sunflower', 'Mustard', 'Rapeseed', 'Linseed', 'Castor', 'Safflower', 'Niger seed', 'Cotton', 'Sugarcane', 'Tobacco', 'Jute', 'Mesta', 'Kenaf', 'Potato', 'Sweet potato', 'Cassava', 'Yam', 'Colocasia', 'Onion', 'Garlic', 'Tomato', 'Brinjal', 'Chilli', 'Capsicum', 'Okra', 'Cabbage', 'Cauliflower', 'Broccoli', 'Knol khol', 'Carrot', 'Radish', 'Turnip', 'Beetroot', 'Spinach', 'Amaranth', 'Fenugreek', 'Coriander', 'Cumin', 'Fennel', 'Dill', 'Celery', 'Lettuce', 'Cucumber', 'Bottle gourd', 'Bitter gourd', 'Ridge gourd', 'Sponge gourd', 'Pumpkin', 'Ash gourd', 'Snake gourd', 'Watermelon', 'Muskmelon', 'Zucchini', 'French bean', 'Cluster bean', 'Drumstick', 'Peas', 'Lablab bean', 'Papaya', 'Mango', 'Banana', 'Guava', 'Pomegranate', 'Grapes', 'Citrus', 'Orange', 'Lemon', 'Sweet lime', 'Pineapple', 'Jackfruit', 'Sapota', 'Custard apple', 'Amla', 'Ber', 'Litchi', 'Apple', 'Pear', 'Peach', 'Plum', 'Strawberry', 'Coconut', 'Arecanut', 'Cashew', 'Coffee', 'Tea', 'Rubber', 'Black pepper', 'Cardamom', 'Ginger', 'Turmeric', 'Cinnamon', 'Clove', 'Nutmeg', 'Vanilla', 'Aloe vera', 'Ashwagandha', 'Lemongrass', 'Rose', 'Marigold', 'Jasmine', 'Chrysanthemum', 'Napier grass', 'Lucerne', 'Berseem']

def crop_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

CROP_CATALOG = [
    {"name": name, "slug": crop_slug(name),
     "image_query": name + " crop plant field agriculture"}
    for name in CROP_NAMES
]
