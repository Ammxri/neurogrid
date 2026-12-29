# NeuroGrid {{version}}

使用 NeuroGrid 进行的预检。不构成国家药品监督管理局（NMPA）法规意义上的符合性评价。

Pre-check with NeuroGrid. Not a conformity assessment within the meaning of NMPA regulations.

本发行版与 GitHub 上的发行版相同 / This release is the same as the GitHub release: {{github_release}}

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
| `neurogrid-{{version}}-py3-none-any.whl`, `neurogrid-{{version}}.tar.gz` | Wheel and source distribution |
| `SHA256SUMS`, `SHA256SUMS.sigstore.json` | Checksums of all release files and their keyless Sigstore signature |

离线安装包、说明文档和 PDF 生成浏览器安装程序见 GitHub 上的发行版 / The offline bundles, the documentation and the PDF browser
installer are on the GitHub release.

## Verify before use / 使用前核验

```
cosign verify-blob SHA256SUMS --bundle SHA256SUMS.sigstore.json --certificate-identity {{identity}} --certificate-oidc-issuer https://token.actions.githubusercontent.com
sha256sum --check --ignore-missing SHA256SUMS
```

签名者身份必须与 GitHub 发布说明中的身份一致 / The signer identity must equal the one in the GitHub release notes:
`{{identity}}`
