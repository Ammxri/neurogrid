# NeuroGrid {{version}}

使用 NeuroGrid 进行的预检。不构成国家药品监督管理局（NMPA）法规意义上的符合性评价。

Pre-check with NeuroGrid. Not a conformity assessment within the meaning of NMPA regulations.

> Draft written by the release workflow. The project owner reviews and edits it before publishing it.
> 本说明由发布流程生成草稿，由项目负责人审阅并修改后发布。

## Fixed in this version / 本版本修复的问题

- BrainVision recordings whose header writes the unit as `μV` with a Greek mu (U+03BC), as `uv`, or with a unit
  NeuroGrid does not know: `check` took the values as V instead of µV, so the amplitudes were too large by a factor
  of 1,000,000, and so did `convert` in data it had to write anew instead of copying (for example when header and
  data file have different names). Versions 0.1.0 and 0.2.0 are affected. Results of `check` and converted files of such recordings should be created again.
  The usual spellings `µV` (U+00B5), `uV`, `mV` and `V` were read correctly.
  / BrainVision 记录的文件头若将单位写作带希腊字母 μ（U+03BC）的 `μV`、写作 `uv`，或使用 NeuroGrid 无法识别的单位：`check`
  将数值按 V 而不是 µV 读取，幅值因此偏大 1,000,000 倍；`convert` 在无法直接复制而需要重新写入数据时（例如文件头与数据文件名称不同）也是如此。0.1.0 版和
  0.2.0 版受影响。此类记录的 `check` 结果和转换后的文件应重新生成。常见写法 `µV`（U+00B5）、`uV`、`mV` 和 `V` 的读取一直正确。
- `convert` now lists such a recording as not converted if the unit is unknown and the data would have to be written
  anew. / 如果单位无法识别且数据需要重新写入，`convert` 现在会将该记录列为未转换。

## Files / 文件

| File | Content |
|---|---|
| `neurogrid-{{version}}-offline-win_amd64.zip` | Offline bundle for Windows 10/11 x64: interpreter, uv, wheels, documentation, notices, installer |
| `neurogrid-{{version}}-offline-linux_x86_64.tar.gz` | Offline bundle for Linux x86_64 with glibc 2.28 or newer |
| `neurogrid-{{version}}-py3-none-any.whl`, `neurogrid-{{version}}.tar.gz` | Wheel and source distribution |
| `THIRD_PARTY_NOTICES.txt` | Licences of every redistributed component |
| `install_pdf_browser.py` | Installer of the separate PDF browser (Chrome Headless Shell; not distributed by NeuroGrid) |
| `SHA256SUMS`, `SHA256SUMS.sigstore.json` | Checksums of all files and their keyless Sigstore signature |

## Verify before use / 使用前核验

On a connected machine / 在联网计算机上：

```
cosign verify-blob SHA256SUMS --bundle SHA256SUMS.sigstore.json \
  --certificate-identity {{identity}} \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
sha256sum --check --ignore-missing SHA256SUMS
```

Windows: `(Get-FileHash <file> -Algorithm SHA256).Hash.ToLower()` must equal the line in `SHA256SUMS`.

Signer identity / 签名者身份：`{{identity}}`. The installers print the identity they verified
(`signature verified: …`) and each bundle's `README.txt` names it; both must equal this one, which this release
page publishes outside the archive. 安装程序在核验后显示的身份以及安装包 `README.txt` 中写明的身份都必须与此处一致；
只有本发布页面上的身份在安装包之外公布。

Each offline bundle also carries its own signed `SHA256SUMS`. Its installer checks every file and stops unless the
signature was verified with cosign or `-SkipSignatureCheck` / `--skip-signature-check` confirms the check above.
每个离线安装包都带有自己的已签名 `SHA256SUMS`；安装程序逐一核对文件；只有用 cosign 核验了签名，或用 `-SkipSignatureCheck` / `--skip-signature-check` 确认已完成上述核验时，才会继续安装。

## Install / 安装

- Offline / 离线：`README.txt` in the bundle and `docs/installation.html`.
- Source / 源代码：https://github.com/{{repository}}/tree/v{{version}}

## Known limits / 已知限制

- `check` takes values without a unit, or with an unknown one, as µV and does not report it in this version.
  / 单位缺失或无法识别时，`check` 按 µV 读取数值，本版本不会就此给出提示。
- Platforms: Windows 11 is verified locally. In the CI the offline bundle is verified on Windows Server (Windows
  PowerShell 5.1 and PowerShell 7), Debian 12, Ubuntu 22.04 and Ubuntu 24.04, and the test suite with Python
  3.11–3.13 on Windows Server and Ubuntu 24.04; the CI does not run the test suite on Debian 12 and Ubuntu 22.04.
  Windows 10, PowerShell 7 on Windows 11 and Ubuntu releases after 24.04 are not verified; other Linux
  distributions and ARM64 are not supported.
  / 平台：Windows 11 已在本地验证。离线安装包已在 CI 中于 Windows Server（Windows PowerShell 5.1 和 PowerShell 7）、
  Debian 12、Ubuntu 22.04 和 Ubuntu 24.04 上验证，测试套件已在 CI 中用 Python 3.11–3.13 于 Windows Server 和
  Ubuntu 24.04 上验证；CI 不在 Debian 12 和 Ubuntu 22.04 上运行测试套件。
  Windows 10、Windows 11 上的 PowerShell 7 以及 24.04 之后的 Ubuntu 版本未验证；其他 Linux 发行版和 ARM64 不受支持。
- PDF reports need the separate Chrome Headless Shell (`install_pdf_browser.py`) and, on Linux, system libraries.
  / PDF 报告需要单独的 Chrome Headless Shell（`install_pdf_browser.py`），在 Linux 上还需要系统库。
- Linux bundle: the bundled Python lacks the `dbm.ndbm` module (`_dbm`, Berkeley DB licence; recorded in
  `BUNDLE.json`); NeuroGrid does not use it. / Linux 安装包内置的 Python 不含 `dbm.ndbm` 模块（`_dbm`，Berkeley DB 许可证，记录在 `BUNDLE.json` 中）；NeuroGrid 不使用该模块。
- Windows: the install folder path must be short (Windows limits paths of programs and of some modules even with
  long paths enabled); the installer names the limit. / Windows：安装文件夹路径须较短，安装程序会给出上限。
- Operating system services such as virus scanners or cloud sync are not controlled by NeuroGrid.
  / 病毒扫描程序或云同步等操作系统服务不受 NeuroGrid 控制。
