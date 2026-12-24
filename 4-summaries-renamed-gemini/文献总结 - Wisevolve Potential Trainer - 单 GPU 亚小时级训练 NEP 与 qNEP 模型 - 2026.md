# 文献总结 - Wisevolve Potential Trainer：单 GPU 亚小时级训练 NEP 与 qNEP 模型 - 2026

---

## 文献基本信息

- **英文标题**：Wisevolve Potential Trainer: Sub-Hour Training of NEP and qNEP Models on a Single GPU
- **DOI**：原文未提供
- **作者**：Hekai Bu, Zheyong Fan
- **作者单位**：
    - 1. Wisevolve, Jinzhou, P. R. China
    - 2. College of Physical Science and Technology, Bohai University, Jinzhou 121013, P. R. China
- **期刊**：原文未提供（arXiv 预印本：`arXiv:2612.21088v1 [physics.comp-ph]`）
- **日期**：投稿 2026-12-13（arXiv 预印本日期）；返修 原文未提供；接收 原文未提供；在线发表 原文未提供
- **数据与代码链接**：`https://github.com/Wisevolve/Wisevolve-Potential-Trainer`

---

## 论文内容详细总结

### 研究背景与目的

- **研究背景**：机器学习原子间势（MLIPs）能够以远低于第一性原理的计算成本逼近第一性原理能量和力，从而支持更大体系、更长时间尺度的分子动力学（MD）模拟 [1]。通用势函数（如 MACE-MP-0 [2]、MatterSim [3]、NEP89 [4]）通常在包含海量构型与成分的大规模数据集（如 MPtrj 约 160 万构型 [5]、OMat24 约 1.18 亿构型 [6]）上训练，每个 epoch 均需遍历全部训练集，计算开销极大。
- **现有训练方案的局限**：
    - 神经演化势（NEP）[7] 及其带动态电荷的扩展模型 qNEP [13] 传统上在 GPUMD [15, 16] 中采用可分离自然演化策略（SNES）[14] 进行无梯度优化，每步需评估候选参数种群的损失，在大规模数据集上训练耗时较长。
    - 现有的基于解析梯度的 NEP 训练实现（如 CUDA 实现的 GNEP [17] 和基于 PyTorch 两阶段训练的 TorchNEP [18]）均仅限于标准 NEP 框架，不支持 qNEP 的梯度训练（需对静电能贡献及 Born 有效电荷（BEC）响应关于模型参数求导）。
- **研究目的**：开发基于 CUDA 原生实现的 Wisevolve Potential Trainer（WPT），实现对 NEP 和全部三种 qNEP 模式的单 GPU 高效解析梯度训练（支持 BEC 拟合），系统评估批量大小、权重衰减及不同 GPU 架构下的训练效率与精度，并基于扩展后的 NEP89 数据集训练通用势函数 NEP89-WPT，验证其在 Matbench Discovery 基准测试与液态水 MD 模拟中的表现。

---

### 研究方法

#### 1. NEP 与 qNEP 理论模型

- **NEP4 局部能量模型**：原子局域环境由基于 Chebyshev 多项式与平滑截断函数的径向描述符 $d_n^i$ 和基于球谐矩的角向三体/高阶描述符 $d_{n\ell}^i$ 构成（复杂度的线性标度）；缩放后的描述符向量 $\mathbf{x}^i$ 输入单隐藏层前馈神经网络（激活函数为 $\tanh$），输出原子位点能量 $U_i$，局部总能 $E_{s,0} = \sum_{i=1}^{N_s} U_i$。
- **qNEP 动态电荷与静电模型**：同一隐藏层另设电荷输出分支，预测原始电荷 $\widehat{q}_i$，经均值扣除投影 $\mathbf{q} = P\widehat{\mathbf{q}}$ 确保电中性（$\sum_{i=1}^{N_s} q_i = 0$）。采用 Ewald 分解计算三维周期性体系的静电能，包含实空间 $E_{\text{r}}$、倒空间 $E_{\text{k}}$ 和自能修正 $E_{\text{self}}$；通过二元系数 $(\chi_{\text{r}}^{(m)}, \chi_{\text{s}}^{(m)})$ 支持三种 qNEP 模式：模式 1 $(1,1)$、模式 2 $(0,0)$、模式 3 $(0,1)$。
- **BEC 张量计算**：利用局域原始电荷对相对位移的导数 $\mathbf{g}_e = \nabla_{\mathbf{r}_e} \widehat{q}_{i_e}$ 构建未缩放 BEC 张量 $\mathbf{Z}_i^{(0)}$（自动满足声学求和规则 $\sum_{i=1}^{N_s} \mathbf{Z}_i = \mathbf{0}$），并引入跨构型共享的可训练介电缩放因子 $\gamma = \sqrt{\epsilon_\infty}$ 得到 $\mathbf{Z}_i = \gamma \mathbf{Z}_i^{(0)}$。

#### 2. 损失函数、解析梯度与优化器

- **多目标损失函数**：小批量总损失 $\mathcal{L}_{\mathcal{B}} = \mathcal{L}_E + \mathcal{L}_F + \mathcal{L}_V + \mathcal{L}_Q + \mathcal{L}_Z$，分别对应每原子能量、原子受力、每原子维里、原始总电荷约束（参考值 $Q_s^{\text{ref}} = 0$）与 BEC 张量（NEP 仅含前三项）。
- **解析梯度与方向导数合并**：利用损失灵敏度 $\boldsymbol{\rho}_Y = \nabla_{\mathbf{y}_Y} \mathcal{L}_{\mathcal{B}}$，将力与维里对能量梯度的贡献合并为单个方向导数算符 $\mathcal{D}_s$，避免显式构造完整预测 Jacobian 矩阵和描述符空间 Hessian 矩阵；对于 qNEP，进一步推导了静电能（以对称静电 Hessian $K_m$ 及其方向导数 $K_{\mathcal{D}_s}$ 表示）、总电荷约束及 BEC 损失对网络参数、描述符系数与 $\gamma$ 的解析梯度。
- **优化与 GPU 实现**：采用 AdamW 优化器（默认 $\beta_1 = 0.9$、$\beta_2 = 0.999$、$\epsilon = 10^{-8}$）配合学习率高原调度器（衰减因子 0.7，耐心值 15 epochs）、指数移动平均参数（$\tau = 0.99$）及全局能量偏置 $b^{(1)}$ 的单独校准；前向计算、解析求导、梯度累加及参数更新全部驻留单张 GPU 上执行，并支持导出 GPUMD 兼容格式。

#### 3. 基准测试与模拟设置

- **超参数敏感性测试**：在 MB-pol 水数据集（1,250 训练构型，103,352 测试构型）上测试 9 种批量大小（1–256）与 7 种权重衰减（0–$5 \times 10^{-3}$）共 63 种组合，采用两阶段训练计划（每阶段 400 planned epochs）。
- **跨体系与跨 GPU 基准**：在 19 个材料数据集（124–9,615 构型）上于 RTX 5090 进行 100 epoch 吞吐量测试与 44 组两阶段拟合（耗时 < 1 小时），并在 RTX 3060 Ti 与 RTX 4090 上重复 100 epoch 吞吐量对比。
- **qNEP 与通用势训练**：在 SCAN 水数据集（1,388 训练 / 500 验证构型，其中 164 / 30 个含 BEC 标签）上训练三种 qNEP 模式；在原始 NEP89 数据集（537,641 构型，约 1,800 万原子）上以批量大小 64–2048 训练 100 epochs；随后从 OMat24 采样补充 74,485 个构型（扩展至约 60 万构型、覆盖全部 89 种元素，补齐 Ne 与 Ar），训练 NEP89-WPT（约 190 万参数）。
- **性能评估与水 MD 模拟**：使用 Wisevolve Potential Engine (WPE) [55] 在单张 RTX 5090 上评估 NEP89-WPT 的 Matbench Discovery 指标（减去 PBE D3(BJ) 色散项并与 MP 参考能量对齐），并在 GPUMD + WPE 中对 24,576 个原子的液态水体系开展 300 K 下的经典 MD（CMD，400 ps）和 32 珠路径积分 MD（PIMD，30 ps），对比径向分布函数（RDF）。

---

### 主要结果

#### 1. 批量大小与权重衰减规律（MB-pol 水）

- 批量大小超过 4 后，测试集力 RMSE 随批量增大而上升，且时间收益递减（权重衰减 $10^{-4}$ 时，批量 4→16 训练时间从 22.2 min 降至 8.5 min，测试力 RMSE 从 37.9 升至 42.0 meV/Å；批量 128 与 256 均约 5.1 min，力 RMSE 分别为 57.8 与 66.0 meV/Å）。
- 小批量且弱正则化（批量 1、权重衰减 0）虽训练误差低且测试力 RMSE 为 41.2 meV/Å，但存在高达 16.5 eV/Å 的个别极大测试力误差（过拟合）；适当权重衰减（$2 \times 10^{-3}$ 至 $3.5 \times 10^{-3}$）可显著抑制极端误差（大于 1 eV/Å 的力误差绝对值之和 $\sum|\Delta F|$ 在批量 4 时由 122.0 eV/Å 降至 50.2 eV/Å）。最终选定批量 8、权重衰减 $3 \times 10^{-3}$（训练 13.3 min，测试力 RMSE 42.9 meV/Å，记为 NEP-WPT）。

#### 2. 多材料体系与不同 GPU 架构性能

- **单卡吞吐量与精度**：RTX 5090 上 114 组 100 epoch 运行中 113 组每 epoch 平均耗时 < 5 s，100 组 < 1 s；44 组两阶段拟合均在 1 小时内完成，最长耗时 46.3 min，训练集能量与力 RMSE 中位数分别为 0.8 meV/atom 和 46.6 meV/Å。
- **GPU 架构对比**：批量大小为 4 时，RTX 3060 Ti 平均吞吐量达 RTX 4090 的 72%、RTX 5090 的 82%；批量大小为 128 时，RTX 4090 和 RTX 5090 的平均吞吐量分别为 RTX 3060 Ti 的 2.2 倍和 2.4 倍，且在批量 64 与 128 时 RTX 4090 与 RTX 5090 的平均吞吐量差异小于 7%。

#### 3. qNEP 训练结果（SCAN 水）

