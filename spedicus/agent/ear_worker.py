"""Writes down what was said. Runs apart, for as long as someone talks to Spedicus: loading the model takes
seconds, and writing a sentence down much less. It reads the name of a sound file per line, and answers with a line of JSON.
"""
import json
import os
import sys
import wave

sys.path.insert(0, sys.argv[1])
import numpy
import sherpa_onnx


def main():
    os.chdir(sys.argv[2])  # The program cannot open every folder name that Windows allows, so it gets short names.
    model = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder="encoder.int8.onnx", decoder="decoder.int8.onnx", joiner="joiner.int8.onnx", tokens="tokens.txt",
        num_threads=max(1, min(6, (os.cpu_count() or 2) // 2)), model_type="nemo_transducer")
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            with wave.open(line.strip()) as sound:
                rate, samples = sound.getframerate(), numpy.frombuffer(sound.readframes(sound.getnframes()), numpy.int16)
            said = model.create_stream()
            said.accept_waveform(rate, samples.astype(numpy.float32) / 32768)
            model.decode_stream(said)
            print(json.dumps({"text": said.result.text.strip()}), flush=True)
        except Exception as exc:
            print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}), flush=True)


main()
