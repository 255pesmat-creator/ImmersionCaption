# Third-party notices

## Optional Japanese dictionary for ImmersionCaption

Japanese builds use [SudachiPy](https://github.com/WorksApplications/sudachi.rs)
and [SudachiDict Small](https://github.com/WorksApplications/SudachiDict)
under the Apache License 2.0. See the packages' bundled dist-info licences.

ImmersionCaption uses the [JMdict Japanese–English dictionary](https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project)
from the Electronic Dictionary Research and Development Group, which holds
the copyright. The [original data](https://www.edrdg.org/pub/Nihongo/JMdict_e.gz)
and the derived SQLite index are licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The index extracts English glosses, spellings, readings and grammatical
information and adds ranking fields for offline lookup.
See the [EDRDG licence and attribution terms](https://www.edrdg.org/edrdg/licence.html).

AppLiveCaption is licensed under the [GNU General Public License v3.0](LICENSE).
It is built on the open-source components below. The released `AppLiveCaption.exe` folder contains all of them (except the few [left out of the exe](#installed-only-when-running-from-source)); running from source only needs them installed (see `requirements.txt`).

## Main components

| Component | Version | License | Source |
| --- | --- | --- | --- |
| [PySide6](https://pyside.org) and shiboken6 | 6.12.0 | LGPL-3.0 | <https://code.qt.io/cgit/pyside/pyside-setup.git/> |
| [Qt 6](https://www.qt.io/) (via PySide6) | 6.12.0 | LGPL-3.0 | <https://download.qt.io/official_releases/qt/> |
| [PySide6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) | 1.11.3 | GPL-3.0 | <https://github.com/zhiyiYo/PyQt-Fluent-Widgets/tree/PySide6> |
| [PySideSix-Frameless-Window](https://github.com/zhiyiYo/PyQt-Frameless-Window) | 0.8.2 | LGPL-3.0 | <https://github.com/zhiyiYo/PyQt-Frameless-Window/tree/PySide6> |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (includes the Silero VAD model) | 1.2.1 | MIT | <https://github.com/SYSTRAN/faster-whisper> |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | 4.6.2 | MIT | <https://github.com/OpenNMT/CTranslate2> |
| [ONNX Runtime](https://onnxruntime.ai) | 1.31.0 | MIT | <https://github.com/microsoft/onnxruntime> |
| [NVIDIA cuDNN](https://developer.nvidia.com/cudnn) loader `cudnn64_9.dll` (included in CTranslate2) | 9.1.0.70 | NVIDIA Software License | see [below](#nvidia-cuda-and-cudnn) |
| [PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch) | 0.2.12.9 | Apache-2.0 | <https://github.com/s0d3s/PyAudioWPatch> |
| [PortAudio](http://www.portaudio.com/) (via PyAudioWPatch) | 19.7 | MIT | <https://github.com/PortAudio/portaudio> |
| [python-soxr](https://github.com/dofuuz/python-soxr) with libsoxr | 1.1.0 | LGPL-2.1-or-later | <https://github.com/dofuuz/python-soxr> |
| [Python](https://www.python.org/) | 3.12 | PSF License Agreement | <https://www.python.org/downloads/source/> |
| [PyInstaller](https://pyinstaller.org/) bootloader | 6.22.3 | GPL-2.0-or-later with Bootloader Exception | <https://github.com/pyinstaller/pyinstaller> |

## Supporting packages

| Package | Version | License | Source |
| --- | --- | --- | --- |
| annotated-doc | 0.0.4 | MIT | <https://github.com/fastapi/annotated-doc> |
| anyio | 4.8.0 | MIT | <https://github.com/agronholm/anyio> |
| certifi | 2025.1.31 | MPL-2.0 | <https://github.com/certifi/python-certifi> |
| click | 8.3.1 | BSD-3-Clause | <https://github.com/pallets/click> |
| colorama | 0.4.6 | BSD-3-Clause | <https://github.com/tartley/colorama> |
| comtypes | 1.4.17 | MIT | <https://github.com/enthought/comtypes> |
| darkdetect | 0.8.0 | BSD-3-Clause | <https://github.com/albertosottile/darkdetect> |
| filelock | 3.20.0 | Unlicense | <https://github.com/tox-dev/py-filelock> |
| fsspec | 2025.12.0 | BSD-3-Clause | <https://github.com/fsspec/filesystem_spec> |
| h11 | 0.16.0 | MIT | <https://github.com/python-hyper/h11> |
| httpcore | 1.0.9 | BSD-3-Clause | <https://github.com/encode/httpcore> |
| httpx | 0.28.1 | BSD-3-Clause | <https://github.com/encode/httpx> |
| huggingface_hub | 1.11.0 | Apache-2.0 | <https://github.com/huggingface/huggingface_hub> |
| idna | 3.10 | BSD-3-Clause | <https://github.com/kjd/idna> |
| markdown-it-py | 3.0.0 | MIT | <https://github.com/executablebooks/markdown-it-py> |
| mdurl | 0.1.2 | MIT | <https://github.com/executablebooks/mdurl> |
| NumPy (includes OpenBLAS) | 2.3.5 | BSD-3-Clause | <https://github.com/numpy/numpy> |
| opencc-python-reimplemented | 0.1.7 | Apache-2.0 | <https://github.com/yichen0831/opencc-python> |
| packaging | 24.2 | Apache-2.0 OR BSD-2-Clause | <https://github.com/pypa/packaging> |
| psutil | 7.2.2 | BSD-3-Clause | <https://github.com/giampaolo/psutil> |
| pycaw | 20260927 | MIT | <https://github.com/AndreMiras/pycaw> |
| Pygments | 2.20.0 | BSD-2-Clause | <https://github.com/pygments/pygments> |
| pypinyin | 0.55.0 | MIT | <https://github.com/mozillazg/python-pinyin> |
| pywin32 | 310 | PSF-2.0 / BSD-3-Clause style | <https://github.com/mhammond/pywin32> |
| PyYAML | 6.0.3 | MIT | <https://github.com/yaml/pyyaml> |
| rich | 14.3.4 | MIT | <https://github.com/Textualize/rich> |
| setuptools | 75.8.1 | MIT | <https://github.com/pypa/setuptools> |
| shellingham | 1.5.4 | ISC | <https://github.com/sarugaku/shellingham> |
| sniffio | 1.3.1 | MIT OR Apache-2.0 | <https://github.com/python-trio/sniffio> |
| tokenizers | 0.22.2 | Apache-2.0 | <https://github.com/huggingface/tokenizers> |
| tqdm | 4.67.1 | MPL-2.0 AND MIT | <https://github.com/tqdm/tqdm> |
| typer | 0.24.2 | MIT | <https://github.com/fastapi/typer> |
| typing_extensions | 4.15.0 | PSF-2.0 | <https://github.com/python/typing_extensions> |

The versions are the ones used to build the exe.

## Installed only when running from source

`requirements.txt` installs these because faster-whisper and huggingface_hub depend on them, but the exe leaves them out: the app never uses them (it gives faster-whisper audio as NumPy arrays, never files, and downloads models with its own HTTP transfer loop).

| Package | Version | License | Source |
| --- | --- | --- | --- |
| [PyAV](https://github.com/PyAV-Org/PyAV), with FFmpeg 7.1.1 and its codec libraries | 15.1.0 | BSD-3-Clause; FFmpeg LGPL-3.0-or-later; x264, x265 GPL-2.0-or-later | <https://github.com/PyAV-Org/PyAV>, <https://github.com/PyAV-Org/pyav-ffmpeg> |
| hf-xet | 1.4.3 | Apache-2.0 | <https://github.com/huggingface/xet-core> |

## Speech recognition models (not included)

The models are not part of the app. Each one is downloaded from Hugging Face on request and is used under its own license, shown on the Models page:

| Model | License |
| --- | --- |
| Whisper tiny, base, small, medium, large v1/v2/v3, large-v3-turbo (CTranslate2 conversions of OpenAI Whisper) | MIT |
| Breeze ASR 25 and Breeze ASR 26 (MediaTek Research; CTranslate2 conversions by SoybeanMilk) | Apache-2.0 |
| Taiwan Tongues ASR CE (adi-gov-tw) | TRAIL v0.1 (TWM Responsible AI License) |

## GPL-3.0 components

PySide6-Fluent-Widgets is Copyright (c) zhiyiYo. It is used under the GNU General Public License v3.0, the same license as AppLiveCaption; its full text is in [LICENSE](LICENSE).

## Qt, PySide6 and PySideSix-Frameless-Window (LGPL-3.0)

The exe contains the Qt 6 libraries, Copyright (c) The Qt Company Ltd. and other contributors, and PySide6 and shiboken6, Copyright (c) The Qt Company Ltd. PySideSix-Frameless-Window is Copyright (c) zhiyiYo. They are used under the
[GNU Lesser General Public License v3.0](https://www.gnu.org/licenses/lgpl-3.0.html).
Qt's source code is available from <https://download.qt.io/official_releases/qt/> and PySide6's from <https://code.qt.io/cgit/pyside/pyside-setup.git/>.
Because AppLiveCaption's complete source code and build script are public, you can rebuild the exe with modified versions of these libraries.

## NVIDIA CUDA and cuDNN

The exe contains one NVIDIA file, cuDNN's loader `cudnn64_9.dll`, Copyright (c) NVIDIA Corporation, as included in CTranslate2's package.

The rest of NVIDIA's libraries for the GPU are not part of the app. When you click **Download** on the **NVIDIA GPU support** card (Models page), the app downloads NVIDIA's own packages from PyPI and keeps the DLLs it needs in the `cuda` folder next to `AppLiveCaption.exe`:

| Package | Version | Kept |
| --- | --- | --- |
| [nvidia-cublas-cu12](https://pypi.org/project/nvidia-cublas-cu12/) | 12.4.5.8 | cuBLAS (`cublas64_12.dll`, `cublasLt64_12.dll`) |
| [nvidia-cudnn-cu12](https://pypi.org/project/nvidia-cudnn-cu12/) | 9.1.0.70 | cuDNN (`cudnn_ops64_9.dll`, `cudnn_cnn64_9.dll`, `cudnn_graph64_9.dll`, `cudnn_heuristic64_9.dll`, `cudnn_engines_precompiled64_9.dll`, `cudnn_engines_runtime_compiled64_9.dll`) |
| [nvidia-cuda-nvrtc-cu12](https://pypi.org/project/nvidia-cuda-nvrtc-cu12/) | 12.4.127 | NVRTC (`nvrtc64_120_0.dll`, `nvrtc-builtins64_124.dll`) |

These libraries are provided by NVIDIA under the [NVIDIA CUDA Toolkit End User License Agreement](https://docs.nvidia.com/cuda/eula/) and the [cuDNN Software License Agreement](https://docs.nvidia.com/deeplearning/cudnn/latest/reference/eula.html). They are not open source.

On a GeForce GTX 900 series (Maxwell) GPU, the download also includes the engine for older GPUs (`cuda\legacy\ctranslate2.dll`, from this project's GitHub release `legacy-gpu-ct2-4.6.2`): [CTranslate2](https://github.com/OpenNMT/CTranslate2) 4.6.2 (MIT, license included in the download) built by this project with [tools/build_legacy_ctranslate2.ps1](tools/build_legacy_ctranslate2.ps1), with the same build steps and components as CTranslate2's own `ctranslate2.dll` and GPU code for Maxwell added.

## Python (PSF License Agreement)

The exe contains the Python runtime and parts of its standard library, used under the
[PSF License Agreement](https://docs.python.org/3.12/license.html).

Copyright (c) 2001, 2002, 2003, 2004, 2005, 2006, 2007, 2008, 2009, 2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023 Python Software Foundation; All Rights Reserved.

## PyInstaller bootloader

The exe starts through PyInstaller's bootloader, licensed under the GNU General Public License v2.0 or later with this exception:

> In addition to the permissions in the GNU General Public License, the authors give you unlimited permission to link or embed compiled bootloader and related files into combinations with other programs, and to distribute those combinations without any restriction coming from the use of those files. (The General Public License restrictions do apply in other respects; for example, they cover modification of the files, and distribution when not linked into a combined executable.)

## Inno Setup (installer)

The installer (`AppLiveCaption-<version>-Setup.exe`) and its uninstaller are made with [Inno Setup](https://jrsoftware.org/isinfo.php), used under the [Inno Setup License](https://jrsoftware.org/files/is/license.txt). They aren't part of the app itself or of the portable zip.

Copyright (C) 1997-2026 Jordan Russell. All rights reserved.
Portions Copyright (C) 2000-2026 Martijn Laan. All rights reserved.

## Optional Japanese voice

This build uses selected modules of pyopenjtalk-plus 0.4.1.post10 (MIT, Ryuichi Yamamoto and contributors), Open JTalk and HTS Engine. The Mei voice is by the MMDAgent Project Team, copyright 2009–2013 Nagoya Institute of Technology, Department of Computer Science, licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The unmodified voice, dictionary and binding notices are included in the voice component under htsvoice, dictionary and dist-info/licenses respectively.

## Optional Japanese native recordings

[Kanji alive](https://kanjialive.com/) provides the [word index](https://github.com/kanjialive/kanji-data-media/tree/e1e24d39fc43e839948a8c7e99743b0994dedad5) and [example recordings](https://media.kanjialive.com/examples_audio/audio-opus.zip) under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). The local library filters and deduplicates entries, indexes clips by written form and kana, trims silence and normalizes peaks. Downloads retain Opus audio. Earlier local builds use 24 kHz mono IMA ADPCM. Each entry retains its original file name.

Opus playback uses SoundFile 0.13.1 (BSD 3-Clause) and libsndfile (LGPL). See the SoundFile license and libsndfile COPYING file in the Windows build.


## Anki deck export

### genanki 0.13.1

https://pypi.org/project/genanki/0.13.1/

The MIT License

Copyright (c) 2017 Kerrick Staley.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

### cached-property 2.0.1

https://pypi.org/project/cached-property/2.0.1/

Copyright (c) 2015, Daniel Greenfeld
All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.

* Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.

* Neither the name of cached-property nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.


### chevron 0.14.0

https://pypi.org/project/chevron/0.14.0/

The MIT License (MIT)

Copyright (c) 2014 Noah Morrison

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



### frozendict 2.5.1

https://pypi.org/project/frozendict/2.5.1/

                   GNU LESSER GENERAL PUBLIC LICENSE
                       Version 3, 29 June 2007

 Copyright (C) 2007 Free Software Foundation, Inc. <https://fsf.org/>
 Everyone is permitted to copy and distribute verbatim copies
 of this license document, but changing it is not allowed.


  This version of the GNU Lesser General Public License incorporates
the terms and conditions of version 3 of the GNU General Public
License, supplemented by the additional permissions listed below.

  0. Additional Definitions.

  As used herein, "this License" refers to version 3 of the GNU Lesser
General Public License, and the "GNU GPL" refers to version 3 of the GNU
General Public License.

  "The Library" refers to a covered work governed by this License,
other than an Application or a Combined Work as defined below.

  An "Application" is any work that makes use of an interface provided
by the Library, but which is not otherwise based on the Library.
Defining a subclass of a class defined by the Library is deemed a mode
of using an interface provided by the Library.

  A "Combined Work" is a work produced by combining or linking an
Application with the Library.  The particular version of the Library
with which the Combined Work was made is also called the "Linked
Version".

  The "Minimal Corresponding Source" for a Combined Work means the
Corresponding Source for the Combined Work, excluding any source code
for portions of the Combined Work that, considered in isolation, are
based on the Application, and not on the Linked Version.

  The "Corresponding Application Code" for a Combined Work means the
object code and/or source code for the Application, including any data
and utility programs needed for reproducing the Combined Work from the
Application, but excluding the System Libraries of the Combined Work.

  1. Exception to Section 3 of the GNU GPL.

  You may convey a covered work under sections 3 and 4 of this License
without being bound by section 3 of the GNU GPL.

  2. Conveying Modified Versions.

  If you modify a copy of the Library, and, in your modifications, a
facility refers to a function or data to be supplied by an Application
that uses the facility (other than as an argument passed when the
facility is invoked), then you may convey a copy of the modified
version:

   a) under this License, provided that you make a good faith effort to
   ensure that, in the event an Application does not supply the
   function or data, the facility still operates, and performs
   whatever part of its purpose remains meaningful, or

   b) under the GNU GPL, with none of the additional permissions of
   this License applicable to that copy.

  3. Object Code Incorporating Material from Library Header Files.

  The object code form of an Application may incorporate material from
a header file that is part of the Library.  You may convey such object
code under terms of your choice, provided that, if the incorporated
material is not limited to numerical parameters, data structure
layouts and accessors, or small macros, inline functions and templates
(ten or fewer lines in length), you do both of the following:

   a) Give prominent notice with each copy of the object code that the
   Library is used in it and that the Library and its use are
   covered by this License.

   b) Accompany the object code with a copy of the GNU GPL and this license
   document.

  4. Combined Works.

  You may convey a Combined Work under terms of your choice that,
taken together, effectively do not restrict modification of the
portions of the Library contained in the Combined Work and reverse
engineering for debugging such modifications, if you also do each of
the following:

   a) Give prominent notice with each copy of the Combined Work that
   the Library is used in it and that the Library and its use are
   covered by this License.

   b) Accompany the Combined Work with a copy of the GNU GPL and this license
   document.

   c) For a Combined Work that displays copyright notices during
   execution, include the copyright notice for the Library among
   these notices, as well as a reference directing the user to the
   copies of the GNU GPL and this license document.

   d) Do one of the following:

       0) Convey the Minimal Corresponding Source under the terms of this
       License, and the Corresponding Application Code in a form
       suitable for, and under terms that permit, the user to
       recombine or relink the Application with a modified version of
       the Linked Version to produce a modified Combined Work, in the
       manner specified by section 6 of the GNU GPL for conveying
       Corresponding Source.

       1) Use a suitable shared library mechanism for linking with the
       Library.  A suitable mechanism is one that (a) uses at run time
       a copy of the Library already present on the user's computer
       system, and (b) will operate properly with a modified version
       of the Library that is interface-compatible with the Linked
       Version.

   e) Provide Installation Information, but only if you would otherwise
   be required to provide such information under section 6 of the
   GNU GPL, and only to the extent that such information is
   necessary to install and execute a modified version of the
   Combined Work produced by recombining or relinking the
   Application with a modified version of the Linked Version. (If
   you use option 4d0, the Installation Information must accompany
   the Minimal Corresponding Source and Corresponding Application
   Code. If you use option 4d1, you must provide the Installation
   Information in the manner specified by section 6 of the GNU GPL
   for conveying Corresponding Source.)

  5. Combined Libraries.

  You may place library facilities that are a work based on the
Library side by side in a single library together with other library
facilities that are not Applications and are not covered by this
License, and convey such a combined library under terms of your
choice, if you do both of the following:

   a) Accompany the combined library with a copy of the same work based
   on the Library, uncombined with any other library facilities,
   conveyed under the terms of this License.

   b) Give prominent notice with the combined library that part of it
   is a work based on the Library, and explaining where to find the
   accompanying uncombined form of the same work.

  6. Revised Versions of the GNU Lesser General Public License.

  The Free Software Foundation may publish revised and/or new versions
of the GNU Lesser General Public License from time to time. Such new
versions will be similar in spirit to the present version, but may
differ in detail to address new problems or concerns.

  Each version is given a distinguishing version number. If the
Library as you received it specifies that a certain numbered version
of the GNU Lesser General Public License "or any later version"
applies to it, you have the option of following the terms and
conditions either of that published version or of any later version
published by the Free Software Foundation. If the Library as you
received it does not specify a version number of the GNU Lesser
General Public License, you may choose any version of the GNU Lesser
General Public License ever published by the Free Software Foundation.

  If the Library as you received it specifies that a proxy can decide
whether future versions of the GNU Lesser General Public License shall
apply, that proxy's public statement of acceptance of any version is
permanent authorization for you to choose that version for the
Library.



## Alpha distribution

The Japanese dictionary, Mei voice, Kanji alive audio, speech models,
GPU libraries and discussion summary engine are separate downloads.
The core includes a short synthetic calibration sample and the Kanji alive
lookup index. See the Japanese pronunciation credits above. Optional summary
components include [llama.cpp](https://github.com/ggml-org/llama.cpp) and
[Qwen3-1.7B GGUF](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF).
The Anki desktop application, AnkiConnect and VB-CABLE are not bundled.
See SoundFile-LICENSE.txt and libsndfile-COPYING.txt for audio decoding.

## Optional VB-CABLE driver

[VB-CABLE](https://www.vb-cable.com/) is donationware from VB-Audio. Contributions are welcome.
Users can download the unmodified standard package directly from VB-Audio and launch its installer separately.
The driver is not part of the application license. See [VB-Audio's licensing and donation information](https://vb-audio.com/Services/licensing.htm).
Professional deployments where end users cannot identify or support VB-CABLE require appropriate licenses.
The additional A+B and C+D products are excluded.