- 三种 qNEP 模式在单张 RTX 5090 上训练耗时均为 27.0–27.9 min。
- **WPT qNEP2** 取得最低验证集力、维里与应力 RMSE：力 RMSE 62.3 meV/Å（低于已发表 SNES qNEP2 的 70.3 meV/Å）、应力 RMSE 110.6 MPa（低于 SNES qNEP2 的 204.5 MPa）、能量 RMSE 0.9 meV/atom（SNES qNEP2 为 0.8 meV/atom），且在 194 个 BEC 标注构型上 H 与 O 的 BEC RMSE 分别为 $36.3 \times 10^{-3}\ e$ 与 $57.2 \times 10^{-3}\ e$（低于 SNES qNEP2 的 $39.0 \times 10^{-3}\ e$ 与 $60.0 \times 10^{-3}\ e$）。

#### 4. 原始 NEP89 训练与 NEP89-WPT 基准测试

- **原始 NEP89（100 epochs）**：批量 512、1024、2048 均在 1 小时内完成；批量 512 耗时 37.6 min，最优检查点 NEP89-B512 的训练集能量、力、维里 RMSE 分别为 48.4 meV/atom、375.1 meV/Å、95.4 meV/atom，均低于原始 NEP89 参考值（58.1 meV/atom、401.6 meV/Å、100.4 meV/atom）。
- **NEP89-WPT**：在约 60 万构型的扩展训练集上能量、力、维里 RMSE 分别为 28.9 meV/atom、283.0 meV/Å、64.6 meV/atom。在 Matbench Discovery 中，CPS 为 0.579，CDS 为 0.609（CPU 耗时 19.5 s），在对比模型中取得最高的 CMDS（0.825）与最短的 MD 模拟壁钟时间（6.8 min）。
- **液态水 MD 模拟**：NEP89-B512 在 RTX 5090 上运行 400 ps CMD 与 30 ps PIMD 分别耗时 8.0 min（图 1(f) 标注 8.02 min）与 15.2 min（图 1(f) 标注 15.20 min）；NEP89-B512、NEP-WPT 和 NEP89-WPT 均在整个模拟过程中保持轨迹稳定，并复现了实验 O-O、O-H 和 H-H RDF 的主要特征。

---

### 讨论与结论

- 作者成功开发并验证了 CUDA 原生的单 GPU 势函数训练软件 WPT，首次将解析小批量梯度与片上参数更新扩展至全部三种 qNEP 动态电荷模式及 BEC 拟合。
- 合理搭配小批量大小与 AdamW 权重衰减可在保证亚小时级单卡训练速度的同时有效抑制过拟合导致的极端力误差。
- 基于 WPT 训练并在 WPE 上推理的通用势函数 NEP89-WPT 在保持高轨迹保真度（CMDS = 0.825）的同时实现了当前报道的最快 MD 模拟速度（6.8 min），在液态水 CMD 与 PIMD 模拟中也展现出良好的稳定性与结构精度。

---

## 章节翻译

### 摘要

为多样化的成分与结构训练机器学习原子间势往往需要庞大的参考数据集和大量的计算时间。我们提出了 Wisevolve Potential Trainer（WPT），这是一款用于训练神经演化势（NEP）和带动态电荷的神经演化势（qNEP）的 CUDA 原生软件。对于每个小批量（mini-batch），WPT 在 GPU 上评估损失、计算其解析梯度并更新模型参数。在单张 RTX 5090 上，横跨 19 个数据集的 44 组选定 NEP 拟合各自最多耗时 46.3 min。在带有 Born 有效电荷标签的水数据上，训练三种 qNEP 模式中的每一种均耗时不到 30 min。在同一块 GPU 上，以 512 的批量大小在原始 NEP89 数据集（537,641 个构型）上完成 100 个 epoch 仅需 37.6 min。随后，我们扩展了该数据集以拓宽其化学覆盖范围，并训练了一个独立的模型 NEP89-WPT。在 Matbench Discovery 分子动力学基准测试中对比的各模型里，NEP89-WPT 取得了最高的综合分子动力学得分（0.825）以及最短的报道模拟时间（6.8 min）。

---

### I. 引言

机器学习原子间势以显著更低的计算成本逼近第一性原理能量和力，从而能够对更大体系进行更长时间尺度的分子动力学（MD）模拟 [1]。通用势函数，例如 MACE-MP-0 [2]、MatterSim [3] 和 NEP89 [4]，在规模庞大且多样化的数据集上训练，以描述广泛的成分和结构。例如，Materials Project Trajectory（MPtrj）[5] 和 Open Materials 2024（OMat24）[6] 数据集分别包含约 160 万和 1.18 亿个构型。由于每个 epoch 都需要完整遍历一次训练集，在此规模下拟合势函数在计算上可能十分昂贵。

在这些通用势函数中，NEP89 [4] 基于神经演化势（NEP）框架 [7]。NEP 将总势能表示为原子位点能量之和。每个位点能量由一个单隐藏层前馈神经网络根据局域原子环境的径向和角向描述符进行预测。NEP 模型已被应用于广泛的材料研究问题，包括非晶二氧化硅中的热输运 [8]、单层富勒烯网络的力学变形 [9]、钨中的辐照损伤 [10]、无机卤化物钙钛矿中的结构相变 [11] 以及石榴石电解质中的锂离子输运 [12]。为了描述电荷重分布及相关的长程静电相互作用，带动态电荷的神经演化势（qNEP）[13] 通过预测依赖于环境的部分电荷并利用其评估显式静电能项，从而扩展了 NEP。该电荷模型还能够计算 Born 有效电荷（BEC）张量，后者定量描述极化对原子位移的响应。

NEP 和 qNEP 可以使用 Graphics Processing Units Molecular Dynamics（GPUMD）软件包 [15, 16] 中实现的可分离自然演化策略（SNES）[14] 进行训练。SNES 根据一组候选参数集的损失值来更新搜索分布。在每次迭代中为该种群评估损失会使大型参考数据集上的拟合非常耗时。基于梯度的拟合则利用当前参数值处的损失梯度来指导每次更新。解析梯度已被用于在基于 CUDA 的梯度优化 NEP（GNEP）实现 [17] 以及使用 PyTorch 和两阶段训练流程的 TorchNEP [18] 中训练 NEP。然而，这两种实现均局限于标准 NEP 框架，不支持 qNEP 的梯度训练。将基于梯度的训练扩展到 qNEP 需要将静电对能量、力和维里的贡献关于模型参数求导，包括它们对预测电荷的依赖关系。拟合参考 BEC 还需要对预测的极化响应求参数导数。

我们提出了 Wisevolve Potential Trainer（WPT），这是一种面向 NEP 和 qNEP 的基于梯度的训练的 CUDA 实现。WPT 将力和维里对损失梯度的贡献合并在单个方向导数中，并支持在全部三种 qNEP 模式中进行 BEC 拟合。GPU 执行前向计算、解析微分和参数更新。我们在 19 个数据集和三款 GPU 型号上对单 GPU NEP 训练进行了基准测试，在水数据上训练了 qNEP 模型，并在原始 NEP89 数据集上测试了大规模训练。我们在扩展数据集上训练了 NEP89-WPT，并在 Matbench Discovery 上对其进行了评估。对于 MD 基准测试，我们运行了 NEP89-WPT 并报告了综合分子动力学得分（CMDS）。我们将来自经典 MD（CMD）和路径积分 MD（PIMD）的液态水径向分布函数（RDFs）与实验进行了对比。

---

### II. 理论与 GPU 实现

#### A. NEP 方法

在 NEP4 中，每个原子的位点能量被表示为局域原子环境径向和角向描述符的函数 [16, 19]。对于包含 $N_s$ 个原子的构型 $s$，晶胞矩阵 $\mathbf{H}_s$ 的列向量为晶胞矢量。设 $\mathbf{r}_{ij} = \mathbf{r}_j - \mathbf{r}_i$ 表示从原子 $i$ 到其近邻 $j$ 的相关周期性镜像的位移。距离 $r_{ij} = \|\mathbf{r}_{ij}\|_2$ 与单位方向 $\widehat{\mathbf{r}}_{ij} = \mathbf{r}_{ij}/r_{ij}$ 进入描述符的构建。径向描述符分量通过对径向截断半径 $r_{\text{c}}^{\text{R}}$ 内的近邻求和径向函数得到，

$$
d_n^i = \sum_{j \neq i} g_n^{\text{R}}(r_{ij}), \tag{1}
$$

其中 $0 \le n \le n_{\max}^{\text{R}}$。

径向与角向描述符中使用的径向函数均表示为基函数的线性组合。令 $X \in \{\text{R}, \text{A}\}$ 分别表示径向通道和角向通道。对于种类为 $I$ 的中心原子与种类为 $J$ 的近邻原子，

$$
g_n^X(r_{ij}) = \sum_{k=0}^{N_{\text{bas}}^X} c_{nk}^{IJ,X} f_k^X(r_{ij}), \tag{2}
$$

其中 $c_{nk}^{IJ,X}$ 是通道 $X$ 中有序物种对 $I, J$ 的可训练展开系数。两个通道各自拥有独立的展开系数集、截断半径 $r_{\text{c}}^X$、最大描述符阶数 $n_{\max}^X$ 和基函数展开阶数 $N_{\text{bas}}^X$。基函数展开包含 $N_{\text{bas}}^X + 1$ 项。基函数由第一类 Chebyshev 多项式 $T_k$ 与平滑截断函数 $f_{\text{c}}^X$ 构造而成 [16, 20]，

$$
f_k^X(r_{ij}) = \frac{1}{2} \left[ T_k\left( 2\left(\frac{r_{ij}}{r_{\text{c}}^X} - 1\right)^2 - 1 \right) + 1 \right] f_{\text{c}}^X(r_{ij}), \tag{3}
$$

$$
f_{\text{c}}^X(r_{ij}) = \begin{cases} \frac{1}{2} \left[ 1 + \cos\left(\pi \frac{r_{ij}}{r_{\text{c}}^X}\right) \right], & r_{ij} \le r_{\text{c}}^X, \\ 0, & r_{ij} > r_{\text{c}}^X. \end{cases} \tag{4}
$$

角向描述符还额外依赖于近邻原子的相对取向。三体描述符分量通过 Legendre 多项式 $P_\ell$ 定义 [16, 20]，

$$
d_{n\ell}^i = \frac{2\ell + 1}{4\pi} \sum_{j \neq i} \sum_{k \neq i} g_n^{\text{A}}(r_{ij}) g_n^{\text{A}}(r_{ik}) P_\ell(\cos \theta_{ijk}), \tag{5}
$$

