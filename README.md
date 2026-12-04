# ASCII Clownfish Live

A live ASCII clownfish — a free-moving entity in an ARC room, not a video.

The fish swims freely. It steers, wanders, changes direction, and brushes past the anemone. The anemone is a separate entity, and its tentacles bend and light up when the fish gets close. The room holds the entities, updates them every frame, and draws the room. That is the live environment.

This is not the fixed 22-second loop. There is no loop. The fish is alive in the room.

## Watch it swim

The live fish, swimming free. This is a slice of the live simulation — every run is different, the fish never repeats.

![Live ASCII clownfish swimming free](live-clownfish.gif)

The live simulation itself runs with `sh run-live.sh` — every run is a different swim.

## Credit — the original

The clownfish itself comes from **ASCII Lab** by **sapozhkov**. Every letter of the original is placed by Python, the tail pushes the fish through the water, and the anemone parts to let it in.

This is sapozhkov's original ASCII Lab clownfish — **not ours**. It is the preview from the original repo, shown here so you can see where ours came from:

![sapozhkov's original ASCII Lab clownfish](https://sapozhkov.github.io/ascii-lab-public/01-clownfish/preview.webp)

- Original repo: https://github.com/sapozhkov/ascii-lab-public
- Original clownfish: https://sapozhkov.github.io/ascii-lab-public/01-clownfish/
- On Instagram: [@ascii.lab](https://www.instagram.com/ascii.lab) — "Living things made of letters. Every frame is drawn by code."

This repo takes that clownfish and rebuilds it as a live entity. The fish is no longer on a fixed path — it is a free-moving entity in an ARC room, simulated in real time. The original ASCII Lab code is the reference and the starting point; the live entity, the room, and the free movement are built on top of it.

Thank you to sapozhkov for making the original and sharing the code.

## The room

The live environment follows ARC-Room logic: the room holds entities, each with an id, name, position, rotation, scale, tags, and bounds, and it exports that state as AI-readable JSON. The fish and the anemone are separate entities in the room. The room updates every entity each frame and draws the room.

- ARC-Room: https://github.com/GareBear99/ARC-Room

## Status

The live simulation is built and in this repo (`live_clownfish.py`). Run it with `sh run-live.sh` — the fish swims freely, never repeats, and every run is a different swim. The video version (the fixed 22-second loop as a Mac background) is separate.
