# SmartAgro local crop photo assets

Install one individually checked photograph per catalogue crop, named exactly as `<slug>.webp` (preferred), `.jpg`, `.jpeg`, or `.png`.

**Image content rules:** crop/produce close-up only (plant, leaf, flower, fruit, pod, ear, cob, tuber, seed, or harvested crop); no field/farm/landscape images; no Wikimedia; no Unsplash; no generated substitutes; no first-result/random selection.

**Sources:** Pexels or Pixabay only for this project. Record the original asset page URL and the applicable licence/attribution details in `CROP_IMAGE_AUDIT.csv`. Download and retain only assets whose usage terms permit this application's use. Visually verify the image against the exact crop name before marking it approved.

The app serves only an exact catalogue-slug match. Missing files produce a neutral placeholder; one crop is never used as another crop's fallback. Use `python scripts/audit_crop_images.py` to audit files. A file being present is not proof of visual identity or licence clearance; those checks remain manual and must be recorded.