其中 $\cos \theta_{ijk} = \widehat{\mathbf{r}}_{ij} \cdot \widehat{\mathbf{r}}_{ik}$，$0 \le n \le n_{\max}^{\text{A}}$，且 $1 \le \ell \le \ell_{\max}^{\text{3b}}$。两个近邻求和均限制在角向截断半径 $r_{\text{c}}^{\text{A}}$ 以内。利用球谐加法定理，无需显式对近邻原子对进行双重求和即可评估这些分量。球谐矩为

$$
A_{n\ell m}^i = \sum_{j \neq i} g_n^{\text{A}}(r_{ij}) Y_{\ell m}(\widehat{\mathbf{r}}_{ij}), \tag{6}
$$

其中 $Y_{\ell m}$ 是 $\ell$ 阶 $m$ 次的正交归一化复球谐函数。旋转不变的三体分量可等价地表示为

$$
d_{n\ell}^i = \sum_{m=-\ell}^{\ell} (-1)^m A_{n\ell m}^i A_{n\ell,-m}^i. \tag{7}
$$

对于固定的描述符阶数，该表述将计算三体分量的计算复杂度从近邻数的平方级降低至线性级。也可以由这些球谐矩构建更高体的旋转不变量 [16, 20]。

径向与角向描述符共同组成描述符向量 $\mathbf{d}^i$。其缩放后的分量 $x_\nu^i = \sigma_\nu d_\nu^i$ 作为输入送入对应物种 $I$ 的单隐藏层前馈神经网络，其中缩放因子 $\sigma_\nu$ 在微分过程中保持固定。隐藏神经元 $\mu$ 的激活值为

$$
a_\mu^i = \tanh \left( \sum_{\nu=1}^{N_{\text{des}}} w_{\mu\nu}^{(0),I} x_\nu^i - b_\mu^{(0),I} \right), \tag{8}
$$

而位点能量为

$$
U_i = \sum_{\mu=1}^{N_{\text{neu}}} w_\mu^{(1),I} a_\mu^i - b^{(1)}. \tag{9}
$$

此处，$\mu$ 和 $\nu$ 分别索引 $N_{\text{neu}}$ 个隐藏神经元和 $N_{\text{des}}$ 个描述符分量。输入权重 $w_{\mu\nu}^{(0),I}$、输出权重 $w_\mu^{(1),I}$ 与隐藏偏置 $b_\mu^{(0),I}$ 依赖于中心原子的物种。输出偏置 $b^{(1)}$ 在所有物种间共享 [19]。

构型 $s$ 的局域能量由原子位点能量之和给出，

$$
E_{s,0} = \sum_{i=1}^{N_s} U_i. \tag{10}
$$

对于 NEP，总势能为 $E_s = E_{s,0}$。原子 $i$ 上的力与构型维里张量可以用位点能量对相对位移矢量的导数表示 [15, 16]，

$$
\mathbf{F}_{si} = \sum_{j \neq i} \left( \frac{\partial U_i}{\partial \mathbf{r}_{ij}} - \frac{\partial U_j}{\partial \mathbf{r}_{ji}} \right), \tag{11}
$$

$$
\mathbf{W}_s = \sum_{i=1}^{N_s} \sum_{j \neq i} \mathbf{r}_{ij} \otimes \frac{\partial U_j}{\partial \mathbf{r}_{ji}}, \tag{12}
$$

其中 $\otimes$ 表示外积。

为了后续推导解析梯度，将 NEP 和 qNEP 的力与维里表示为总势能的导数十分方便。原子 $i$ 上的力是在固定晶胞下 $E_s$ 对其位置的负梯度，

$$
\mathbf{F}_{si} = -\nabla_{\mathbf{r}_i} E_s. \tag{13}
$$

构型维里则由原子位置和晶胞矢量的均匀形变导出。两者均通过左乘 $I_3 + \boldsymbol{\eta}^{\mathsf{T}}$ 进行变换，其中 $I_3$ 为 $3 \times 3$ 单位矩阵，$\boldsymbol{\eta}$ 为无量纲形变张量。对于笛卡尔分量指标 α 和 β，维里分量为

$$
W_{s,\alpha\beta} = -\left. \frac{\partial E_s}{\partial \eta_{\alpha\beta}} \right|_{\boldsymbol{\eta}=0}. \tag{14}
$$

#### B. qNEP 方法

qNEP 通过引入依赖于环境的部分电荷，扩展了第 II A 节中的局域能量模型 [13]。位点能量和原始电荷由同一隐藏层的两个独立输出分支预测。利用式 (8) 中定义的隐藏神经元激活值 $a_\mu^i$，物种为 $I$ 的原子 $i$ 的原始电荷为

$$
\widehat{q}_i = \sum_{\mu=1}^{N_{\text{neu}}} w_\mu^{(Q),I} a_\mu^i, \tag{15}
$$

其中 $w_\mu^{(Q),I}$ 是依赖于物种的电荷输出权重。对于电中性构型，通过减去平均原始电荷得到投影电荷，

$$
q_i = \widehat{q}_i - \frac{1}{N_s} \sum_{j=1}^{N_s} \widehat{q}_j, \tag{16}
$$

这确保了 $\sum_{i=1}^{N_s} q_i = 0$。以向量形式表示，该投影写为 $\mathbf{q} = P\widehat{\mathbf{q}}$，其中 $P = I_{N_s} - \mathbf{1}_{N_s} \mathbf{1}_{N_s}^{\mathsf{T}} / N_s$ 是对称投影矩阵，$I_{N_s}$ 为 $N_s \times N_s$ 单位矩阵，$\mathbf{1}_{N_s}$ 为全 1 向量。

投影电荷用于评估总势能中的静电贡献。对于本文所考虑的三维周期性构型，静电能采用 Ewald 分解为实空间、倒空间和自能贡献来评估 [13, 21]。实空间贡献为

$$
E_{\text{r}} = \frac{k_{\text{e}}}{2} \sum_{(i,j) \in \mathcal{E}_{\text{R}}} q_i q_j \frac{\operatorname{erfc}(\alpha_{\text{Ew}} r_{ij})}{r_{ij}}, \tag{17}
$$

其中 $k_{\text{e}} = 1/(4\pi\epsilon_0)$ 为库仑常数，$\epsilon_0$ 为真空介电常数，$\operatorname{erfc}$ 为互补误差函数。集合 $\mathcal{E}_{\text{R}}$ 包含径向截断半径 $r_{\text{c}}^{\text{R}}$ 内的所有有向近邻对，包括相关的周期性镜像。因子 $1/2$ 计入了相互作用对的双重计数。Ewald 分割参数取为 $\alpha_{\text{Ew}} = \pi / r_{\text{c}}^{\text{R}}$。

倒格子矢量为 $\mathbf{k} = 2\pi \mathbf{H}_s^{-\mathsf{T}} \mathbf{h}$，其中 $\mathbf{h} \in \mathbb{Z}^3$。令 $\mathcal{K}_+$ 包含每一对满足 $0 < |\mathbf{k}| < 2\pi\alpha_{\text{Ew}}$ 的 $\{\mathbf{k}, -\mathbf{k}\}$ 中的一个代表矢量。倒空间贡献为

$$
E_{\text{k}} = k_{\text{e}} \sum_{\mathbf{k} \in \mathcal{K}_+} G_{\mathbf{k}} |S_{\mathbf{q}}(\mathbf{k})|^2, \tag{18}
$$

其中结构因子为

$$
S_{\mathbf{q}}(\mathbf{k}) = \sum_{j=1}^{N_s} q_j \exp(-\text{i}\mathbf{k} \cdot \mathbf{r}_j), \tag{19}
$$

倒空间权重为

$$
G_{\mathbf{k}} = \frac{4\pi}{\Omega_s |\mathbf{k}|^2} \exp\left(-\frac{|\mathbf{k}|^2}{4\alpha_{\text{Ew}}^2}\right). \tag{20}
$$

此处，i 为虚数单位，$\mathbf{r}_j$ 为参考晶胞中原子 $j$ 的位置，$\Omega_s = |\det \mathbf{H}_s|$ 为晶胞体积。由于 $S_{\mathbf{q}}(-\mathbf{k}) = S_{\mathbf{q}}^*(\mathbf{k})$，式 (20) 中的权重同时计入了每对中的两个倒格子矢量。自能修正为

$$
E_{\text{self}} = -\frac{k_{\text{e}}\alpha_{\text{Ew}}}{\sqrt{\pi}} \sum_{i=1}^{N_s} q_i^2. \tag{21}
$$

WPT 支持三种 qNEP 模式，它们在总势能所包含的静电贡献上有所不同。所有三种模式共享相同的局域能量和电荷模型，并保留倒空间贡献。模式 $m$ 的静电能表示为

$$
E_{\text{el}}^{(m)} = E_{\text{k}} + \chi_{\text{r}}^{(m)} E_{\text{r}} + \chi_{\text{s}}^{(m)} E_{\text{self}}, \tag{22}
$$

其中 $\chi_{\text{r}}^{(m)}$ 和 $\chi_{\text{s}}^{(m)}$ 是控制实空间和自能贡献是否包含的二元系数。对于模式 1、2 和 3，系数对 $(\chi_{\text{r}}^{(m)}, \chi_{\text{s}}^{(m)})$ 分别为 $(1, 1)$、$(0, 0)$ 和 $(0, 1)$。总势能由式 (10) 中的局域能量与静电能之和给出，

$$
E_s = E_{s,0} + E_{\text{el}}^{(m)}. \tag{23}
$$

力与维里根据式 (13) 和 (14) 由总势能的导数获得。与固定电荷的情况不同，qNEP 中的部分电荷依赖于局域原子环境。因此，静电能关于位置或形变分量 $\xi$ 的导数包含两项贡献，

$$
\frac{\text{d}E_{\text{el}}^{(m)}}{\text{d}\xi} = \left. \frac{\partial E_{\text{el}}^{(m)}}{\partial \xi} \right|_{\mathbf{q}} + \sum_{i=1}^{N_s} \frac{\partial E_{\text{el}}^{(m)}}{\partial q_i} \frac{\partial q_i}{\partial \xi}. \tag{24}
$$

第一项源于固定电荷下静电能对原子几何和晶胞几何的显式依赖。第二项计入了通过几何依赖电荷产生的隐式依赖。在固定 $\alpha_{\text{Ew}}$ 下，自能仅通过第二项产生贡献。

电荷对原子位移的响应还能够用于评估 Born 有效电荷（BEC）张量，该张量表征极化对原子位移的线性响应 [13]。为计入电子屏蔽效应，用于评估极化响应的电荷乘以缩放因子 $\gamma = \sqrt{\epsilon_\infty}$，其中 $\epsilon_\infty$ 为各向同性高频相对介电常数。WPT 将 γ 作为跨构型共享的可训练标量参数，并通过 BEC 损失对其进行优化。

