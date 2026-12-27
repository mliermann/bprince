# Event Image Placeholders

Both game UIs display an image beside the current event prompt. Until commissioned or authored pencil illustrations are available, each event has a monochrome, text-based scene card derived from its title and flavor-text cues. The cards do not reproduce the full event text.

## Files and naming

- Barbarian Prince: `data/barbarian_prince/event_images/<event-id>.png`
- Star Smuggler: `data/star_smuggler/event_images/<event-id>.png`
- `<event-id>` is the exact event-catalog key, such as `e001`; the image is a 640 × 360 grayscale PNG.
- `GameData.event_image_path(event_id)` safely resolves known catalog IDs and returns `None` when the image is unavailable.

The event card centers the image at its original 16:9 aspect ratio above the “WHAT JUST HAPPENED” recap. Barbarian Prince keeps the lower party panel sized for six roster rows and limits its log preview to the five latest entries.

Regenerate all placeholders after changing either event catalog:

```bash
python scripts/generate_event_placeholders.py
```

The generator overwrites the generated PNGs. Replacing a placeholder with hand-drawn art does not require a code change: retain its event-ID filename and PNG format. Keep authored artwork backed up before rerunning the generator.
