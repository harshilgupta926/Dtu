import time

from faster_whisper import WhisperModel

start_time = time.perf_counter()

model_size = "base"
model = WhisperModel(model_size, device="cpu", compute_type="int8")

segments, info = model.transcribe(
    "everything sucks.mp3",
    beam_size=5,
    vad_filter=False,
    word_timestamps=False,
    language="en"
)

for segment in segments:
    print(f"{segment.text}")

print(f"Elapsed time: {time.perf_counter() - start_time:.2f} seconds")