对于周期性体系，BEC 张量以相对位移矢量表示。令 $e = (i_e, j_e)$ 表示从中心原子 $i_e$ 到近邻 $j_e$ 的有向近邻对。对应的相对位移和局域原始电荷导数分别为 $\mathbf{r}_e = \mathbf{r}_{i_e j_e}$ 和 $\mathbf{g}_e = \nabla_{\mathbf{r}_e} \widehat{q}_{i_e}$。原子 $i$ 的未缩放 BEC 张量写为

$$
\mathbf{Z}_i^{(0)} = q_i I_3 + \frac{1}{2} \sum_e (\delta_{i, i_e} - \delta_{i, j_e}) \mathbf{r}_e \otimes \mathbf{g}_e, \tag{25}
$$

其中 $\delta_{ij}$ 为 Kronecker delta。该求和包含来自径向和角向描述符的局域原始电荷导数。BEC 张量随后由 $\mathbf{Z}_i = \gamma \mathbf{Z}_i^{(0)}$ 给出，其中第一个笛卡尔指标对应极化方向，第二个对应原子位移方向。当对所有原子求和时，每个有向对两个端点的贡献相互抵消。结合电中性条件，这确保了 BEC 张量满足声学求和规则 $\sum_{i=1}^{N_s} \mathbf{Z}_i = \mathbf{0}$。

#### C. 训练损失与解析梯度

##### 1. 总损失

对于小批量 $\mathcal{B}$，训练目标由预测性质与参考性质之间的加权均方误差构造而成。能量、力和维里损失分别使用每原子能量 $e_s = E_s / N_s$、原子受力矢量 $\mathbf{F}_{si}$ 和每原子维里分量 $v_{s,\alpha\beta} = W_{s,\alpha\beta} / N_s$。六个笛卡尔维里分量由 $\mathcal{C}_6 = ((x, x), (y, y), (z, z), (x, y), (y, z), (z, x))$ 索引。对于任意可观测量 $Y$，残差定义为 $\Delta Y = Y - Y^{\text{ref}}$。

令 $w_s$ 表示构型权重，$m_s^E$ 表示能量标签权重，$\omega_{si}^F$ 表示与原子 $i$ 物种相关的平方力权重。对于维里损失，$\omega_{\alpha\beta}^V$ 对对角分量为 1，对非对角分量为平方剪切权重。令 $\mathcal{B}_V$ 表示具有参考维里或等效应力标签的构型子集。能量、力和维里损失为

$$
\mathcal{L}_E = \frac{\lambda_E}{|\mathcal{B}|} \sum_{s \in \mathcal{B}} w_s^2 m_s^E (\Delta e_s)^2, \tag{26}
$$

$$
\mathcal{L}_F = \frac{\lambda_F}{3 \sum_{s \in \mathcal{B}} N_s} \sum_{s \in \mathcal{B}} w_s^2 \sum_{i=1}^{N_s} \omega_{si}^F \|\Delta \mathbf{F}_{si}\|_2^2, \tag{27}
$$

$$
\mathcal{L}_V = \frac{\lambda_V}{6 |\mathcal{B}_V|} \sum_{s \in \mathcal{B}_V} w_s^2 \sum_{(\alpha, \beta) \in \mathcal{C}_6} \omega_{\alpha\beta}^V (\Delta v_{s,\alpha\beta})^2, \tag{28}
$$

其中 $\lambda_E$、$\lambda_F$ 和 $\lambda_V$ 是对应的损失系数。设置 $m_s^E = 0$ 会移除构型 $s$ 的能量贡献而不改变归一化因子 $|\mathcal{B}|$。力损失按批量中笛卡尔力分量的总数进行归一化，而维里损失则对每个带标签构型的六个分量求平均。

对于 qNEP，式 (16) 中的电荷投影在静电计算中强制执行电中性。为在投影前约束网络输出，训练损失惩罚原始总电荷 $\widehat{Q}_s = \sum_{i=1}^{N_s} \widehat{q}_{si}$ 偏离参考总电荷 $Q_s^{\text{ref}} = 0$ 的程度。对于具有参考 BEC 张量的构型，损失中还可包含 BEC 残差。令 $\mathcal{B}_Z$ 表示具有 BEC 标签的构型子集。电荷损失与 BEC 损失为

$$
\mathcal{L}_Q = \frac{\lambda_Q}{|\mathcal{B}|} \sum_{s \in \mathcal{B}} w_s^2 \left( \frac{\widehat{Q}_s - Q_s^{\text{ref}}}{N_s} \right)^2, \tag{29}
$$

$$
\mathcal{L}_Z = \frac{\lambda_Z}{9 |\mathcal{B}_Z|} \sum_{s \in \mathcal{B}_Z} \frac{w_s^2}{N_s} \sum_{i=1}^{N_s} \|\Delta \mathbf{Z}_{si}\|_{\text{F}}^2, \tag{30}
$$

其中 $\lambda_Q$ 和 $\lambda_Z$ 分别为电荷和 BEC 损失系数，$\|\cdot\|_{\text{F}}$ 表示 Frobenius 范数。BEC 损失对每个带标签构型中的原子和九个张量分量求平均。qNEP 的完整数据拟合损失为

$$
\mathcal{L}_{\mathcal{B}} = \mathcal{L}_E + \mathcal{L}_F + \mathcal{L}_V + \mathcal{L}_Q + \mathcal{L}_Z. \tag{31}
$$

对于 NEP，仅包含 $\mathcal{L}_E$、$\mathcal{L}_F$ 和 $\mathcal{L}_V$。系数为零或带标签子集为空的损失项将被省略。

##### 2. 一般梯度表述

我们将小批量损失关于可训练模型参数求导。对于每个性质 $Y$，令 $\mathbf{y}_Y$ 表示其在当前批量中的预测值向量。对于参数 $\theta_p$，链式法则给出

$$
\frac{\partial \mathcal{L}_{\mathcal{B}}}{\partial \theta_p} = \sum_Y \sum_a \frac{\partial \mathcal{L}_{\mathcal{B}}}{\partial y_{Y,a}} \frac{\partial y_{Y,a}}{\partial \theta_p},
$$

其中 $a$ 索引 $\mathbf{y}_Y$ 的分量。定义损失灵敏度 $\boldsymbol{\rho}_Y = \nabla_{\mathbf{y}_Y} \mathcal{L}_{\mathcal{B}}$ 与参数 Jacobian 矩阵 $J_Y = \partial \mathbf{y}_Y / \partial \boldsymbol{\theta}$，小批量梯度可写为

$$
\nabla_{\boldsymbol{\theta}} \mathcal{L}_{\mathcal{B}} = \sum_{Y \in \{e, F, v, \widehat{Q}, Z\}} J_Y^{\mathsf{T}} \boldsymbol{\rho}_Y. \tag{32}
$$

仅包含对当前批量损失有贡献的性质。这些向量-Jacobian 乘积的评估无需显式构造完整的预测 Jacobian 矩阵。

能量损失需要总势能关于模型参数的一阶导数。力和维里损失还需要混合导数，因为力和维里本身就是能量的导数。由式 (13) 和 (14)，我们得到

$$
\frac{\partial \mathbf{F}_{si}}{\partial \theta_p} = -\nabla_{\mathbf{r}_i} \frac{\partial E_s}{\partial \theta_p},
$$

以及

$$
\frac{\partial v_{s,\alpha\beta}}{\partial \theta_p} = -\frac{1}{N_s} \left. \frac{\partial}{\partial \eta_{\alpha\beta}} \frac{\partial E_s}{\partial \theta_p} \right|_{\boldsymbol{\eta}=0}.
$$

在近邻集合和倒格子矢量集合不发生改变且描述符缩放因子保持固定的情况下，几何微分与参数微分的顺序可以互换。

将这些导数代入式 (32) 中的力和维里贡献，可得

$$
\left[ J_{F,s}^{\mathsf{T}} \boldsymbol{\rho}_{F,s} + J_{v,s}^{\mathsf{T}} \boldsymbol{\rho}_{v,s} \right]_p = -\sum_{i=1}^{N_s} \boldsymbol{\rho}_{F,si}^{\mathsf{T}} \nabla_{\mathbf{r}_i} \frac{\partial E_s}{\partial \theta_p} - \frac{1}{N_s} \sum_{(\alpha, \beta) \in \mathcal{C}_6} \rho_{v,s,\alpha\beta} \frac{\partial}{\partial \eta_{\alpha\beta}} \frac{\partial E_s}{\partial \theta_p}, \tag{33}
$$

并在零形变处求值。我们利用方向导数算符将式 (33) 中的力和维里项合并，

$$
\mathcal{D}_s = \sum_{i=1}^{N_s} \boldsymbol{\rho}_{F,si}^{\mathsf{T}} \nabla_{\mathbf{r}_i} + \frac{1}{N_s} \sum_{(\alpha, \beta) \in \mathcal{C}_6} \rho_{v,s,\alpha\beta} \frac{\partial}{\partial \eta_{\alpha\beta}}. \tag{34}
$$

在微分过程中保持损失灵敏度固定，式 (33) 变为

$$
J_{F,s}^{\mathsf{T}} \boldsymbol{\rho}_{F,s} + J_{v,s}^{\mathsf{T}} \boldsymbol{\rho}_{v,s} = -\left. \nabla_{\boldsymbol{\theta}} (\mathcal{D}_s E_s) \right|_{\boldsymbol{\eta}=0}. \tag{35}
$$

计入能量贡献后，构型 $s$ 的综合能量、力和维里损失梯度为

$$
\mathbf{G}_s^{EFV} = \left[ \frac{\rho_{e,s}}{N_s} \nabla_{\boldsymbol{\theta}} E_s - \mathcal{D}_s \nabla_{\boldsymbol{\theta}} E_s \right]_{\boldsymbol{\eta}=0}. \tag{36}
$$

第一项中的因子 $1/N_s$ 源于损失中使用了每原子能量。

对于 NEP，总能量仅包含局域能量 $E_{s,0}$。对于 qNEP，它还额外包含式 (23) 中定义的静电能 $E_{\text{el}}^{(m)}$。因此，式 (36) 中的梯度可以分别针对局域能量贡献和静电能贡献进行评估。

##### 3. 局域能量梯度

将局域能量 $E_{s,0} = \sum_i U_i$ 代入式 (36)，给出

