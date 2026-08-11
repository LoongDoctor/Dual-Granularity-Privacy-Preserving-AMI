# 数据目录

正式实验使用 UCI ElectricityLoadDiagrams20112014，DOI `10.24432/C58C86`。

请将数据压缩包命名为：

```text
electricityloaddiagrams20112014.zip
```

并放在当前目录，或在运行脚本时传入绝对路径。

论文归档使用的 SHA-256 记录在 `DATASET_CHECKSUM.txt`。

`fixture/synthetic_uci_format_fixture.txt` 仅用于解析器和流程测试；其结果会标记为 `publication_eligible=false`，不得作为论文真实实验结果。
