"""Isolated basic-pitch runner (ONNX model, no TensorFlow).

Usage: python -I runner.py <in.wav> <out.json> [onset_threshold] [frame_threshold] [min_note_ms]
Writes {"notes": [[start_s, end_s, midi, amplitude], ...]}.
Runs inside .venvs/basic-pitch, which is separate from the main backend venv because
basic-pitch's metadata pins TensorFlow (numpy<2). See CLAUDE.md.
"""

import json
import sys


def main() -> None:
    src, dst = sys.argv[1], sys.argv[2]
    onset = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
    frame = float(sys.argv[4]) if len(sys.argv) > 4 else 0.3
    min_ms = float(sys.argv[5]) if len(sys.argv) > 5 else 127.7
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict

    model = Model(ICASSP_2022_MODEL_PATH)
    _, _, events = predict(
        src, model, onset_threshold=onset, frame_threshold=frame, minimum_note_length=min_ms
    )
    notes = [[float(s), float(e), int(p), float(a)] for s, e, p, a, *_ in events]
    notes.sort(key=lambda n: (n[0], n[2]))
    with open(dst, "w") as f:
        json.dump({"notes": notes}, f)


if __name__ == "__main__":
    main()