$$
\mathbf{G}_s^{\text{loc}} = \sum_{i=1}^{N_s} \left[ \frac{\rho_{e,s}}{N_s} \nabla_{\boldsymbol{\theta}} U_i - \mathcal{D}_s \nabla_{\boldsymbol{\theta}} U_i \right]_{\boldsymbol{\eta}=0}. \tag{37}
$$

因此，局域能量贡献的评估需要位点能量的一阶参数导数及其方向导数。

位点能量通过径向和角向描述符依赖于原子几何结构。为评估其方向导数，我们首先考虑 $\mathcal{D}_s$ 对相对位移矢量的作用。令 $\mathbf{B}_s$ 为一个 $3 \times 3$ 矩阵，当 $(\alpha, \beta) \in \mathcal{C}_6$ 时其分量为 $(B_s)_{\alpha\beta} = \rho_{v,s,\alpha\beta} / N_s$，否则为零。采用第 II A 节的形变约定，我们在零形变处得到

$$
\mathcal{D}_s \mathbf{r}_{ij} = \boldsymbol{\rho}_{F,sj} - \boldsymbol{\rho}_{F,si} + \mathbf{B}_s^{\mathsf{T}} \mathbf{r}_{ij}.
$$

前两项源于原子位移，而第三项源于均匀形变。

令 $\mathbf{R}_s$ 收集 $3N_s$ 个笛卡尔坐标。能量参数导数的方向导数可等价地表示为

$$
\left. \mathcal{D}_s \frac{\partial E_s}{\partial \theta_p} \right|_{\boldsymbol{\eta}=0} = \left. \frac{\text{d}}{\text{d}\zeta} \frac{\partial E_s(\mathbf{R}_s + \zeta \boldsymbol{\rho}_{F,s}, \zeta \mathbf{B}_s; \boldsymbol{\theta})}{\partial \theta_p} \right|_{\zeta=0}, \tag{38}
$$

其中第二个自变量指定了原子位置和晶胞矢量的均匀形变。这些方向导数以解析方式评估，而非通过有限差分。

对于形如 $c_{nk}^{IJ,X}$ 的可训练描述符系数 $c$，位点能量通过缩放描述符向量 $\mathbf{x}^i$ 依赖于 $c$。一阶参数导数由链式法则给出，

$$
\frac{\partial U_i}{\partial c} = (\nabla_{\mathbf{x}^i} U_i)^{\mathsf{T}} \frac{\partial \mathbf{x}^i}{\partial c}.
$$

对该表达式应用 $\mathcal{D}_s$ 得到

$$
\mathcal{D}_s \frac{\partial U_i}{\partial c} = (\mathcal{D}_s \nabla_{\mathbf{x}^i} U_i)^{\mathsf{T}} \frac{\partial \mathbf{x}^i}{\partial c} + (\nabla_{\mathbf{x}^i} U_i)^{\mathsf{T}} \mathcal{D}_s \frac{\partial \mathbf{x}^i}{\partial c}.
$$

第一项涉及网络响应的方向变化，而第二项涉及描述符对 $c$ 的灵敏度的方向变化。

定义 $\dot{\mathbf{x}}^i = \mathcal{D}_s \mathbf{x}^i$ 与 $\mathsf{H}_{U_i} = \nabla_{\mathbf{x}^i}^2 U_i$，混合导数变为

$$
\mathcal{D}_s \frac{\partial U_i}{\partial c} = (\mathsf{H}_{U_i} \dot{\mathbf{x}}^i)^{\mathsf{T}} \frac{\partial \mathbf{x}^i}{\partial c} + (\nabla_{\mathbf{x}^i} U_i)^{\mathsf{T}} \mathcal{D}_s \frac{\partial \mathbf{x}^i}{\partial c}. \tag{39}
$$

该表达式同时适用于径向和角向通道中的展开系数。

对于式 (8) 和 (9) 定义的单隐藏层网络，网络响应为

$$
\nabla_{\mathbf{x}^i} U_i = \sum_{\mu=1}^{N_{\text{neu}}} w_\mu^{(1),I} \left[ 1 - (a_\mu^i)^2 \right] \mathbf{w}_\mu^{(0),I},
$$

其中 $\mathbf{w}_\mu^{(0),I}$ 是与隐藏神经元 $\mu$ 相关联的输入权重列向量。沿 $\dot{\mathbf{x}}^i$ 对该响应求导得到

$$
\mathsf{H}_{U_i} \dot{\mathbf{x}}^i = -2 \sum_{\mu=1}^{N_{\text{neu}}} w_\mu^{(1),I} a_\mu^i \left[ 1 - (a_\mu^i)^2 \right] \mathbf{w}_\mu^{(0),I} \left[ (\mathbf{w}_\mu^{(0),I})^{\mathsf{T}} \dot{\mathbf{x}}^i \right].
$$

因此，可以在不显式构造描述符空间 Hessian 矩阵的情况下评估该 Hessian-向量积。

对于神经网络参数，缩放描述符向量与该参数无关。相应的一阶和混合导数通过对网络输出及其沿同一几何方向的响应求导来获得。

这些导数提供了式 (37) 中的局域能量贡献。将 $U_i$ 替换为 $\widehat{q}_i$，同样的推导也适用于原始电荷输出，从而提供 qNEP 所需的电荷参数导数及其方向导数。

##### 4. 静电能与电荷梯度

对于 qNEP，梯度还额外包含来自静电能和原始总电荷约束的贡献。对于构型 $s$，需要评估的量为

$$
\mathbf{G}_s^{\text{el},Q} = \frac{\rho_{e,s}}{N_s} \nabla_{\boldsymbol{\theta}} E_{\text{el}}^{(m)} - \nabla_{\boldsymbol{\theta}} (\mathcal{D}_s E_{\text{el}}^{(m)}) + \nabla_{\boldsymbol{\theta}} \mathcal{L}_{Q,s}, \tag{40}
$$

其中 $\mathcal{L}_{Q,s}$ 表示构型 $s$ 对式 (29) 的贡献，且所有项均在零形变处求值。

第 II B 节中定义的实空间、倒空间和自能贡献在固定几何下均为投影电荷的二次函数。因此静电能可写为

$$
E_{\text{el}}^{(m)} = \frac{1}{2} \mathbf{q}^{\mathsf{T}} K_m \mathbf{q}, \tag{41}
$$

其中 $K_m$ 是把投影电荷视为独立变量时的对称静电 Hessian 矩阵。它依赖于几何结构和静电模式。

关于投影电荷求导得到

$$
\nabla_{\mathbf{q}} E_{\text{el}}^{(m)} = K_m \mathbf{q}.
$$

利用对称投影 $\mathbf{q} = P\widehat{\mathbf{q}}$，关于原始电荷的导数变为

$$
\boldsymbol{\psi}_q \equiv \nabla_{\widehat{\mathbf{q}}} E_{\text{el}}^{(m)} = P K_m \mathbf{q}. \tag{42}
$$

关于原始电荷的相应 Hessian 矩阵为 $P K_m P$。

能量损失和总电荷损失现在可以通过原始电荷输出进行微分。保持位点能量输出固定，它们对原始电荷的综合灵敏度为

$$
\nabla_{\widehat{\mathbf{q}}} (\mathcal{L}_E + \mathcal{L}_Q) = \frac{\rho_{e,s}}{N_s} \boldsymbol{\psi}_q + \frac{2\lambda_Q w_s^2 (\widehat{Q}_s - Q_s^{\text{ref}})}{|\mathcal{B}| N_s^2} \mathbf{1}_{N_s}. \tag{43}
$$

将该灵敏度与 $J_{\widehat{\mathbf{q}}}^{\mathsf{T}}$ 缩并，即可得到式 (40) 中的第一项和第三项。

其余的力和维里贡献需要 $\mathcal{D}_s E_{\text{el}}^{(m)}$ 的参数导数。对式 (41) 应用 $\mathcal{D}_s$ 得到

$$
\mathcal{D}_s E_{\text{el}}^{(m)} = \frac{1}{2} \mathbf{q}^{\mathsf{T}} (\mathcal{D}_s K_m) \mathbf{q} + (\mathcal{D}_s \mathbf{q})^{\mathsf{T}} K_m \mathbf{q}.
$$

第一项描述固定电荷下静电相互作用的方向变化，而第二项描述投影电荷方向变化带来的贡献。为简洁起见，定义 $K_{\mathcal{D}_s} = \mathcal{D}_s K_m$ 和 $\mathbf{u}_{\mathcal{D}_s} = \mathcal{D}_s \mathbf{q} = P \mathcal{D}_s \widehat{\mathbf{q}}$。由于在固定几何和固定损失灵敏度下 $K_m$ 和 $K_{\mathcal{D}_s}$ 与可训练参数无关，关于 $\boldsymbol{\theta}$ 求导给出

$$
-\nabla_{\boldsymbol{\theta}} (\mathcal{D}_s E_{\text{el}}^{(m)}) = -J_{\widehat{\mathbf{q}}}^{\mathsf{T}} P \left( K_{\mathcal{D}_s} \mathbf{q} + K_m \mathbf{u}_{\mathcal{D}_s} \right) - J_{\mathcal{D}_s \widehat{\mathbf{q}}}^{\mathsf{T}} \boldsymbol{\psi}_q. \tag{44}
$$

第一项缩并将静电相互作用和投影电荷的方向变化通过原始电荷输出反向传播。第二项通过原始电荷输出的方向导数反向传播。

电荷输出导数及其方向导数采用第 II C 3 节所述的流程评估。仅需要 $K_m$ 和 $K_{\mathcal{D}_s}$ 对电荷向量的作用，而无需显式构造这些矩阵。同一表述通过依赖于模式的静电算符 $K_m$ 适用于全部三种 qNEP 模式。

##### 5. Born 有效电荷梯度

qNEP 损失梯度的其余贡献源于 BEC 损失。根据式 (25)，BEC 张量依赖于投影电荷、局域原始电荷导数 $\mathbf{g}_e$ 以及介电缩放因子 γ。对于带标签构型 $s$，令 $\mathcal{L}_{Z,s}$ 表示其对式 (30) 的贡献。对这些中间量应用链式法则给出

$$
\nabla_{\boldsymbol{\theta}} \mathcal{L}_{Z,s} = J_{\widehat{\mathbf{q}}}^{\mathsf{T}} \left. \nabla_{\widehat{\mathbf{q}}} \mathcal{L}_{Z,s} \right|_{\text{diag}} + \sum_e J_{\mathbf{g}_e}^{\mathsf{T}} \nabla_{\mathbf{g}_e} \mathcal{L}_{Z,s} + \frac{\partial \mathcal{L}_{Z,s}}{\partial \gamma} \nabla_{\boldsymbol{\theta}} \gamma. \tag{45}
$$

