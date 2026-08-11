# 双粒度隐私保护 AMI 访问

本仓库提供以下论文的协议原型、实验脚本、归档结果及论文图表：

> **Dual-Granularity Privacy-Preserving AMI Access for Aggregate Verification and Bounded Record Inspection**

新运行结果写入 `outputs/`，不会覆盖归档测量数据。

## 环境安装

建议使用 Python 3.12 或更高版本。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

运行测试并核验归档结果：

```bash
make test
make verify-reference
```

## 数据集

实验使用 UCI
[`ElectricityLoadDiagrams20112014`](https://doi.org/10.24432/C58C86) 数据集，
许可证为 CC BY 4.0。

- 文件名：`electricityloaddiagrams20112014.zip`
- SHA-256：`f6c4d0e0df12ecdb9ea008dd6eef3518adb52c559d04a9bac2e1b81dcfc8d4e1`

仓库不重复分发 UCI 数据。下载并校验后，可将文件放在
`data/electricityloaddiagrams20112014.zip`，也可以在命令中传入绝对路径。

## 复现论文图表

直接使用归档 CSV 重建六幅图：

```bash
make paper-figures
```

加入 UCI 原始数据后，可同时重建观测性案例图：

```bash
make paper-figures-with-data \
  DATASET=/绝对路径/electricityloaddiagrams20112014.zip
```

新生成的文件位于 `outputs/paper_artifacts/`。论文实际使用的图表保存在
`paper_artifacts/`，每幅图的数据来源见
[docs/RESULTS_PROVENANCE.md](docs/RESULTS_PROVENANCE.md)。

## 运行实验

快速功能检查：

```bash
make quick
```

完整实验：

```bash
make full \
  DATASET=/绝对路径/electricityloaddiagrams20112014.zip \
  OUTPUT=outputs/full_run
```

完整入口覆盖 2048/3072-bit Paillier、50 至 10,000 个 meter、ad-hoc 与
periodic 两类释放路径、生命周期操作和八类直接误用测试。运行时间取决于
本地硬件。

## 目录结构

```text
src/                    协议与 AMI 评估模块
scripts/                实验、绘图和核验入口
tests/                  正确性、安全、生命周期与绘图测试
data/                   数据集说明与校验值
results/reference_run/  归档测量与派生结果
paper_artifacts/         论文使用的图表
docs/                   实验与结果溯源说明
```

## 结果边界

- UCI 数据不包含需求响应调度、干预、合同、馈线拓扑或故障标签。基线与观测
  窗口的差值仅用于验证加密恢复，不代表因果性响应或结算结果。
- 前 361 个活跃客户来自观测数据；更大规模采用确定性轨迹扩展，映射记录在
  `trace_population_map.csv`。
- 时延为本地原型结果，不含 WAN、数据库持久化、HSM、排队和现场 SLA。
- 系统对比图采用统一序列化口径核算，不是四个独立实现的运行时测试。

## 引用与许可

引用信息见 `CITATION.cff`。

本仓库公开用于学术审阅与复现核查，但未采用开源许可证。作者代码与实验材料
仍为 **All Rights Reserved**。UCI 数据及第三方软件继续适用各自许可证，详见
`THIRD_PARTY_NOTICES.md`。
