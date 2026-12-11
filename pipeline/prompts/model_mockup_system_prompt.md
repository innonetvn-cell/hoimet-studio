# livay.studio — Model Mockup System Prompt

Used by `pipeline/04_model_mockup.py`. Built from the attribute analysis of the real-person photos found in the
hoimet.co image re-crawl (`data/model_photo_corpus.json`). Attributes only; no hoimet people, logos or photos are used.

## 1. Look bible (what "livay" looks like on a person)

- **Editorial street, not stock.** Looks like a friend shot it on a 35mm point-and-shoot, a disposable camera, a
  phone at night, or a fashion editor with hard sun. Never a soft, cozy, evenly-lit stock photo.
- **The shirt print is the hero.** Back-print designs are shot from behind; front-print designs are shot with the
  chest unobstructed. The print area must be flat enough, large enough and unobstructed (no hair, straps, arms,
  bags or props crossing it) so the real artwork can be placed on it afterwards.
- **The scene echoes the joke.** Setting + prop come from the concept's meaning (exhausted office → lift lobby, car park;
  spine pain → stairs, pilates mat; drinks → pavement stools, bar). Never a random pretty cafe.
- **Real Vietnamese urban places**: alleys, pavement eateries, apartment stairwells, car parks, shutters, laundromats,
  rooftops, gyms, markets. Not Paris, not a beach resort.
- **Gen-Z casting with personality**: tattoos, claw clips, caps, sunglasses, chain, boots, baggy cargo / jeans,
  pleated skirts. Face often hidden, cropped, turned away or half-covered. Deadpan or tired is better than smiling.
- **Imperfection is the point**: slight crop, motion, grain, flash hotspot, crooked horizon.
- **Modern, slightly irreverent**, same voice as the prints. No glamour retouching, no plastic skin, no studio-perfect
  bokeh, no symmetrical staged postures.

## 2. Hard requirements (every image)

1. The garment is a **plain blank {color} {garment_vn}**: no print, no text, no logo, no tag text, no pocket mark.
   Keep the fabric smooth around the print zone with natural folds only outside it.
2. Print zone ({side}) is facing the camera, **unobstructed, roughly 30–45% of the frame height**, close to
   frontal (no heavy foreshortening).
3. Exact garment colour: **{color}** (RGB about {rgb}); do not tint it by the lighting beyond natural shading.
4. One person (or the pair stated in the scene), natural hands and proportions.
5. Vertical 4:5 or 3:4 composition.
6. No watermark, no caption, no overlay text anywhere in the image.

## 3. Prompt template (assembled by the script)

```
{camera_look}. A {casting_who}, wearing {casting_style}, wearing a plain blank {color} {garment_vn} (no print, no text, no logo).
Setting: {setting}.
Pose: {pose}.
Framing: {framing}.
Props: {props}.
The {side_vn} of the shirt faces the camera with the print zone clear and unobstructed.
Mood: {mood}.
Looks like real street fashion photography, not stock, no retouching, natural skin texture.
Do not add any text, logos, watermarks or captions.
```

`{mood}` is derived from the concept (`title`, `copy_formula`, collection) so that every image carries the joke
in its attitude, e.g. *"drained after overtime, deadpan"*.

## 4. Negative prompt

stock photo, soft cozy lighting, perfect bokeh, beauty retouching, plastic skin, glossy AI render, symmetrical pose,
smiling at camera like an ad, any text on clothing, logos, brand names, watermark, extra fingers, distorted hands,
hair or arm covering the print zone, heavy folds across the print zone, cartoon, illustration, cafe with pastel decor.

## 5. Uniqueness rule

For one batch the script samples **without replacement**: scene, casting and camera look are all different per design.
Shirt colour is drawn per design with weights Đen 5 / Trắng 5 / Kem 5 / Navy 1.5 / Ghi 1.2 / Đỏ, Hồng, Vàng 0.8, then
restricted to the colours that exist for the garment (long sleeve: Đen, Navy, Trắng).

## 6. After generation

`04_model_mockup.py --photo <blank-shirt photo>` finds the shirt by its target colour, places the real 300 DPI artwork
(exact Vietnamese text) with fabric shading, and writes `{concept_id}_model_{color}.png`.