第一项表示通过对角电荷贡献的依赖，第二项表示通过局域电荷导数的依赖，第三项表示通过介电缩放因子的依赖。

为评估这些贡献，我们首先将 BEC 损失关于预测的 BEC 张量求导。由式 (30) 可得

$$
\frac{\partial \mathcal{L}_{Z,s}}{\partial \mathbf{Z}_i} = \frac{2\lambda_Z w_s^2}{9 |\mathcal{B}_Z| N_s} \Delta \mathbf{Z}_i,
$$

其中为清晰起见省略了原子物理量中的构型指标 $s$。我们将该灵敏度记为 $\mathbf{R}_i^Z = \partial \mathcal{L}_{Z,s} / \partial \mathbf{Z}_i$。

对 BEC 张量的对角贡献为 $\gamma q_i I_3$。其关于投影电荷 $q_i$ 的导数给出

$$
\left. \frac{\partial \mathcal{L}_{Z,s}}{\partial q_i} \right|_{\text{diag}} = \gamma \operatorname{tr} \mathbf{R}_i^Z.
$$

将该灵敏度通过电中性投影传播得到

$$
\left. \nabla_{\widehat{\mathbf{q}}} \mathcal{L}_{Z,s} \right|_{\text{diag}} = \gamma P \left[ \operatorname{tr} \mathbf{R}_i^Z \right]_{i=1}^{N_s}, \tag{46}
$$

其中括号内的向量包含每个原子的矩阵迹。

对于局域电荷导数贡献，每个有向近邻对 $e = (i_e, j_e)$ 分别对其两个端点的 BEC 张量贡献 $\gamma \mathbf{r}_e \otimes \mathbf{g}_e / 2$ 和 $-\gamma \mathbf{r}_e \otimes \mathbf{g}_e / 2$。将这些贡献关于 $\mathbf{g}_e$ 求导得到

$$
\nabla_{\mathbf{g}_e} \mathcal{L}_{Z,s} = \frac{\gamma}{2} (\mathbf{R}_{i_e}^Z - \mathbf{R}_{j_e}^Z)^{\mathsf{T}} \mathbf{r}_e. \tag{47}
$$

由于 $\mathbf{g}_e = \nabla_{\mathbf{r}_e} \widehat{q}_{i_e}$，其参数导数涉及原始电荷输出关于相对位移和模型参数的混合导数。因此，与 $\nabla_{\mathbf{g}_e} \mathcal{L}_{Z,s}$ 的缩并可以采用第 II C 3 节中描述的同一局域混合导数流程进行评估。与对角贡献不同，该项不需要额外的电中性投影。

最后，将 $\mathbf{Z}_i = \gamma \mathbf{Z}_i^{(0)}$ 关于介电缩放因子求导得到

$$
\frac{\partial \mathcal{L}_{Z,s}}{\partial \gamma} = \sum_{i=1}^{N_s} \langle \mathbf{R}_i^Z, \mathbf{Z}_i^{(0)} \rangle_{\text{F}}, \tag{48}
$$

其中 $\langle \cdot, \cdot \rangle_{\text{F}}$ 表示 Frobenius 内积。

将上述三项灵敏度代入式 (45)，即完成 BEC 损失梯度的评估。

合并局域能量、静电、总电荷和 BEC 贡献，qNEP 的完整小批量梯度为

$$
\nabla_{\boldsymbol{\theta}} \mathcal{L}_{\mathcal{B}} = \sum_{s \in \mathcal{B}} \left( \mathbf{G}_s^{\text{loc}} + \mathbf{G}_s^{\text{el},Q} \right) + \sum_{s \in \mathcal{B}_Z} \nabla_{\boldsymbol{\theta}} \mathcal{L}_{Z,s}. \tag{49}
$$

对于 NEP，仅保留局域能量贡献。来自位点能量和电荷输出的贡献均累加到共享的隐藏层和描述符参数上。这些解析缩并无需显式构造完整的预测 Jacobian 矩阵，即可提供 NEP 及全部三种 qNEP 模式的完整小批量梯度。

#### D. 基于 AdamW 的参数优化

在更新步 $t$，AdamW 使用式 (32) 中的小批量损失梯度，并在当前参数向量 $\boldsymbol{\theta}_{t-1}$ 处评估 [22]。令 $\mathbf{g}_t$ 表示经任何范数裁剪后提供给优化器的梯度。一阶矩和二阶矩估计初始化为 $\mathbf{m}_0 = \mathbf{v}_0 = \mathbf{0}$，并按如下方式更新

$$
\mathbf{m}_t = \beta_1 \mathbf{m}_{t-1} + (1 - \beta_1) \mathbf{g}_t, \tag{50}
$$

$$
\mathbf{v}_t = \beta_2 \mathbf{v}_{t-1} + (1 - \beta_2) \mathbf{g}_t^{\odot 2}. \tag{51}
$$

偏差修正后的估计为

$$
\widehat{\mathbf{m}}_t = \frac{\mathbf{m}_t}{1 - \beta_1^t}, \tag{52}
$$

$$
\widehat{\mathbf{v}}_t = \frac{\mathbf{v}_t}{1 - \beta_2^t}. \tag{53}
$$

在学习率 $\eta_t$ 和权重衰减系数 $d$ 下，参数更新为

$$
\boldsymbol{\theta}_t = (1 - \eta_t d)\boldsymbol{\theta}_{t-1} - \eta_t \frac{\widehat{\mathbf{m}}_t}{\sqrt{\widehat{\mathbf{v}}_t} + \epsilon}. \tag{54}
$$

平方、平方根和除法均按分量执行。默认矩系数为 $\beta_1 = 0.9$ 和 $\beta_2 = 0.999$，且 $\epsilon = 10^{-8}$ 用于稳定分母。因子 $1 - \eta_t d$ 直接对参数施加权重衰减，独立于矩估计。

默认情况下，WPT 维护模型参数的指数移动平均，衰减系数为 $\tau = 0.99$。从 $\widetilde{\boldsymbol{\theta}}_0 = \boldsymbol{\theta}_0$ 出发，平均值按如下方式更新

$$
\widetilde{\boldsymbol{\theta}}_t = \tau \widetilde{\boldsymbol{\theta}}_{t-1} + (1 - \tau) \boldsymbol{\theta}_t. \tag{55}
$$

每个 epoch 的评估使用平均后的参数。对于正在评估的参数向量，全局能量偏置 $b^{(1)}$ 会单独校准。由于式 (9) 对每个原子包含 $-b^{(1)}$，将 $b^{(1)}$ 增加权重 $w_s^2 m_s^E$ 下的加权平均每原子能量残差即可使残差中心化。

#### E. WPT 的 GPU 实现

图 1(a) 展示了 WPT 如何在单张 GPU 上执行一次训练更新。前向核函数评估径向和角向描述符，并利用它们计算位点能量。在 qNEP 中，网络还预测原始电荷，在评估静电能之前先对其进行投影。将能量、力、维里和电荷响应预测值与可用的参考标签进行比较，以获得式 (32) 中的损失灵敏度。

梯度核函数利用这些灵敏度和前向计算中的中间量，直接关于拟合参数累加导数。参数、梯度和 AdamW 矩估计均驻留在 GPU 上，并且设备工作空间在各批量之间复用。如果一次更新通过多个更小的批量计算，则每个损失项梯度按该较小批量在对应归一化计数中所占的份额进行加权。对于力项，这就是该较小批量所代表的笛卡尔力分量占总数的比例。随后，AdamW 利用累加得到的梯度更新参数。

在每个 epoch 结束时，WPT 在 GPU 上评估训练集、计算每个批量的误差统计量，并将它们合并以获得训练指标。WPT 以 GPUMD 兼容的格式导出训练好的势函数，用于预测和 MD。图 1(b–e) 展示了原始 NEP89 数据集的训练时间和训练集均方根误差（RMSEs）。图 1(f–i) 展示了 batch-512 运行的最佳检查点的壁钟时间和液态水 RDFs。

---

### 结论

我们提出了 WPT，这是一款利用解析小批量梯度和 GPU 上参数更新来训练 NEP 及全部三种 qNEP 模式的 CUDA 原生软件。使用 WPT 在单张 RTX 5090 上，我们在 37.6 min 内在原始 NEP89 数据集上训练了一个 NEP，在能量、力和维里上取得了低于对应 NEP89 参考值的训练集误差。在同一块 GPU 上，横跨 19 个数据集的 44 组选定 NEP 拟合各自耗时不到一小时，而在带有 BEC 标签的 SCAN 水上训练三种 qNEP 拟合各自耗时不到 30 min。我们扩展了 NEP89 数据集的元素与化学覆盖范围以训练 NEP89-WPT。以 WPE 作为势函数评估后端，NEP89-WPT 在 Matbench Discovery 轨迹对比中取得了最高的 CMDS（0.825）以及最短的报道模拟壁钟时间（6.8 min）。在液态水的 CMD 和 PIMD 模拟中，WPT 训练的势函数也复现了实验 RDFs 的主要特征。

---

## 结果与讨论子标题翻译

- III. 训练效率与拟合精度
    - A. 批量大小与权重衰减的影响
    - B. 跨材料与 GPU 架构的训练
    - C. 在 SCAN 水数据集上训练 qNEP 模型
    - D. 在原始 NEP89 数据集上的单 GPU 训练
- IV. NEP89-WPT 的开发与基准测试
    - A. 数据集扩展与模型训练
    - B. 在 Matbench Discovery 上的性能
- V. 液态水分子动力学模拟

---

## 图表题翻译

图 1：单 GPU WPT 工作流程及其在原始 NEP89 数据集上的应用。(a) NEP 和 qNEP 的小批量训练，从参考标签到解析梯度与 AdamW 更新。星号标记在可用时用于 qNEP 的电荷和 BEC 信息。(b) 在原始 NEP89 数据集上进行六组 100-epoch 运行的训练壁钟时间。(c–e) 最佳检查点的训练集能量、力和维里 RMSEs。(b) 中的虚线标记 60 min，(c–e) 中的虚线标记 NEP89 参考 RMSEs。红色星号标记 batch-512 运行，其最佳检查点记为 NEP89-B512。(f) 在单张 RTX 5090 上使用 NEP89-B512 进行训练以及 CMD 和 PIMD 的壁钟时间。(g–i) 来自相同模拟的 O-O、O-H 和 H-H RDFs，并与实验参考值 [23] 进行对比。

