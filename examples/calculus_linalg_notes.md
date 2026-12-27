# 微积分与线性代数核心定理精讲

本讲义由 `coursepack` 编译生成：单文件零外部 CDN、本地 KaTeX 公式、本地矢量图内联、支持主动回忆挖空（按 `C` 键一键显隐）与 A4 自动展开打印。

## 1. 微分中值定理体系

微分中值定理连接了函数的**局部导数性质**与**整体区间增量**，是泰勒展开与洛必达法则的共同根基。

:::theorem 拉格朗日中值定理 (Lagrange MVT)
若函数 $f(x)$ 满足：
1. 在闭区间 $[a, b]$ 上 ==连续==；
2. 在开区间 $(a, b)$ 内 ==可导==；

则至少存在一点 $\xi \in (a, b)$，使得：

$$f(b) - f(a) = f'(\xi)(b - a)$$
:::

:::proof 构造辅助函数并应用罗尔定理
令辅助函数 $\varphi(x) = f(x) - f(a) - \frac{f(b) - f(a)}{b - a}(x - a)$。

容易验证 $\varphi(x)$ 在 $[a, b]$ 上连续，在 $(a, b)$ 内可导，且满足端点条件：

$$\varphi(a) = 0, \qquad \varphi(b) = 0$$

由罗尔中值定理，存在 $\xi \in (a, b)$ 使得 $\varphi'(\xi) = 0$，即：

$$f'(\xi) - \frac{f(b) - f(a)}{b - a} = 0 \implies f(b) - f(a) = f'(\xi)(b - a)$$
:::

:::warning 常见易错点：闭区间连续与开区间可导不可互换
若 $f(x) = |x|$ 在 $[-1, 1]$ 上连续但在 $x=0$ 不可导，则结论失效。使用中值定理前务必核验 ==边界连续性== 与 ==内部可导性==。
:::

## 2. 梯度、方向导数与等高线正交性

设二元函数 $z = f(x, y)$ 在点 $P_0(x_0, y_0)$ 处可微，则沿单位方向向量 $\mathbf{u} = (\cos\theta, \sin\theta)$ 的方向导数为：

$$\frac{\partial f}{\partial \mathbf{u}}\Big|_{P_0} = \nabla f(P_0) \cdot \mathbf{u} = \|\nabla f(P_0)\| \cos\alpha$$

其中 $\alpha$ 为梯度 $\nabla f(P_0) = \left(\frac{\partial f}{\partial x}, \frac{\partial f}{\partial y}\right)$ 与方向向量 $\mathbf{u}$ 的夹角。因此方向导数取最大值的方向为 {{c1::梯度方向 $\nabla f(P_0)$}}，最大值为 {{c2::$\|\nabla f(P_0)\|$}}。

![梯度与等高线正交性几何示意](fig_gradient.svg)

## 3. 实对称矩阵与谱分解定理

:::theorem 实对称矩阵正交对角化
任意 $n$ 阶实对称矩阵 $A = A^T$ 必存在 ==正交矩阵 $Q$==（满足 $Q^T Q = I$），使得：

$$Q^T A Q = \Lambda = \operatorname{diag}(\lambda_1, \lambda_2, \dots, \lambda_n)$$

且 $A$ 的全部特征值 $\lambda_i$ 均为 ==实数==，属于不同特征值的特征向量彼此 ==正交==。
:::

:::proof 不同特征值对应特征向量的正交性
设 $A\mathbf{u} = \lambda_1 \mathbf{u}$，$A\mathbf{v} = \lambda_2 \mathbf{v}$，且 $\lambda_1 \neq \lambda_2$。由于 $A = A^T$：

$$\lambda_1 (\mathbf{u}^T \mathbf{v}) = (A\mathbf{u})^T \mathbf{v} = \mathbf{u}^T A^T \mathbf{v} = \mathbf{u}^T A \mathbf{v} = \lambda_2 (\mathbf{u}^T \mathbf{v})$$

整理得 $(\lambda_1 - \lambda_2)(\mathbf{u}^T \mathbf{v}) = 0$。因为 $\lambda_1 \neq \lambda_2$，故必有 $\mathbf{u}^T \mathbf{v} = 0$。
:::

### 核心性质速查表

| 矩阵类型 | 特征值性质 | 对角化条件 | 二次型正定充要条件 |
| :--- | :--- | :--- | :--- |
| 一般实方阵 | 可为复共轭对 | 存在 $n$ 个线性无关特征向量 | 不直接适用 |
| 实对称矩阵 | 必全为实数 | 恒可正交对角化 | ==全部顺序主子式大于 0==（或特征值全正） |
| 正交矩阵 | 模长恒为 $1$ | 复数域可酉对角化 | $Q^T Q = I$ 保内积与范数 |

:::tip 主动回忆练习建议
按键盘 `C` 键隐藏所有高亮挖空，结合上方定理与速查表口述推导，再逐个点击核对或按 `C` 键全部展开；打印为 A4 讲义时系统会自动展开所有折叠证明与挖空答案。
:::
