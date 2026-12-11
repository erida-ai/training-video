"""bgmtts "Текст за четене." -o out.wav [--voice woman|man] [--speed 1.0] [--stress small|base|large|none]"""
import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bgmtts", description="Bulgarian text-to-speech (two voices, CPU)")
    ap.add_argument("text", nargs="?", help="text to read (default: stdin)")
    ap.add_argument("-o", "--out", default="out.wav")
    ap.add_argument("--voice", default="woman", help="woman / жена or man / мъж")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--stress", default="small", choices=["small", "none"])
    ap.add_argument("--model-dir", default=None, help="local folder with the .onnx files (default: download)")
    ap.add_argument("--print-stress", action="store_true", help="also print the text with the stress marks")
    a = ap.parse_args(argv)
    from . import TTS
    text = a.text if a.text is not None else sys.stdin.read()
    tts = TTS(model_dir=a.model_dir, stress=None if a.stress == "none" else a.stress)
    if a.print_stress:
        print(tts.stress_text(text))
    tts.save(tts.synth(text, voice=a.voice, speed=a.speed), a.out)
    print(a.out)


if __name__ == "__main__":
    main()