图 2：批量大小和 AdamW 权重衰减对 MB-pol 水 NEP 拟合的影响。子图 (a–c) 分别展示测试集力 RMSE、参数 RMS 和训练时间。子图 (d–f) 分别展示训练集能量 RMSE、绝对误差超过 1 eV/Å 的力分量绝对误差之和，以及最大绝对力分量误差。子图 (g–i) 展示对应的测试集指标。(e, h) 中的总和以 $10^2\ \text{eV/Å}$ 为单位给出。红色方框突出显示批量大小为 4、8 和 16 以及权重衰减系数为 $2 \times 10^{-3}$、$3 \times 10^{-3}$ 和 $3.5 \times 10^{-3}$ 的组合。

图 3：在 RTX 5090 上跨材料体系的单 GPU 训练。子图 (a) 展示单阶段 100-epoch 运行中的吞吐量随训练集大小的变化，颜色表示每 epoch 耗时。在每个批量大小下，三种 CsPb-卤化物体系显示的吞吐量为其平均值，显示的每 epoch 耗时由该平均值及其共同的原子数导出。子图 (b, c) 展示 44 组选定两阶段拟合的训练集能量和力 RMSEs 随 WPT 训练时间的变化。颜色表示训练集大小，标记形状表示批量大小，垂直虚线标记 60 min。

图 4：在全部三款 GPU 上评估的 19 个体系 100-epoch 运行的相对吞吐量。柱状图表示跨体系的平均吞吐量，以批量大小 4 下的 RTX 3060 Ti 平均值（$1.2 \times 10^5\ \text{atom-epoch/s}$）进行归一化。须线表示各组内跨体系的最小值和最大值。

图 5：NEP89 数据集扩展的覆盖范围与训练集一致性图。(a) 原始训练集和扩展训练集中按原子序数排列的各元素原子计数。(b) 原始 NEP89 和最终扩展训练集所覆盖的 OMat24 化学体系占比，按每个体系的元素数量分组。蓝色表示原始覆盖范围，橙色表示扩展带来的增益。虚线轮廓及相邻计数表示每组中的 OMat24 体系总数。(c–e) NEP89-WPT 在扩展训练集上的预测值与参考能量、力分量及维里分量的对比。报告的统计数据涵盖所有符合条件的条目，包括位于显示范围之外的条目。

图 6：NEP89-WPT 在 Matbench Discovery 上的表现。(a) 综合性能得分（CPS）随报道训练集大小的变化，标记大小表示参数量。(b) 综合分子动力学得分（CMDS）随模拟壁钟时间的变化。(c) 综合双原子得分（CDS）随双原子任务壁钟时间的变化。虚线阶梯按壁钟时间递减的顺序追踪连续的得分记录。表 V 列出了用于 MD 基准测试的硬件。

图 7：水专用 NEP-WPT 模型（上行）和 NEP89-WPT（下行）的液态水 RDFs，并与实验及已发表的模拟数据对比。各列分别展示 O-O、O-H 和 H-H 关联。当前的 CMD 和 32 珠 PIMD 运行均采用 300 K 和 24,576 个原子。实验数据来自文献 [23]。模拟参考值分别来自文献 [25]（NEP-MB-pol）和文献 [4]（NEP89 的 O-O 关联）。分子内 O-H 峰延伸至所显示范围之外。

---

表 1：多体系基准测试的源数据集。构型数和原子数均指训练集。

表 2：在 RTX 5090 上按体系划分的拟合结果。截断半径 $r_{\text{c}}$、最大描述符阶数 $n_{\max}$ 和基函数展开阶数 $N_{\text{bas}}$ 的每对数值分别对应径向和角向设置。$N_{\text{neu}}$ 为每种元素的隐藏神经元数量。能量和力 RMSEs 均在训练集上评估。

表 3：SCAN 水的拟合精度与训练时间。能量、力、维里和应力 RMSEs 在 500 个验证构型上评估。对于 WPT 模型，BEC RMSEs 在训练集和验证集共 194 个带标签构型上计算。SNES 结果取自文献 [13]。WPT 训练时间在单张 RTX 5090 上测得。

表 4：在单张 RTX 5090 上对原始 NEP89 数据集进行 100-epoch 运行的训练时间以及最佳检查点的训练集 RMSEs。最后一行给出 NEP89 参考 RMSEs [4]。

表 5：图 6(b) 中 MD 基准测试的硬件与模型参考文献。对比模型的硬件信息取自 Matbench Discovery 记录。

---

## 指定章节翻译

### III. 训练效率与拟合精度

#### A. 批量大小与权重衰减的影响

我们通过在 MB-pol 水 [24–26] 上拟合 NEP，考察批量大小和 AdamW 权重衰减如何影响训练时间与泛化性能。所有运行均采用相同的模型架构，以及互不相交的 1,250 个训练构型和 103,352 个测试构型。

径向和角向截断半径分别为 6 和 4 Å，最大描述符阶数分别为 9 和 7，基函数展开阶数分别为 12 和 8。角向表征包含最高至 $\ell_{\max}^{\text{3b}} = 4$ 的三体项以及四体不变量 $q_{222}$。每种元素均配备一个具有 60 个隐藏神经元的网络。在单张 RTX 5090 上，我们训练了 9 种批量大小（1 至 256，2 的幂次）与 7 种权重衰减系数（0、$10^{-4}$、$10^{-3}$、$2 \times 10^{-3}$、$3 \times 10^{-3}$、$3.5 \times 10^{-3}$ 和 $5 \times 10^{-3}$）的全部 63 种组合。其中一个候选值 $3.5 \times 10^{-3}$ 是通过将该模型在 GPUMD 中的默认 $L_2$ 正则化系数平方得到的 [16]。每次运行均采用两阶段训练计划，每阶段计划训练 400 个 epoch。第一阶段以 0.01 的学习率启动，力的损失权重为 1，能量的损失权重为 0.01。第二阶段以 0.001 启动并提高能量的相对权重，力的损失权重为 0.05，能量的损失权重为 1。两阶段中维里损失的权重均为零。本基准测试及下文的多体系拟合均采用高原（plateau）学习率调度器，衰减因子为 0.7，耐心值为 15 个 epoch。

为评估权重衰减是否能缓解过拟合，我们在参数网格上对比了训练误差和测试误差。除 RMSEs 外，我们还在每个集合上计算了两个统计量以表征大的力误差。第一个是绝对误差超过 1 eV/Å 的笛卡尔力分量的绝对误差之和，第二个是所有力分量上的最大绝对误差。为追踪权重衰减如何影响拟合参数的量级，我们还计算了 7,048 个模型参数的均方根（RMS），不包括全局输出偏置、描述符缩放因子以及元素参考能量系数。

在固定权重衰减下，将批量大小增大至 4 以上会升高测试集力 RMSE，且大批量下的时间节省逐渐递减，如图 2(a, c) 所示。在权重衰减为 $10^{-4}$ 时，将批量大小从 4 增至 16 会使训练时间从 22.2 min 降至 8.5 min，同时使测试集力 RMSE 从 37.9 升至 42.0 meV/Å。批量大小 128 和 256 均耗时约 5.1 min，测试集力 RMSE 分别为 57.8 和 66.0 meV/Å。在固定批量大小为 4 时，将权重衰减从 $10^{-4}$ 增至 $2 \times 10^{-3}$ 会使参数 RMS 从 2.6 降至 1.1。如图 2(a, b, e, h, i) 所示，尽管测试集力 RMSE 和最大绝对误差有所上升，但超过阈值的力误差绝对值之和在训练集上从 42.9 增至 205.7 eV/Å，而在测试集上从 122.0 降至 50.2 eV/Å。

左上角的六组设置（批量大小为 1、2 和 4，权重衰减为 0 和 $10^{-4}$）说明了较低的训练误差与相对较低的测试集 RMSEs 如何与较大的个体测试误差共存。例如，在批量大小为 1 且零权重衰减时，测试集力 RMSE 为 41.2 meV/Å，而最大绝对力误差达到 16.5 eV/Å。此类大误差仅出现在极小部分的力分量中，因此会被整个测试集的 RMSE 所掩盖。它们与低训练误差同时出现，这与弱正则化下的过拟合相一致。在红色方框内，超过阈值的测试集误差总和范围为 45.4 至 57.0 eV/Å，最大绝对误差范围为 4.7 至 5.1 eV/Å。

为同时兼顾大力误差的频率和幅度，我们采用绝对误差超过 1 eV/Å 的力分量绝对误差之和作为模型选择准则。以批量大小 8 和权重衰减 $3 \times 10^{-3}$ 训练的模型给出了超过阈值的最低测试集总和，其训练时间为 13.3 min，测试集力 RMSE 为 42.9 meV/Å。我们在第 V 节的液态水模拟中使用该模型（记为 NEP-WPT）。红色方框内的批量大小对应于该数据集上每 epoch 约 80–310 次参数更新。

#### B. 跨材料与 GPU 架构的训练

继 MB-pol 水的批量大小研究之后，我们在表 I 列出的 19 个数据集上对 WPT 进行了评估。这些数据集涵盖了元素固体、化合物、合金、异质结构和液体，构型数量从 PbTe 的 124 个到 Pd-Cu-Ni-P 的 9,615 个不等。水数据集包含采用带有强约束与适当归一化（SCAN）泛函 [27] 的密度泛函理论（DFT）标注的构型。我们为每个数据集分别拟合了一个 NEP4 势函数。表 II 总结了图 3(b, c) 所示的模型设置和拟合结果。我们采用短时间运行对比吞吐量，并采用较长时间拟合评估实际可达到的训练时间与精度。由于部分原始数据集包含重叠的训练与测试几何构型，我们使用训练集 RMSEs 来评估拟合精度。

我们首先在单阶段、100-epoch 运行中测量了从 4 到 128 的六种批量大小下的吞吐量。在构成图 3(a) 基础的 114 次 RTX 5090 运行中，有 113 次平均每 epoch 耗时小于 5 s，100 次平均每 epoch 耗时小于 1 s。为确定在实用训练时间内能够达到的拟合精度，我们随后采用第 III A 节的两阶段计划进行了更长时间的拟合。我们将权重衰减设为 $3 \times 10^{-3}$，并选择通常使每 epoch 产生 50–500 次参数更新的批量大小。当拟合维里时，其在第一和第二阶段的损失权重分别为 0.01 和 0.2。其余拟合使用零维里权重。图 3(b, c) 所示的 44 组拟合在单张 RTX 5090 上均在不到一小时内完成，最长训练时间为 46.3 min。它们的训练集 RMSEs 中位数分别为：能量 0.8 meV/atom，力 46.6 meV/Å。例如，对于 Pd-Cu-Ni-P，将批量大小从 32 增至 128 可使训练时间从 20.4 降至 8.6 min，而力 RMSE 几乎保持不变，分别为 107.8 和 107.7 meV/Å。

