# 第三方许可说明（THIRD-PARTY-NOTICES）

> 本文件随安装包一起分发。版本号与许可证均为 2026-11-26 在构建环境里实测
> （各组件 `.dist-info/METADATA` 原文），不是从别处抄来的数字。
> 本产品自己的代码见 `LICENSE`（MIT）。

## §1 随包组件表

下表是安装包里实际包含的第三方组件。构建工具本身（PyInstaller、
altgraph、pip、setuptools）只在打包那台机器上运行，不进安装包，
不在此表；PyInstaller 的启动器（bootloader）例外，见 §4。

| 组件 | 实测版本 | 许可证 | 用途 / 说明 |
| --- | --- | --- | --- |
| faster-whisper | 1.2.1 | MIT | 本地语音识别引擎 |
| ctranslate2 | 4.9.0 | MIT | 本地翻译推理引擎 |
| onnxruntime | 1.32.0 | MIT | 翻译模型的推理后端；随包附带它自己的 `ThirdPartyNotices.txt`（见 `onnxruntime/` 目录） |
| av（PyAV） | 16.0.1 | BSD-3-Clause | 视频/音频解码；但它自带的 FFmpeg 库另计，见 §3 |
| sentencepiece | 0.2.3 | Apache-2.0 | 翻译模型的分词 |
| huggingface_hub | 2.4.0 | Apache-2.0 | 模型缓存管理（本产品只读本地模型，不联网下载） |
| tokenizers | 0.23.3 | Apache-2.0 | 分词器后端 |
| numpy | 2.5.5 | BSD-3-Clause / 0BSD / MIT / Zlib / CC0-1.0（混合） | 数值计算 |
| tqdm | 4.70.1 | MPL-2.0 与 MIT | 进度条 |
| click | 8.5.1 | BSD-3-Clause | 命令行解析（faster-whisper 的依赖） |
| filelock | 4.2.10 | MIT | 缓存文件锁 |
| flatbuffers | 25.12.19 | Apache-2.0 | onnxruntime 的依赖 |
| fsspec | 2026.9.0 | BSD-3-Clause | 文件系统抽象（huggingface_hub 的依赖） |
| h11 | 0.16.0 | MIT | HTTP 协议层（huggingface_hub 的依赖） |
| httpcore / httpx | 2.16.2 | BSD-3-Clause | HTTP 客户端（huggingface_hub 的依赖） |
| idna | 3.20 | BSD-3-Clause | 域名编码 |
| packaging | 26.3 | Apache-2.0 或 BSD-2-Clause | 版本号解析 |
| protobuf | 7.36.2 | 3-Clause BSD License | onnxruntime 的依赖 |
| PyYAML | 6.0.3 | MIT | 配置解析 |
| truststore | 0.10.5 | MIT | 系统证书读取 |
| typing_extensions | 4.16.0 | PSF-2.0 | 类型标注兼容 |
| tkinterdnd2 | 0.7.0 | MIT | 窗口里的文件拖放；它依赖的 tkdnd 见 §5 |

注：`hf-xet`（Apache-2.0）曾是 huggingface_hub 的可选依赖，2026-11-26
的瘦身实测确认本产品运行时用不到它，已从安装包里排除，不在上表。

## §2 模型

| 模型 | 来源 | 许可证 | 说明 |
| --- | --- | --- | --- |
| faster-whisper `base`（语音识别权重） | Systran 的 faster-whisper 模型仓库（CT2 转换版） | MIT | 首次使用随模型包提供，不再联网下载 |
| Helsinki-NLP `opus-mt-en-zh`（英译中权重） | OPUS-MT 原生 Marian 包 `opus-2020-07-17.zip`，本地转为 CTranslate2 INT8（81.68 MiB） | **CC-BY-4.0** | 模型卡上写的是 Apache-2.0，但原生包里的 LICENSE 原文是 CC-BY-4.0，以包内 LICENSE 为准；商用可以，须署名。署名：翻译模型来自 Helsinki-NLP 的 OPUS-MT 项目（opus-mt-en-zh），依 CC-BY-4.0 许可使用。原始 LICENSE 文件保留在模型目录里，模型包里原样附带。 |

## §3 FFmpeg 专节：包里为什么有 GPL 的东西

先把结论放在前面：**本产品没有捆绑 `ffmpeg.exe` 或系统 ffmpeg**，
视频解码走的是 PyAV（`av`）自带的 FFmpeg 库。但 PyAV 的官方 wheel 里
自带了两套 GPL 许可的编解码库，删不掉——

- `libx264`（.so.165，GPLv2+）：H.264 视频编码器
- `libx265`（.so.215，GPLv2+）：H.265/HEVC 视频编码器

实测：在 Linux 与 Windows 的 PyAV 16.0.1 wheel 里都有这两个库
（`av.libs/` 目录下）。删掉它们，`import av` 直接失败，解码全灭，
所以只能保留并披露，不能假装它们不在。这是上游 PyAV wheel 的既有
做法，不是本产品新加的。

随包附带 `GPL-2.0.txt`（GPLv2 全文）。x264 与 x265 均未修改。
源码获取方式：

- x264：https://code.videolan.org/videolan/x264
- x265：https://bitbucket.org/multicoreware/x265_git
- FFmpeg：https://ffmpeg.org/download.html

想要一个完全不含 GPL 组件的版本，可以用源码安装方式（见 README
的开发者安装一节），自行换用不含 x264/x265 的 FFmpeg 构建。

## §4 包内其他二进制

- **PyInstaller bootloader**：安装包的启动器由 PyInstaller 生成，
  适用 GPLv2+，但附带 bootloader 例外（用它打包自己的程序不需要
  把自己的程序也改成 GPL）。PyInstaller 本身只在打包机上运行。
- **Intel OpenMP 等运行库**：onnxruntime 与 numpy 自带的第三方运行库，
  许可说明见 onnxruntime 目录下的 `ThirdPartyNotices.txt`。
- **微软运行库 / 系统库**：Windows 与 macOS 安装包里如有系统运行库，
  遵循各系统自己的再分发条款。

## §5 拖放组件的许可原文

- **tkinterdnd2 0.7.0**：MIT 许可，许可原文见安装包内
  `tkinterdnd2-0.7.0.dist-info/licenses/`（构建时随包附带）。
- **tkdnd**（tkinterdnd2 依赖的 Tcl 扩展）：BSD 风格许可，
  许可原文见安装包内 `tkdnd` 相关目录。

## §6 源码索取说明

本产品自己的代码（`LICENSE`，MIT）与上述第三方组件的源码获取方式：

- 本产品源码：随购买提供安装说明里写明的渠道获取；MIT 许可下可自由
  使用、修改与再分发，但购买内容本身是打包好的成品、安装说明与答疑，
  不是源码买断。
- GPL 组件（x264、x265）的源码地址见 §3；FFmpeg 各库的源码见
  https://ffmpeg.org/download.html。书面索取：按 §3 地址自行下载即
  可获得对应源码，无需另行联系。
