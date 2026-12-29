# Model Pareto Explorer（GPT · Gemini · Claude）

[在线查看 / Live demo](https://scottwyc.github.io/model-pareto-explorer/)

直接打开 `index.html`（与 `data.js` 同目录）即可离线使用，无需安装依赖。拖动旋转，滚轮缩放，点击模型图例突出各档位。正视、右视保留三目标前沿；二维页签只比较对应的两项指标。

## 覆盖范围（纯最新 AA 实时源）

- **GPT（10 个跟踪型号）**：`6 Luna`、`6.1 Terra`、`6.2 Sol`、`6.3 Astra`（含 `persistent` 实测速度，默认隐藏以保持低成本区可读性）；其余 6 个旧型号若 AA 下架 `index`/`cost`，如实留空并排除于前沿计算，**不使用历史冻结快照**。
- **Gemini（4 个型号）**：`Gemini Helium`、`Gemini 4 Hydrogen`、`Gemini 4 Neon`、`Gemini 4 Carbon`。
- **Claude（6 个实时有值型号）**：`Claude Opus 5.6`、`Claude Sonnet 5.6`、`Claude Fable 5.2`、`Claude Opus 5.5`、`Claude Sonnet 5.5`、`Claude Haiku 5.5`。

## 交互与口径

- 顶部三个系列组合控件：`GPT` / `Gemini` / `Claude`（**默认全选**，支持任意多选或单选，至少保留 1 个系列；旁配 `全选` 一键恢复）以及 `仅 agy 档位`（隐藏标记 `†` 的非 Antigravity 暴露档位）；切换后三维/二维前沿、Delaunay 插值面、X/Y/Z 动态坐标轴范围、图例、侧表与导出天梯图实时重算。
- X 成本（美元/任务，默认线性），Y 输出速度（tokens/s），Z 智能指数。成本越低越好，速度与智能越高越好。
- 颜色按家族区分：GPT 绿/青/蓝/棕/深灰黑，Gemini 紫/靛/品红，Claude 深红/红/玫瑰红/橙/琥珀/金。形状表示思考档位（`▼` Minimal、`●` Low、`■` Medium、`▲` High、`✚` Xhigh、`◆` Max、`★` Persistent）。实心为前沿，空心为被支配点，默认淡化。
- 可切换三维插值示意面、二维前沿线、点标签、单模型隐藏重算与全屏模式。导出预览默认勾选「右侧 Pareto 天梯图」，并支持 100% 居中 / 扩展全图 / 当前视野三种范围。
- 数据由 GitHub Actions 每日自动从 [Artificial Analysis](https://artificialanalysis.ai/models) **纯实时抓取**（`tools/build_data.py`，抓取失败或严重退化时非零退出，保留上一份已提交的 `data.js`）。

The visualization code is licensed under MIT. Third-party benchmark data and trademarks are not covered by this license. This is an independent visualization, not an official benchmark release.