我们在 RTX 3060 Ti 和 RTX 4090 上重复了 100-epoch 基准测试，在全部六种批量大小下对同一套 19 个体系对比了三款 GPU（图 4）。在批量大小为 4 时，RTX 3060 Ti 达到了 RTX 4090 平均吞吐量的 72% 和 RTX 5090 平均吞吐量的 82%。这一相对较小的差距与小批量下有限的并行工作负载相一致。在批量大小为 128 时，RTX 4090 和 RTX 5090 分别达到 RTX 3060 Ti 平均吞吐量的 2.2 倍和 2.4 倍。LiH 拟合展示了这一差距如何扩大：RTX 3060 Ti 在批量大小为 4 时达到 RTX 5090 吞吐量的 95%，而在批量大小为 128 时，RTX 5090 达到 RTX 3060 Ti 吞吐量的 2.6 倍。在所测试的两个最大批量大小 64 和 128 下，RTX 4090 与 RTX 5090 的平均吞吐量差异小于 7%。

#### C. 在 SCAN 水数据集上训练 qNEP 模型

为将基准测试扩展到包含显式静电的势函数，我们在已发表的 SCAN 水数据集 [13, 40] 上训练了第 II B 节所述的全部三种 qNEP 模式。该数据集包含 1,388 个训练构型和 500 个验证构型，其中分别有 164 个和 30 个构型带有 BEC 标签。三种模式共享相同的局域模型，径向和角向截断半径分别为 6 和 4 Å，两个通道的最大描述符阶数均为 4、基函数展开阶数均为 8，且每种元素有 30 个隐藏神经元。角向描述符包含最高至 $\ell_{\max}^{\text{3b}} = 4$ 的三体项以及四体不变量 $q_{222}$。我们采用批量大小 8 和第 III A 节的两阶段计划，每阶段计划训练 400 个 epoch，采用相同的能量和力损失权重，以及 $3 \times 10^{-3}$ 的 AdamW 权重衰减。在对维里和 BEC 损失权重进行扫描后，我们在全部三种模式中使用相同的权重。维里权重从第一阶段的 0.01 增至第二阶段的 0.05，而总电荷和 BEC 权重分别固定在 0.1 和 0.05。

全部三种模式在单张 RTX 5090 上均在 27.0–27.9 min 内完成训练（表 III）。在 WPT 拟合中，qNEP2 给出了最低的验证集力、维里和应力 RMSEs。与已发表的 SNES qNEP2 拟合相比，WPT qNEP2 将力 RMSE 从 70.3 降至 62.3 meV/Å，并将应力 RMSE 从 204.5 降至 110.6 MPa。能量 RMSE 略有上升，从 0.8 增至 0.9 meV/atom。在全部 194 个带有 BEC 标签的构型上，WPT qNEP2 在三种 WPT 拟合中取得了最低的 BEC RMSEs，H 为 $36.3 \times 10^{-3}\ e$，O 为 $57.2 \times 10^{-3}\ e$。已发表的 SNES qNEP2 对应值分别为 $39.0 \times 10^{-3}\ e$ 和 $60.0 \times 10^{-3}\ e$。

#### D. 在原始 NEP89 数据集上的单 GPU 训练

前述基准测试针对单个体系分别拟合势函数。我们现在使用 WPT 在公开发布的 NEP89 数据集上训练单个通用势函数，该数据集包含 537,641 个构型和约 1,800 万个原子 [41]。我们采用与原始 NEP89 模型相同的模型架构和描述符超参数 [4]。在单张 RTX 5090 上，我们以两个各 50 个 epoch 的阶段共训练 100 个 epoch，批量大小分别设为 64、128、256、512、1024 和 2048。两个阶段均采用 $3 \times 10^{-3}$ 的权重衰减系数。

如表 IV 和图 1(b) 所示，批量大小为 512、1024 和 2048 的运行均在一小时内完成训练。在这三次运行中，batch-512 运行耗时 37.6 min，并取得了最低的能量、力和维里 RMSEs。其最佳检查点 NEP89-B512 在图 1(b–e) 中以红色星号标出。其 RMSEs 分别为 48.4 meV/atom、375.1 meV/Å 和 95.4 meV/atom，均低于对应的 NEP89 参考值。将批量大小从 256 增至 512 使训练时间从 60.1 降至 37.6 min，而拟合精度几乎没有变化。

---

### IV. NEP89-WPT 的开发与基准测试

#### A. 数据集扩展与模型训练

尽管原始 NEP89 模型定义了 89 种元素类型，但其公开发布的训练集并不包含 Ne 或 Ar 原子。遵循 NEP89 所用的描述符空间采样策略 [4]，我们从 OMat24 [6] 中选取了 74,485 个构型，以补充 Ne 和 Ar 并改善稀疏采样化学环境的表征。扩展后的训练集包含约 0.6M 个构型，覆盖 89 种元素。它保留了 NEP89 的异构参考方法，包括采用 Perdew-Burke-Ernzerhof（PBE）泛函 [42] 及带 Becke-Johnson（BJ）阻尼的 D3 色散修正 [43, 44] 的无机计算、用于 SPICE 的 $\omega\text{B97M-D3(BJ)}$ [45, 46]、用于 ANI-1xnr 的 BLYP-D3(0) [47–49]，以及用于水的 MB-pol [4, 24]。因此，参考标签在底层方法包含范德华贡献时也包含了该贡献。NEP89-WPT 采用分别为 6 和 5 Å 的径向和角向截断半径。我们将两个最大描述符阶数均设为 8，并包含四个额外的四体不变量 $q_{112}$、$q_{123}$、$q_{233}$ 和 $q_{134}$。随后，我们采用第 III D 节所述的两阶段 WPT 工作流程，以更长的运行时间训练 NEP89-WPT。

如图 5(a) 所示，新增构型增加了原始训练集中几种稀疏采样元素的表征，并将其元素覆盖范围从 87 种扩展至 89 种。图 5(b) 展示了新增构型如何拓宽对 OMat24 中所代表化学体系的覆盖范围。图 5(c–e) 中的一致性图给出了 NEP89-WPT 在扩展训练集上的能量、力和维里 RMSEs，分别为 28.9 meV/atom、283.0 meV/Å 和 64.6 meV/atom。

#### B. 在 Matbench Discovery 上的性能

为评估该拟合结果在材料发现与模拟任务中的迁移能力，我们在 Matbench Discovery [50, 51] 上对 NEP89-WPT 进行了评估。综合性能得分（CPS）概括了晶体稳定性分类、几何结构弛豫和晶格热导率 [52]。综合分子动力学得分（CMDS）评估轨迹保真度和运行时间，而综合双原子得分（CDS）评估双原子能量与力曲线及运行时间。NEP89-WPT 的预测包含色散贡献。为与 Wang-Botti-Marques（WBM）数据集 [53] 上基于 PBE 的晶体稳定性参考能量进行对比，我们从预测能量中减去了使用 PBE 参数评估的 D3(BJ) 色散项。随后，我们通过普通最小二乘法针对 Materials Project 参考能量（2022.10.28 版本）[54] 拟合了按元素划分的能量偏移量。色散修正采用 12 Å 的原子对截断半径和 6 Å 的配位数截断半径。对于 MD 基准测试，我们在单张 RTX 5090 上使用带有相同 D3(BJ) 扣减的 Wisevolve Potential Engine（WPE）[55]。该基准测试使用来自 Dyna-Mat 参考轨迹 [56] 的八个体系，每个体系的模拟（rollout）时长为 20 ps。NEP89-WPT 拥有约 190 万个参数，取得了 0.579 的 CPS（图 6(a)）。在图 6(b) 中的模型里，NEP89-WPT 具有最高的 CMDS（0.825）和最短的报道模拟壁钟时间（6.8 min）。它取得了 0.609 的 CDS，并在中央处理器（CPU）上以 19.5 s 完成了双原子基准测试，如图 6(c) 所示。

---

### V. 液态水分子动力学模拟

为补充 Matbench Discovery 的评估，我们利用液态水来评估 WPT 训练的势函数在 MD 模拟中的稳定性与结构精度。我们首先考察第 III D 节中在原始 NEP89 数据集上训练的 NEP89-B512，随后对比第 III A 节中针对水专门训练的 NEP-WPT 与第 IV 节中的 NEP89-WPT。

我们在 GPUMD [16] 中以 WPE [55] 作为势函数评估后端来执行 CMD 和 PIMD。所有模拟均从文献 [25] 中相同的 24,576 个原子的液态水构型出发，质量密度约为 $1.003\ \text{g/cm}^3$。目标温度为 300 K。对于 CMD，我们采用带有 Bussi-Donadio-Parrinello 恒温器 [70] 的正则（NVT）系综。对于 PIMD，我们采用每个原子 32 个珠子的路径积分积分器 [38]。两种方法均采用 0.5 fs 的积分时间步长和 100 fs 的恒温器弛豫时间。CMD 的平衡和采样（production）阶段各持续 200 ps，而 PIMD 分别持续 10 ps 和 20 ps。在采样阶段，我们每 100 步采样一次 O-O、O-H 和 H-H RDFs，直至 8 Å 共使用 400 个径向区间（bin）。我们将得到的 RDFs 与 298 K 和 1 bar 下的实验数据 [23] 进行对比。

如图 1(f) 所示，NEP89-B512 的 CMD 和 PIMD 运行在用于训练的同一张 RTX 5090 上分别耗时 8.0 和 15.2 min。所得 RDFs 复现了实验曲线的主要特征，如图 1(g–i) 所示。图 7 对比了 NEP-WPT 和 NEP89-WPT 的相应结果，最大差异出现在短程间距处。在图 7(a, d) 中，针对水专门训练的 MB-pol 拟合的第一 O-O 峰高比 NEP89-WPT 更接近实验值。对于两个势函数，PIMD 轨迹中的峰值均低于对应的 CMD 轨迹，MB-pol 拟合从 2.7 降至 2.6，NEP89-WPT 从 2.3 降至 2.2。对于两个势函数，峰最大值仍保留在同一径向区间内。所有三种势函数在整个 400 ps CMD 和 30 ps PIMD 模拟过程中均产生了稳定的轨迹。
