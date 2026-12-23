# Auto documentary

Generate a 10-minute English historical film from one topic. The render uses a calm voice, slow camera moves across archival images, warm grading and crimson chapter maps.

1. Push the files, including `.github/workflows/auto-documentary.yml`, to your GitHub repository’s default branch.
2. In **Settings → Secrets and variables → Actions**, add `GEMINI_API_KEY` as a repository secret. Use a free-tier Gemini project with billing disabled. For free standard runner time use a public repo, or stay within your private Actions allowance. Check storage limits too.
3. Open **Actions → Auto documentary → Run workflow**. Enter a topic such as *The decline of the Mughal Empire*. Defaults are 5 chapters (1–12 supported) and `en-US-AndrewNeural`.
4. Download **documentary** from the completed run within three days. It includes the H.264/AAC MP4, phrase and word SRT files, script and source URLs.

Optional extras include the `PIXABAY_API_KEY` secret for seven-second HD clips and a licensed `assets/music.mp3` for looped background music at 12% volume. No Pexels account is needed.

The requested `gemini-2.5-flash` endpoint may be routed to a successor by Google. Edge TTS supplies word timings at −4% rate. The renderer adjusts chapter tempo and timestamps together to fit 600 seconds. Maps use modern country outlines from countryinfo for orientation. Review generated facts, source rights and image relevance before publishing. Sparse searches can repeat public-domain or CC0 images. Missing usable images, excessive tempo changes, unavailable services or exhausted quotas can stop a run.

## Local check

Use Python 3.12, FFmpeg with libx264 and libass, ffprobe and DejaVu fonts.

```sh
python -m pip install -r requirements.txt
python -m unittest
python generate_doc.py --dry-run
```

The offline test renders 11 seconds of map, test pattern, tone and captions in `output/preview/`. For a real render, export your secret in the environment and run `python generate_doc.py --topic "The Silk Road"`. The movie is written to `output/documentary.mp4`.
