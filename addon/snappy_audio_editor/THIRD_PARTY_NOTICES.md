# Third-party notices

The audio engine is a separate program; the licenses of all it is made of come with it, in the folder `LICENSES` beside it
(`user_files/engine/<version>/`).

Denoise → Dialogue downloads the [speech-only ONNX version by Rostrum Studios](https://huggingface.co/rostrumstudios/bandit-v2/tree/45ebc82c605dd67b730a357ff0917cf1add6e2a6)
of [Bandit v2](https://zenodo.org/records/12701995) by Karn N. Watcharasupat, Chih-Wei Wu and Iroro Orife, and uses it
unchanged. Both are under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Rostrum Studios exported the multilingual
model and kept the part for speech.

Transcribe downloads these models, each at its first use or with the button in Settings, and uses them unchanged:

- [TinyASR](https://github.com/dkaraush/tinyasr), one file for each group of languages, under the Apache License 2.0.
- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) by NVIDIA, in the
  [ONNX version by Ilya Stupakov](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx). Both are under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) and
  [its Nano version](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano) by Cohere Labs, in the ONNX versions by
  Ilya Stupakov ([large](https://huggingface.co/istupakov/cohere-transcribe-2.0-onnx),
  [Nano](https://huggingface.co/istupakov/cohere-transcribe-2.0-nano-onnx)), under the Apache License 2.0.
- [ONNX Runtime's WebGPU plugin](https://pypi.org/project/onnxruntime-ep-webgpu/) by Microsoft, for the graphics card,
  under the MIT License. Its licence and the notices of what it contains are in the downloaded file.

The readings of Japanese kanji come from a dictionary that is downloaded with the first Japanese text and used
unchanged: [IPADIC 2.7.0](https://taku910.github.io/mecab/) by the Nara Institute of Science and Technology and ICOT,
[in the form of vibrato](https://github.com/daac-tools/vibrato/releases/tag/v0.5.0) by LegalOn Technologies. Its licence is
in the downloaded file.

The error rates in Settings are from TinyASR's
[benchmark page](https://dkaraush.github.io/tinyasr/benchmark.html) of 2027-01-01, measured with Google's FLEURS.

The editor toolbar's icons (ui/src/editor/icons.ts, bundled into web/editor-core.js) come from these projects.

## Lucide 1.3.0

play, pause, folder-open, share, file-audio, minimize-2 (file-headphone), snail, sparkles, timer-reset, waves, skip-back, skip-forward, volume-1, volume-2, undo-2, redo-2, circle, refresh-cw, chevron-down, save, chart-line, circle-question-mark, settings, square, external-link, bug, lightbulb, trash-2, scissors, audio-lines and mic. Some are derived from Feather.

```
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

The MIT License (MIT) (for the Lucide icons derived from the Feather project, here chevron-down, external-link, circle-question-mark, share and minimize-2)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Framework7 Icons

The Faster button's hare, as the original add-on drew it: Framework7's hare with outline motion lines added.

```
MIT License

Copyright (c) 2018 Vladimir Kharlampidi

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
